"""Deterministic eligibility, tiering and problem detection for school_match."""

from __future__ import annotations

from datetime import date
from typing import Any

from school_match.domain.spec import (
    EXCLUDED_TIER,
    RUSH_FLOOR,
    SAFE_FLOOR,
    SMALL_POOL,
    STABLE_FLOOR,
    TUITION_KEY,
)


class FactsError(ValueError):
    """Raised when the program cannot derive deterministic eligibility facts."""


def _require(mapping: Any, field: str, label: str) -> Any:
    if not isinstance(mapping, dict) or field not in mapping:
        raise FactsError(f"{label} must contain {field}")
    return mapping[field]


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise FactsError(f"{label} must be a non-empty string")
    return value.strip()


def _int(value: Any, label: str, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise FactsError(f"{label} must be an integer")
    if not low <= value <= high:
        raise FactsError(f"{label} must be between {low} and {high}")
    return value


def _bool(value: Any, label: str) -> bool:
    if not isinstance(value, bool):
        raise FactsError(f"{label} must be a boolean")
    return value


def _str_list(value: Any, label: str) -> list[str]:
    if not isinstance(value, list) or not value:
        raise FactsError(f"{label} must be a non-empty array")
    items = [_text(item, f"{label}[]") for item in value]
    if len(set(items)) != len(items):
        raise FactsError(f"{label} must not contain duplicates")
    return items


def _student(raw: Any) -> dict[str, Any]:
    return {
        "name": _text(_require(raw, "name", "student"), "student.name"),
        "score": _int(_require(raw, "score", "student"), "student.score", 0, 750),
        "province": _text(_require(raw, "province", "student"), "student.province"),
        "batch": _text(_require(raw, "batch", "student"), "student.batch"),
        "subjects": _str_list(_require(raw, "subjects", "student"), "student.subjects"),
    }


def _preferences(raw: Any) -> dict[str, Any]:
    return {
        "cities": _str_list(_require(raw, "cities", "preferences"), "preferences.cities"),
        "school_type": _text(
            _require(raw, "school_type", "preferences"), "preferences.school_type"
        ),
        "boarding": _bool(_require(raw, "boarding", "preferences"), "preferences.boarding"),
        TUITION_KEY: _int(
            _require(raw, TUITION_KEY, "preferences"), "preferences.tuition_max", 0, 200000
        ),
    }


def _school(raw: Any, index: int) -> dict[str, Any]:
    label = f"schools[{index}]"
    if not isinstance(raw, dict):
        raise FactsError(f"{label} must be an object")
    return {
        "school_id": _text(_require(raw, "school_id", label), f"{label}.school_id"),
        "name": _text(_require(raw, "name", label), f"{label}.name"),
        "city": _text(_require(raw, "city", label), f"{label}.city"),
        "batch": _text(_require(raw, "batch", label), f"{label}.batch"),
        "line": _int(_require(raw, "line", label), f"{label}.line", 0, 750),
        "line_year": _int(_require(raw, "line_year", label), f"{label}.line_year", 2000, 2100),
        "school_type": _text(_require(raw, "school_type", label), f"{label}.school_type"),
        "boarding": _bool(_require(raw, "boarding", label), f"{label}.boarding"),
        "tuition": _int(_require(raw, "tuition", label), f"{label}.tuition", 0, 200000),
        "subjects_required": _str_list(
            _require(raw, "subjects_required", label), f"{label}.subjects_required"
        ),
        "enroll_provinces": _str_list(
            _require(raw, "enroll_provinces", label), f"{label}.enroll_provinces"
        ),
        "tag": _text(_require(raw, "tag", label), f"{label}.tag"),
    }


def _tier(delta: int) -> str:
    if delta < RUSH_FLOOR:
        return EXCLUDED_TIER
    if delta < STABLE_FLOOR:
        return "冲"
    if delta < SAFE_FLOOR:
        return "稳"
    return "保"


def _soft_flags(school: dict[str, Any], preferences: dict[str, Any], delta: int) -> list[str]:
    flags: list[str] = []
    if school["city"] not in preferences["cities"]:
        flags.append("非首选城市")
    if school["school_type"] != preferences["school_type"]:
        flags.append("办学性质不符")
    if preferences["boarding"] and not school["boarding"]:
        flags.append("不能住校")
    if school["tuition"] > preferences[TUITION_KEY]:
        flags.append("学费超预算")
    return flags


def _evaluate(
    school: dict[str, Any], student: dict[str, Any], preferences: dict[str, Any]
) -> dict[str, Any]:
    delta = student["score"] - school["line"]
    hard: list[str] = []
    if school["batch"] != student["batch"]:
        hard.append("批次不符")
    missing = [item for item in school["subjects_required"] if item not in student["subjects"]]
    if missing:
        hard.append("选科不符")
    if student["province"] not in school["enroll_provinces"]:
        hard.append("区域不符")
    if not hard and delta < RUSH_FLOOR:
        hard.append("分差过大")
    tier = EXCLUDED_TIER if hard else _tier(delta)
    eligible = not hard
    return {
        "school_id": school["school_id"],
        "name": school["name"],
        "city": school["city"],
        "batch": school["batch"],
        "school_type": school["school_type"],
        "boarding": school["boarding"],
        "tuition": school["tuition"],
        "line": school["line"],
        "line_year": school["line_year"],
        "tag": school["tag"],
        "delta": delta,
        "eligible": eligible,
        "tier": tier,
        "reject_reasons": hard,
        "soft_flags": _soft_flags(school, preferences, delta) if eligible else [],
    }


def _sort_key(row: dict[str, Any]) -> tuple[int, int, str]:
    order = {"冲": 0, "稳": 1, "保": 2}
    return (order.get(row["tier"], 9), row["delta"], row["school_id"])


def _problems(rows: list[dict[str, Any]], targets: list[str], as_of: date) -> list[dict[str, str]]:
    candidates = [row for row in rows if row["eligible"]]
    problems: list[dict[str, str]] = []
    if not candidates:
        problems.append(
            {
                "code": "B-NO-CANDIDATE",
                "severity": "阻断",
                "anchor": "ALL",
                "detail": f"{len(rows)} 所院校全部未通过硬条件",
                "basis": "批次、选科、区域与分差条件同时收紧",
                "token": "无可报",
            }
        )
    safe = [row for row in candidates if row["tier"] == "保"]
    if candidates and not safe:
        problems.append(
            {
                "code": "B-NO-SAFE",
                "severity": "阻断",
                "anchor": "ALL",
                "detail": "可报 0 所保档院校，组合缺少兜底",
                "basis": "保档分差下限为 +15 分",
                "token": "保底缺口",
            }
        )
    if candidates and all(row["soft_flags"] for row in candidates):
        problems.append(
            {
                "code": "B-SOFT-ONLY",
                "severity": "阻断",
                "anchor": "ALL",
                "detail": "全部可报候选都存在偏好冲突",
                "basis": "城市、性质、寄宿与学费四项软偏好",
                "token": "偏好冲突未解决",
            }
        )
    target_rows = {row["school_id"]: row for row in rows}
    for target in targets:
        row = target_rows[target]
        if not row["eligible"] and "分差过大" in row["reject_reasons"]:
            problems.append(
                {
                    "code": "B-TARGET-FAR",
                    "severity": "阻断",
                    "anchor": target,
                    "detail": f"目标校 {row['name']} 分差 {row['delta']} 分",
                    "basis": "冲档下限为 -12 分",
                    "token": "目标校分差不足",
                }
            )
    if any("批次不符" in row["reject_reasons"] for row in rows):
        problems.append(
            {
                "code": "B-BATCH-MISS",
                "severity": "阻断",
                "anchor": "BATCH",
                "detail": "存在因批次不符被剔除的院校",
                "basis": "考生批次与院校批次必须一致",
                "token": "目标批次无可报",
            }
        )
    if 0 < len(candidates) < SMALL_POOL:
        problems.append(
            {
                "code": "R-SMALL-POOL",
                "severity": "提醒",
                "anchor": "ALL",
                "detail": f"可报候选仅 {len(candidates)} 所",
                "basis": f"候选少于 {SMALL_POOL} 所时组合空间偏窄",
                "token": "候选偏少",
            }
        )
    if any("学费超预算" in row["soft_flags"] for row in candidates):
        problems.append(
            {
                "code": "R-TUITION",
                "severity": "提醒",
                "anchor": "TUITION",
                "detail": "存在学费超预算的候选",
                "basis": "学费预算为纯软条件，可由家庭复核",
                "token": "学费超预算",
            }
        )
    stale = [row for row in candidates if row["line_year"] < as_of.year]
    if stale:
        problems.append(
            {
                "code": "R-STALE",
                "severity": "提醒",
                "anchor": "LINE",
                "detail": f"{len(stale)} 所候选使用旧年份录取线",
                "basis": f"填报年份为 {as_of.year}",
                "token": "数据待更新",
            }
        )
    return problems


def _preference_rows(preferences: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {"key": "cities", "label": "首选城市", "value": "、".join(preferences["cities"])},
        {"key": "school_type", "label": "办学性质", "value": preferences["school_type"]},
        {
            "key": "boarding",
            "label": "接受寄宿",
            "value": "是" if preferences["boarding"] else "否",
        },
        {
            "key": TUITION_KEY,
            "label": "学费上限",
            "value": f"{preferences[TUITION_KEY]} 元/年",
        },
    ]


def build_facts(case: dict[str, Any]) -> dict[str, Any]:
    facts = case.get("facts")
    if not isinstance(facts, dict):
        raise FactsError("facts must be an object")
    as_of_raw = _text(_require(facts, "as_of", "facts"), "facts.as_of")
    try:
        as_of = date.fromisoformat(as_of_raw)
    except ValueError as exc:
        raise FactsError("facts.as_of must be an ISO date") from exc
    student = _student(_require(facts, "student", "facts"))
    preferences = _preferences(_require(facts, "preferences", "facts"))
    raw_schools = _require(facts, "schools", "facts")
    if not isinstance(raw_schools, list) or not 1 <= len(raw_schools) <= 60:
        raise FactsError("facts.schools must be an array of 1-60 schools")
    schools = [_school(raw, index) for index, raw in enumerate(raw_schools)]
    ids = [school["school_id"] for school in schools]
    if len(set(ids)) != len(ids):
        raise FactsError("school_id must be unique")
    targets_raw = facts.get("target_schools", [])
    if not isinstance(targets_raw, list):
        raise FactsError("facts.target_schools must be an array")
    targets = [_text(item, "target_schools[]") for item in targets_raw]
    unknown = sorted(set(targets) - set(ids))
    if unknown:
        raise FactsError(f"target_schools unknown: {unknown}")

    rows = [_evaluate(school, student, preferences) for school in schools]
    rows.sort(key=_sort_key)
    candidates = [row for row in rows if row["eligible"]]
    problems = _problems(rows, targets, as_of)
    by_code: dict[str, int] = {}
    for problem in problems:
        by_code[problem["code"]] = by_code.get(problem["code"], 0) + 1
    counts = {
        "schools": len(rows),
        "candidates": len(candidates),
        "rush": sum(1 for row in candidates if row["tier"] == "冲"),
        "stable": sum(1 for row in candidates if row["tier"] == "稳"),
        "safe": sum(1 for row in candidates if row["tier"] == "保"),
        "excluded": len(rows) - len(candidates),
        "soft_flags": sum(len(row["soft_flags"]) for row in candidates),
        "targets": len(targets),
        "problems": len(problems),
        "blocking": sum(1 for item in problems if item["severity"] == "阻断"),
        "reminders": sum(1 for item in problems if item["severity"] == "提醒"),
        "by_code": by_code,
    }
    return {
        "as_of": as_of.isoformat(),
        "student": student,
        "preferences": preferences,
        "preference_rows": _preference_rows(preferences),
        "targets": targets,
        "schools": rows,
        "ranking": [row["school_id"] for row in candidates],
        "problems": problems,
        "counts": counts,
    }
