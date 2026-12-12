"""Read-only evidence tools for school-match."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any

from school_match.domain.spec import EXCLUDED_TIER, TIERS

TOOL_VERSION = "1.0"
TOOL_STEP_LIMIT = 5


class ToolError(ValueError):
    """Unknown tool, bad arguments or unavailable object."""


class ToolNotFoundError(ToolError):
    """The requested tool is not registered."""


class ToolArgumentError(ToolError):
    """Arguments do not match the tool contract."""


def _sha(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _require_str(args: dict[str, Any], key: str) -> str:
    if key not in args:
        raise ToolArgumentError(f"missing argument: {key}")
    value = args[key]
    if not isinstance(value, str) or not value.strip():
        raise ToolArgumentError(f"argument {key} must be a non-empty string")
    return value.strip()


def _only(args: dict[str, Any], keys: tuple[str, ...]) -> None:
    extra = [key for key in args if key not in keys]
    if extra:
        raise ToolArgumentError(f"unexpected arguments: {sorted(extra)}")


class ToolRegistry:
    """Deterministic read-only view over programme facts."""

    def __init__(self, facts: dict[str, Any], source_refs: list[dict[str, Any]]) -> None:
        self.facts = facts
        self.source_refs = source_refs
        self._schools = {row["school_id"]: row for row in facts["schools"]}
        self._tools: dict[str, tuple[str, Callable[[dict[str, Any]], dict[str, Any]]]] = {
            "school_overview": (
                "总览：考生、偏好、目标校、院校/可报/冲稳保计数与问题码",
                self._school_overview,
            ),
            "school_detail": (
                "按院校编号读取分数、分差、硬条件、分档、软偏好与剔除原因",
                self._school_detail,
            ),
            "tier_detail": (
                "按 冲/稳/保/不匹配 读取该档全部院校",
                self._tier_detail,
            ),
            "problem_detail": (
                "按问题码读取严重度、依据、锚点与细节",
                self._problem_detail,
            ),
            "ranking_detail": (
                "读取可报候选的推荐顺序（先冲再稳后保）",
                self._ranking_detail,
            ),
            "preference_detail": (
                "读取四项偏好原文与逐项满足情况",
                self._preference_detail,
            ),
            "source_lookup": (
                "按 S 序号读取来源名称与版本",
                self._source_lookup,
            ),
        }

    def describe(self) -> list[dict[str, Any]]:
        return [
            {"name": name, "description": desc} for name, (desc, _) in sorted(self._tools.items())
        ]

    def call(self, name: Any, args: Any) -> dict[str, Any]:
        if not isinstance(name, str) or name not in self._tools:
            raise ToolNotFoundError(f"unknown tool: {name!r}")
        if not isinstance(args, dict):
            raise ToolArgumentError("arguments must be an object")
        _, handler = self._tools[name]
        observation = handler(args)
        return {
            "tool": name,
            "args": args,
            "observation": observation,
            "observation_sha256": _sha(observation),
        }

    def _school_overview(self, args: dict[str, Any]) -> dict[str, Any]:
        _only(args, ())
        facts = self.facts
        return {
            "as_of": facts["as_of"],
            "student": facts["student"],
            "preferences": facts["preferences"],
            "targets": facts["targets"],
            "counts": facts["counts"],
            "schools": [
                {
                    "school_id": row["school_id"],
                    "name": row["name"],
                    "city": row["city"],
                    "delta": row["delta"],
                    "eligible": row["eligible"],
                    "tier": row["tier"],
                }
                for row in facts["schools"]
            ],
            "problem_codes": [row["code"] for row in facts["problems"]],
        }

    def _school_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        school_id = _require_str(args, "school_id")
        _only(args, ("school_id",))
        row = self._schools.get(school_id)
        if row is None:
            raise ToolArgumentError(f"unknown school_id: {school_id}")
        return dict(row)

    def _tier_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        tier = _require_str(args, "tier")
        _only(args, ("tier",))
        allowed = (*TIERS, EXCLUDED_TIER)
        if tier not in allowed:
            raise ToolArgumentError(f"tier must be one of {allowed}")
        rows = [
            {
                "school_id": row["school_id"],
                "name": row["name"],
                "city": row["city"],
                "delta": row["delta"],
                "line": row["line"],
                "line_year": row["line_year"],
                "soft_flags": row["soft_flags"],
                "reject_reasons": row["reject_reasons"],
            }
            for row in self.facts["schools"]
            if row["tier"] == tier
        ]
        return {"tier": tier, "count": len(rows), "schools": rows}

    def _problem_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        code = _require_str(args, "code")
        _only(args, ("code",))
        rows = [item for item in self.facts["problems"] if item["code"] == code]
        if not rows:
            raise ToolArgumentError(f"unknown problem code: {code}")
        return {"code": code, "count": len(rows), "items": rows}

    def _ranking_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        _only(args, ())
        schools = self._schools
        return {
            "ranking": [
                {
                    "position": index,
                    "school_id": school_id,
                    "name": schools[school_id]["name"],
                    "tier": schools[school_id]["tier"],
                    "delta": schools[school_id]["delta"],
                }
                for index, school_id in enumerate(self.facts["ranking"], start=1)
            ]
        }

    def _preference_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        _only(args, ())
        return {
            "preferences": self.facts["preferences"],
            "preference_rows": self.facts["preference_rows"],
        }

    def _source_lookup(self, args: dict[str, Any]) -> dict[str, Any]:
        source_id = _require_str(args, "source_id")
        _only(args, ("source_id",))
        if not source_id.startswith("S") or not source_id[1:].isdigit():
            raise ToolArgumentError("source_id must look like S1")
        position = int(source_id[1:]) - 1
        if position < 0 or position >= len(self.source_refs):
            raise ToolArgumentError(f"unknown source: {source_id}")
        return {"source_id": source_id, **self.source_refs[position]}
