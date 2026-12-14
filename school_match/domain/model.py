"""Runtime LLM transport and output parsing for school_match."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from school_match.domain.spec import FORBIDDEN_PHRASES, LIMITS, OUTPUT_KEYS, TIERS

SYSTEM_PROMPT = """你是一名高考志愿填报顾问。
程序已经算好每所院校的批次、选科、区域与分差硬条件，并给出冲稳保分档；你只负责在可报候选中
按用户偏好组织待确认的冲稳保组合，不得改写分数、分差、分档与候选名单。

必须只输出一个 JSON 对象，键固定为 summary、tiers、combination、preferences、risks、checkpoints。

硬规则：
1. 所有分数、分差、计数必须逐字来自输入事实，不得四舍五入、不得自造院校。
2. summary（{smin}-{smax} 字）必须写明「共 N 所院校」「可报 N 所」
   「冲 N 所、稳 N 所、保 N 所」，并说明主要取舍；只能提可报候选。
3. tiers 覆盖全部可报候选（{tmin}-{tmax} 条），每条键固定为 school_id、tier、reason：
   - tier 只能取 冲/稳/保，且必须等于程序分档；
   - reason（{rmin}-{rmax} 字）必须包含该校「分差 X 分」，X 与事实一致，并写明城市或标签。
4. combination 是志愿先后顺序，{cmin}-{cmax} 个 school_id：先冲、再稳、后保，
   同档内按程序给出的推荐顺序排列，不得跳档插队。
5. preferences {pmin}-{pmax} 条，键固定为 pref、note，覆盖用户全部偏好维度
   （cities、school_type、boarding、tuition_max），note（{nmin}-{nmax} 字）说明如何被满足或让步。
6. risks {rskmin}-{rskmax} 条，每条 {rtmin}-{rtmax} 字，必须引用具体院校或数字，
   并逐条回应阻断问题（如保底缺口、目标校分差不足、批次剔除、偏好冲突）。
7. checkpoints {cmin2}-{cmax2} 条，每条 {ctmin}-{ctmax} 字，写需要家长或考生确认的事项。
8. 禁止出现：{forbidden}。
9. 不得把不匹配院校写进 tiers 或 combination；不得承诺录取结果。"""


class ModelConfigError(RuntimeError):
    """Raised when the model endpoint is not configured."""


class ModelTimeout(RuntimeError):
    """Raised when the upstream model call exceeds its deadline."""


class ModelHTTPError(RuntimeError):
    """Raised when the upstream model returns a non-2xx response."""


class ModelOutputError(RuntimeError):
    """Raised when the model output cannot be parsed into the required schema."""


@dataclass(frozen=True)
class ModelConfig:
    base_url: str
    model: str
    api_key: str
    timeout_seconds: float = 30.0

    @classmethod
    def from_env(cls) -> ModelConfig:
        base_url = os.environ.get("LLM_BASE_URL", "").strip()
        model = os.environ.get("LLM_MODEL", "").strip()
        api_key = os.environ.get("LLM_API_KEY", "").strip()
        if not base_url or not model:
            raise ModelConfigError("LLM_BASE_URL and LLM_MODEL must be configured")
        raw_timeout = os.environ.get("LLM_TIMEOUT_SECONDS", "30").strip() or "30"
        try:
            timeout = float(raw_timeout)
        except ValueError as exc:
            raise ModelConfigError("LLM_TIMEOUT_SECONDS must be numeric") from exc
        return cls(
            base_url=base_url.rstrip("/"),
            model=model,
            api_key=api_key,
            timeout_seconds=timeout,
        )


def resolve_config() -> ModelConfig:
    """Resolve the live config from per-field environment/SQLite settings."""
    from school_match.domain.ai_settings import effective_config

    return effective_config()


def build_messages(facts: dict[str, Any]) -> list[dict[str, str]]:
    """Build a single-shot prompt that carries the deterministic facts."""
    system = SYSTEM_PROMPT.format(
        smin=LIMITS["summary_min"],
        smax=LIMITS["summary_max"],
        tmin=LIMITS["tiers_min"],
        tmax=LIMITS["tiers_max"],
        rmin=LIMITS["reason_min"],
        rmax=LIMITS["reason_max"],
        cmin=LIMITS["combination_min"],
        cmax=LIMITS["combination_max"],
        pmin=LIMITS["pref_min"],
        pmax=LIMITS["pref_max"],
        nmin=LIMITS["pref_note_min"],
        nmax=LIMITS["pref_note_max"],
        rskmin=LIMITS["risk_min"],
        rskmax=LIMITS["risk_max"],
        rtmin=LIMITS["risk_text_min"],
        rtmax=LIMITS["risk_text_max"],
        cmin2=LIMITS["checkpoint_min"],
        cmax2=LIMITS["checkpoint_max"],
        ctmin=LIMITS["checkpoint_text_min"],
        ctmax=LIMITS["checkpoint_text_max"],
        forbidden="、".join(FORBIDDEN_PHRASES),
    )
    payload = {
        "as_of": facts["as_of"],
        "student": facts["student"],
        "preferences": facts["preferences"],
        "preference_rows": facts["preference_rows"],
        "targets": facts["targets"],
        "schools": facts["schools"],
        "ranking": facts["ranking"],
        "problems": facts["problems"],
        "counts": facts["counts"],
        "tier_order": list(TIERS),
    }
    user = (
        "以下是程序算好的院校匹配事实，请据此输出志愿组合 JSON。所有分数与分差必须照抄。\n"
        + json.dumps(payload, ensure_ascii=False, indent=2)
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


class HttpTransport:
    """One-shot chat-completions client with explicit failure modes."""

    def __init__(self, config: ModelConfig) -> None:
        self.config = config
        self.requests = 0

    def complete(self, messages: list[dict[str, str]]) -> dict[str, Any]:
        body = json.dumps(
            {"model": self.config.model, "messages": messages, "temperature": 0},
            ensure_ascii=False,
        ).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.config.api_key.strip():
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        request = urllib.request.Request(
            f"{self.config.base_url}/chat/completions",
            data=body,
            method="POST",
            headers=headers,
        )
        self.requests += 1
        try:
            with urllib.request.urlopen(request, timeout=self.config.timeout_seconds) as response:
                raw = response.read()
        except TimeoutError as exc:
            raise ModelTimeout("model call timed out") from exc
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:200]
            raise ModelHTTPError(f"model returned HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise ModelTimeout("model call timed out") from exc
            raise ModelHTTPError(f"model endpoint unreachable: {exc.reason}") from exc
        try:
            envelope = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ModelOutputError("model response is not JSON") from exc
        return parse_envelope(envelope)


def probe_model(config: ModelConfig | None = None) -> dict[str, Any]:
    """Send the smallest possible chat call to prove the saved key works."""
    config = config or resolve_config()
    transport = HttpTransport(config)
    raw = transport.complete([{"role": "user", "content": 'Return JSON {"ok": true} only.'}])
    return {"status": "ok", "requests": transport.requests, "reply_keys": sorted(raw)}


def parse_envelope(envelope: Any) -> dict[str, Any]:
    if not isinstance(envelope, dict):
        raise ModelOutputError("envelope must be an object")
    choices = envelope.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ModelOutputError("envelope.choices must be a non-empty array")
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise ModelOutputError("message content must be a non-empty string")
    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:]
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ModelOutputError(f"model content is not JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ModelOutputError("model content must be a JSON object")
    return parsed


def parse_output(payload: Any) -> dict[str, Any]:
    """Validate the top-level key set; deeper checks live in the gate."""
    if not isinstance(payload, dict):
        raise ModelOutputError("model output must be an object")
    keys = set(payload)
    missing = [key for key in OUTPUT_KEYS if key not in keys]
    extra = sorted(keys - set(OUTPUT_KEYS))
    if missing:
        raise ModelOutputError(f"model output missing keys: {missing}")
    if extra:
        raise ModelOutputError(f"model output has unexpected keys: {extra}")
    for key in ("tiers", "combination", "preferences", "risks", "checkpoints"):
        if not isinstance(payload[key], list) or not payload[key]:
            raise ModelOutputError(f"{key} must be a non-empty array")
    if not isinstance(payload["summary"], str) or not payload["summary"].strip():
        raise ModelOutputError("summary must be a non-empty string")
    return payload
