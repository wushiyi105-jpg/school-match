"""Build a gate-passing synthetic model answer from deterministic facts."""
from __future__ import annotations

from typing import Any

TIER_NOTE = {
    "冲": "可作为冲刺志愿，但需接受落榜风险",
    "稳": "作为主力志愿，录取概率相对均衡",
    "保": "作为兜底志愿，分数留有余量",
}


def candidates(facts: dict[str, Any]) -> list[dict[str, Any]]:
    return [row for row in facts["schools"] if row["eligible"]]


def risk_line(problem: dict[str, Any], facts: dict[str, Any]) -> str:
    code = problem["code"]
    rows = {row["school_id"]: row for row in facts["schools"]}
    if code == "B-NO-SAFE":
        return "可报候选中缺少保档院校，保底缺口明显，建议补充分差 +15 分以上的院校再定稿。"
    if code == "B-NO-CANDIDATE":
        return "全部院校未通过硬条件，当前无可报院校，需放宽城市或选科条件后重新匹配。"
    if code == "B-SOFT-ONLY":
        return "可报候选都存在城市、性质或学费冲突，偏好冲突未解决，需家庭先定优先级。"
    if code == "B-TARGET-FAR":
        row = rows.get(problem["anchor"], {})
        return (
            f"目标校 {row.get('name', problem['anchor'])} 分差 {row.get('delta', 0)} 分，"
            "低于冲档下限，目标校分差不足需调整预期。"
        )
    if code == "B-BATCH-MISS":
        return "有院校因批次不符被剔除，目标批次无可报院校，需另找同批次备选。"
    if code == "R-SMALL-POOL":
        return f"可报候选仅 {facts['counts']['candidates']} 所，候选偏少，建议向邻近城市补充梯度。"
    if code == "R-TUITION":
        over = [row for row in candidates(facts) if "学费超预算" in row["soft_flags"]]
        top = max((row["tuition"] for row in over), default=0)
        return f"存在学费超预算候选，最高 {top} 元/年，需确认家庭预算是否放宽。"
    if code == "R-STALE":
        return f"部分院校录取线早于 {facts['as_of'][:4]} 年，数据待更新，填报前须核对最新投档线。"
    return problem["detail"]


def pref_rows(facts: dict[str, Any]) -> list[dict[str, str]]:
    prefs = facts["preferences"]
    pool = candidates(facts)
    non_city = sum(1 for row in pool if row["city"] not in prefs["cities"])
    other_type = sum(1 for row in pool if row["school_type"] != prefs["school_type"])
    over = sum(1 for row in pool if row["tuition"] > prefs["tuition_max"])
    return [
        {
            "pref": "cities",
            "note": (
                f"首选{'、'.join(prefs['cities'])}；可报候选 {len(pool)} 所中 {non_city} 所"
                "位于非首选城市，仅在梯度需要时保留。"
            ),
        },
        {
            "pref": "school_type",
            "note": (
                f"优先{prefs['school_type']}；可报候选中有 {other_type} 所性质不符，"
                "已标注复核。"
            ),
        },
        {
            "pref": "boarding",
            "note": "接受寄宿；可报候选均可住校，暂不需要走读或租房方案。",
        },
        {
            "pref": "tuition_max",
            "note": (
                f"学费上限 {prefs['tuition_max']} 元/年；{over} 所候选超出，"
                "需确认是否放宽预算。"
            ),
        },
    ]


def valid_output(facts: dict[str, Any]) -> dict[str, Any]:
    counts = facts["counts"]
    pool = candidates(facts)
    summary = (
        f"本次共 {counts['schools']} 所院校参与硬条件匹配，可报 {counts['candidates']} 所，"
        f"冲 {counts['rush']} 所、稳 {counts['stable']} 所、保 {counts['safe']} 所。"
        f"考生 {facts['student']['score']} 分，建议按冲稳保顺序填报，"
        "冲击志愿放在最前，保档志愿必须留在最后作为兜底；"
        "目标校差距、批次剔除与学费冲突已在风险中逐条说明；"
        "确认前请核对最新录取线与招生计划。"
    )
    tiers = []
    for row in pool:
        tiers.append(
            {
                "school_id": row["school_id"],
                "tier": row["tier"],
                "reason": (
                    f"分差 {row['delta']} 分，位于{row['tier']}档；"
                    f"{row['city']} · {row['tag']}，录取线 {row['line']} 分"
                    f"（{row['line_year']}），{TIER_NOTE[row['tier']]}"
                ),
            }
        )
    risks = [risk_line(problem, facts) for problem in facts["problems"]][:4]
    checkpoints = [
        "致电省考试院确认填报批次与志愿数量限制，避免顺序填错。",
        "核实旧年份录取线院校的最新投档线，防止沿用过期数据。",
        "与家长确认超预算院校的学费是否可以接受，再定志愿顺序。",
    ]
    return {
        "summary": summary,
        "tiers": tiers,
        "combination": facts["ranking"][:8],
        "preferences": pref_rows(facts),
        "risks": risks,
        "checkpoints": checkpoints,
    }
