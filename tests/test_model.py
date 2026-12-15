"""Model transport, prompt and parsing tests against a synthetic HTTP server."""

from __future__ import annotations

import json

import pytest

from school_match.domain.facts import build_facts
from school_match.domain.model import (
    HttpTransport,
    ModelConfig,
    ModelConfigError,
    ModelHTTPError,
    ModelOutputError,
    build_messages,
    parse_envelope,
    parse_output,
)
from tests.conftest import ModelState, envelope, sample_case
from tests.fixture_model import valid_output


def _config(base_url: str) -> ModelConfig:
    return ModelConfig(base_url=base_url, model="synthetic", api_key="test", timeout_seconds=5)


def test_messages_carry_deterministic_facts() -> None:
    facts = build_facts(sample_case())
    messages = build_messages(facts)
    assert messages[0]["role"] == "system"
    assert "冲/稳/保" in messages[0]["content"]
    user = messages[1]["content"]
    assert '"candidates": 8' in user
    assert "川西理工大学" in user
    assert "分差" in messages[0]["content"]


def test_parse_envelope_plain_json() -> None:
    payload = valid_output(build_facts(sample_case()))
    parsed = parse_envelope(envelope(payload))
    assert parsed["combination"][0] == "S01"


def test_parse_envelope_fenced_json() -> None:
    payload = {"summary": "x"}
    envelope_obj = envelope(payload)
    content = "```json\n" + json.dumps(payload, ensure_ascii=False) + "\n```"
    envelope_obj["choices"][0]["message"]["content"] = content
    assert parse_envelope(envelope_obj) == payload


def test_parse_envelope_rejects_missing_choices() -> None:
    with pytest.raises(ModelOutputError, match="choices"):
        parse_envelope({"choices": []})


def test_parse_envelope_rejects_bad_content() -> None:
    with pytest.raises(ModelOutputError, match="not JSON"):
        parse_envelope({"choices": [{"message": {"content": "not-json"}}]})


def test_parse_envelope_allows_trailing_steps_when_requested() -> None:
    payload = {"action": "tool", "tool": "school_overview", "args": {}, "reason": "x"}
    envelope_obj = envelope({"placeholder": True})
    envelope_obj["choices"][0]["message"]["content"] = (
        json.dumps(payload, ensure_ascii=False)
        + "\n\nuser"
        + json.dumps({"action": "final", "output": {}, "reason": "y"}, ensure_ascii=False)
    )
    assert parse_envelope(envelope_obj, allow_trailing=True) == payload


def test_parse_output_rejects_missing_keys() -> None:
    with pytest.raises(ModelOutputError, match="missing"):
        parse_output({"summary": "x"})


def test_parse_output_rejects_extra_keys() -> None:
    payload = valid_output(build_facts(sample_case()))
    payload["score"] = 612
    with pytest.raises(ModelOutputError, match="unexpected"):
        parse_output(payload)


def test_parse_output_rejects_empty_lists() -> None:
    payload = valid_output(build_facts(sample_case()))
    payload["tiers"] = []
    with pytest.raises(ModelOutputError, match="tiers"):
        parse_output(payload)


def test_config_requires_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    with pytest.raises(ModelConfigError):
        ModelConfig.from_env()


def test_config_rejects_bad_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("LLM_MODEL", "synthetic")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "abc")
    with pytest.raises(ModelConfigError, match="numeric"):
        ModelConfig.from_env()


def test_transport_posts_once(model_server: str, model_state: ModelState) -> None:
    facts = build_facts(sample_case())
    model_state.payload = valid_output(facts)
    transport = HttpTransport(_config(model_server))
    parsed = transport.complete(build_messages(facts))
    assert parsed["summary"]
    assert transport.requests == 1
    assert model_state.requests == 1
    assert model_state.last_messages[0]["role"] == "system"
    request_body = json.loads(model_state.raw_body)
    assert request_body["max_tokens"] == 8192


def test_transport_http_error_is_explicit(model_server: str, model_state: ModelState) -> None:
    model_state.status = 500
    transport = HttpTransport(_config(model_server))
    with pytest.raises(ModelHTTPError, match="500"):
        transport.complete(build_messages(build_facts(sample_case())))
