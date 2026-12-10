"""Seven families of gates that verify the model plan against program facts."""
from __future__ import annotations

from typing import Any

from school_match.domain.spec import (
    CONFIRM_WORDS,
    FORBIDDEN_PHRASES,
    LIMITS,
    PREF_KEYS,
    TIER_KEYS,
    TIERS,
)


def _texts(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _check(checks: list[dict[str, Any]], cid: str, name: str, ok: bool, detail: str = "") -> None:
    checks.append({"id": cid, "name": name, "ok": bool(ok), "detail": detail})


def _rows(facts: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["school_id"]: row for row in facts["schools"]}


def _candidates(facts: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["school_id"]: row for row in facts["schools"] if row["eligible"]}


def _pref_keys(facts: dict[str, Any]) -> list[str]:
    return [row["key"] for row in facts["preference_rows"]]


def check_output(output: dict[str, Any], facts: dict[str, Any]) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    rows = _rows(facts)
    candidates = _candidates(facts)
    counts = facts["counts"]
    summary = _texts(output.get("summary")).strip()
    tiers = output.get("tiers") if isinstance(output.get("tiers"), list) else []
    combination = output.get("combination") if isinstance(output.get("combination"), list) else []
    preferences = output.get("preferences") if isinstance(output.get("preferences"), list) else []
    risks = output.get("risks") if isinstance(output.get("risks"), list) else []
    checkpoints = output.get("checkpoints") if isinstance(output.get("checkpoints"), list) else []

    # G1 structure
    _check(
        checks,
        "G1-1",
        "summary 长度",
        LIMITS["summary_min"] <= len(summary) <= LIMITS["summary_max"],
        f"len={len(summary)}",
    )
    tiers_ok = LIMITS["tiers_min"] <= len(tiers) <= LIMITS["tiers_max"]
    tiers_detail = f"items={len(tiers)}"
    for item in tiers:
        if not isinstance(item, dict) or set(item) != set(TIER_KEYS):
            tiers_ok = False
            tiers_detail = "bad tier keys"
            break
        if item.get("tier") not in TIERS:
            tiers_ok = False
            tiers_detail = f"bad tier value {item.get('tier')}"
            break
        reason = _texts(item.get("reason")).strip()
        if not (LIMITS["reason_min"] <= len(reason) <= LIMITS["reason_max"]):
            tiers_ok = False
            tiers_detail = f"reason len={len(reason)}"
            break
    _check(checks, "G1-2", "tiers 结构", tiers_ok, tiers_detail)
    combination_ok = (
        LIMITS["combination_min"] <= len(combination) <= LIMITS["combination_max"]
        and all(isinstance(item, str) and item.strip() for item in combination)
        and len(set(combination)) == len(combination)
    )
    _check(checks, "G1-3", "combination 结构", combination_ok, f"items={len(combination)}")
    pref_ok = LIMITS["pref_min"] <= len(preferences) <= LIMITS["pref_max"]
    pref_detail = f"items={len(preferences)}"
    for item in preferences:
        if not isinstance(item, dict) or set(item) != set(PREF_KEYS):
            pref_ok = False
            pref_detail = "bad preference keys"
            break
        note = _texts(item.get("note")).strip()
        if not (LIMITS["pref_note_min"] <= len(note) <= LIMITS["pref_note_max"]):
            pref_ok = False
            pref_detail = f"note len={len(note)}"
            break
    _check(checks, "G1-4", "preferences 结构", pref_ok, pref_detail)
    _check(
        checks,
        "G1-5",
        "risks 结构",
        LIMITS["risk_min"] <= len(risks) <= LIMITS["risk_max"]
        and all(
            isinstance(item, str)
            and LIMITS["risk_text_min"] <= len(item.strip()) <= LIMITS["risk_text_max"]
            for item in risks
        ),
        f"items={len(risks)}",
    )
    _check(
        checks,
        "G1-6",
        "checkpoints 结构",
        LIMITS["checkpoint_min"] <= len(checkpoints) <= LIMITS["checkpoint_max"]
        and all(
            isinstance(item, str)
            and LIMITS["checkpoint_text_min"] <= len(item.strip()) <= LIMITS["checkpoint_text_max"]
            for item in checkpoints
        ),
        f"items={len(checkpoints)}",
    )

    # G2 coverage
    risk_blob = summary + " ".join(_texts(item) for item in risks)
    pref_blob = " ".join(
        _texts(item.get("note")) + _texts(item.get("pref"))
        for item in preferences
        if isinstance(item, dict)
    )
    blob = risk_blob + " " + pref_blob
    missing_blocking = [
        problem["code"]
        for problem in facts["problems"]
        if problem["severity"] == "阻断" and problem["token"] not in blob
    ]
    _check(checks, "G2-1", "阻断问题全覆盖", not missing_blocking, ",".join(missing_blocking))
    tier_ids = {
        _texts(item.get("school_id")).strip() for item in tiers if isinstance(item, dict)
    }
    stray = sorted(tier_ids - set(candidates))
    _check(checks, "G2-2", "分档不得含不匹配院校", not stray, ",".join(stray))
    uncovered = sorted(set(candidates) - tier_ids)
    _check(checks, "G2-3", "全部可报候选被分档", not uncovered, ",".join(uncovered))
    missing_reminder = [
        problem["code"]
        for problem in facts["problems"]
        if problem["severity"] == "提醒" and problem["token"] not in blob
    ]
    _check(checks, "G2-4", "提醒问题须说明", not missing_reminder, ",".join(missing_reminder))

    # G3 numbers
    summary_counts_ok = (
        f"共 {counts['schools']} 所院校" in summary and f"可报 {counts['candidates']} 所" in summary
    )
    _check(
        checks,
        "G3-1",
        "summary 院校与可报候选数",
        summary_counts_ok,
        f"expect 共 {counts['schools']} 所院校 / 可报 {counts['candidates']} 所",
    )
    tier_sentence = f"冲 {counts['rush']} 所、稳 {counts['stable']} 所、保 {counts['safe']} 所"
    _check(
        checks,
        "G3-2",
        "summary 冲稳保计数",
        tier_sentence in summary,
        f"expect {tier_sentence}",
    )
    delta_bad = []
    for item in tiers:
        if not isinstance(item, dict):
            continue
        row = rows.get(_texts(item.get("school_id")).strip())
        if row is None:
            delta_bad.append(f"{item.get('school_id')}:unknown")
            continue
        if f"分差 {row['delta']} 分" not in _texts(item.get("reason")):
            delta_bad.append(f"{row['school_id']}:delta")
    _check(checks, "G3-3", "分差与事实一致", not delta_bad, ",".join(delta_bad))

    # G4 evidence
    _check(
        checks,
        "G4-1",
        "院校编号真实存在",
        not [sid for sid in tier_ids if sid not in rows],
        ",".join(sorted(sid for sid in tier_ids if sid not in rows)),
    )
    tier_mismatch = []
    for item in tiers:
        if not isinstance(item, dict):
            continue
        sid = _texts(item.get("school_id")).strip()
        row = rows.get(sid)
        if row is not None and item.get("tier") != row["tier"]:
            tier_mismatch.append(f"{sid}:{item.get('tier')}!={row['tier']}")
    _check(checks, "G4-2", "分档须与程序一致", not tier_mismatch, ",".join(tier_mismatch))
    city_bad = []
    for item in tiers:
        if not isinstance(item, dict):
            continue
        sid = _texts(item.get("school_id")).strip()
        row = rows.get(sid)
        if row is None:
            continue
        reason = _texts(item.get("reason"))
        if row["city"] not in reason and row["tag"] not in reason:
            city_bad.append(sid)
    _check(checks, "G4-3", "理由须引用城市或标签", not city_bad, ",".join(city_bad))

    # G5 actionable
    confirm_bad = [
        str(index + 1)
        for index, item in enumerate(checkpoints)
        if isinstance(item, str) and not any(word in item for word in CONFIRM_WORDS)
    ]
    _check(checks, "G5-1", "待确认事项须含确认动作", not confirm_bad, ",".join(confirm_bad))

    # G6 preferences and order
    keys = {_texts(item.get("pref")).strip() for item in preferences if isinstance(item, dict)}
    expected_keys = set(_pref_keys(facts))
    missing_keys = expected_keys - keys
    stray_keys = keys - expected_keys
    _check(checks, "G6-1", "偏好维度全覆盖", not missing_keys, ",".join(sorted(missing_keys)))
    _check(checks, "G6-2", "偏好维度须为程序认可", not stray_keys, ",".join(sorted(stray_keys)))
    expected_order = facts["ranking"][: LIMITS["combination_max"]]
    _check(
        checks,
        "G6-3",
        "志愿顺序与推荐顺序一致",
        list(combination) == expected_order,
        f"expect {expected_order}",
    )

    # G7 forbidden
    forbid_blob = " ".join([summary, *(_texts(item) for item in risks), pref_blob])
    hits = [phrase for phrase in FORBIDDEN_PHRASES if phrase in forbid_blob]
    _check(checks, "G7-1", "禁用话术", not hits, ",".join(hits))

    failed = [item["id"] for item in checks if not item["ok"]]
    return {
        "passed": not failed,
        "checks": checks,
        "checks_count": len(checks),
        "failed": failed,
        "counts": {
            "tiers": len(tiers),
            "combination": len(combination),
            "preferences": len(preferences),
            "risks": len(risks),
            "checkpoints": len(checkpoints),
            "blocking": counts["blocking"],
            "reminders": counts["reminders"],
        },
    }
