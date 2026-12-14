"""Markdown rendering for the school match plan."""

from __future__ import annotations

from typing import Any

from school_match.domain.spec import ARTIFACT_KIND, TIERS


def _cell(value: Any) -> str:
    text = str(value).replace("|", "/").replace("\n", " ").strip()
    return text or "-"


def render_sheet(
    case: dict[str, Any],
    facts: dict[str, Any],
    output: dict[str, Any],
    gate: dict[str, Any],
    digests: dict[str, str],
) -> str:
    counts = facts["counts"]
    student = facts["student"]
    lines: list[str] = []
    lines.append(f"# {case['title']} · {ARTIFACT_KIND}")
    lines.append("")
    lines.append(f"- 方案编号：`{case['case_id']}`")
    lines.append(f"- 考生：{student['name']} / {student['province']} / {student['batch']}")
    lines.append(f"- 分数 {student['score']} 分，选科：" + "、".join(student["subjects"]))
    lines.append(f"- 填报年份：{facts['as_of']}")
    lines.append(
        f"- 院校 {counts['schools']} 所，可报 {counts['candidates']} 所，"
        f"冲 {counts['rush']} / 稳 {counts['stable']} / 保 {counts['safe']}，"
        f"不匹配 {counts['excluded']} 所"
    )

    lines.append("")
    lines.append("## 1. 用户偏好")
    lines.append("")
    lines.append("| 维度 | 取值 |")
    lines.append("| --- | --- |")
    for row in facts["preference_rows"]:
        lines.append(f"| {row['label']} | {_cell(row['value'])} |")
    if facts["targets"]:
        lines.append("")
        lines.append("目标院校：" + "、".join(facts["targets"]))

    lines.append("")
    lines.append("## 2. 院校硬条件匹配")
    lines.append("")
    lines.append("| 院校 | 城市 | 批次 | 录取线 | 分差 | 硬条件 | 分档 | 软偏好 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for row in facts["schools"]:
        hard = "通过" if row["eligible"] else "、".join(row["reject_reasons"])
        soft = "、".join(row["soft_flags"]) or "-"
        lines.append(
            f"| {row['name']}（{row['school_id']}） | {_cell(row['city'])} | "
            f"{_cell(row['batch'])} | {row['line']} | {row['delta']} | {_cell(hard)} | "
            f"{row['tier']} | {_cell(soft)} |"
        )

    lines.append("")
    lines.append("## 3. 冲稳保分档与推荐顺序")
    lines.append("")
    for tier in TIERS:
        members = [row for row in facts["schools"] if row["tier"] == tier]
        lines.append(f"### {tier}档（{len(members)} 所）")
        lines.append("")
        if members:
            for row in members:
                lines.append(
                    f"- {row['school_id']} {row['name']}：分差 {row['delta']} 分，"
                    f"录取线 {row['line']}（{row['line_year']}）"
                )
        else:
            lines.append("- 无")
        lines.append("")
    ranking_text = " → ".join(facts["ranking"]) if facts["ranking"] else "无"
    lines.append("推荐顺序：" + ranking_text)

    lines.append("")
    lines.append("## 4. 规则命中清单")
    lines.append("")
    lines.append(
        f"共 {counts['problems']} 条（阻断 {counts['blocking']}，提醒 {counts['reminders']}）。"
    )
    lines.append("")
    for problem in facts["problems"]:
        lines.append(
            f"- **{problem['code']}**（{problem['severity']}）：{problem['detail']}；"
            f"依据：{problem['basis']}"
        )

    lines.append("")
    lines.append("## 5. 梯度对照方案")
    lines.append("")
    lines.append(output["summary"])
    lines.append("")
    for item in output["tiers"]:
        row = next(
            (school for school in facts["schools"] if school["school_id"] == item["school_id"]),
            None,
        )
        name = row["name"] if row else item["school_id"]
        lines.append(f"### {item['school_id']} · {name}（{item['tier']}）")
        lines.append("")
        lines.append(item["reason"])

    lines.append("")
    lines.append("## 6. 志愿组合与偏好说明")
    lines.append("")
    lines.append("志愿顺序：" + " → ".join(output["combination"]))
    lines.append("")
    lines.append("| 偏好维度 | 说明 |")
    lines.append("| --- | --- |")
    for item in output["preferences"]:
        lines.append(f"| {_cell(item['pref'])} | {_cell(item['note'])} |")

    lines.append("")
    lines.append("## 7. 风险与待确认")
    lines.append("")
    for item in output["risks"]:
        lines.append(f"- {item}")
    lines.append("")
    for item in output["checkpoints"]:
        lines.append(f"- [ ] {item}")

    lines.append("")
    lines.append("## 8. 来源与摘要")
    lines.append("")
    lines.append(
        f"门禁 {gate['checks_count']} 项，"
        f"通过 {gate['checks_count'] - len(gate['failed'])} 项，失败 {len(gate['failed'])} 项。"
    )
    if gate["failed"]:
        lines.append("未通过：" + "、".join(gate["failed"]))
    lines.append("")
    for source in case.get("sources", []):
        lines.append(f"- {source.get('name')}（{source.get('version')}）")
    lines.append("")
    lines.append(f"- 输入摘要：`{digests['input_sha256']}`")
    lines.append(f"- 事实摘要：`{digests['facts_sha256']}`")
    lines.append(f"- 原模型稿摘要：`{digests.get('original_output_sha256', '-')}`")
    lines.append(f"- 模型输出摘要：`{digests.get('model_output_sha256', '-')}`")
    lines.append(f"- 编辑终稿摘要：`{digests['final_sha256']}`")
    lines.append(f"- 方案编号：`{digests['review_id']}`")
    lines.append("")
    lines.append("> 分差、分档与候选资格由程序确定性计算；")
    lines.append("> 模型只在可报候选内组织组合，不得改写数字。")
    return "\n".join(lines) + "\n"
