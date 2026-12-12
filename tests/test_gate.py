"""Gate tests: every one of the 21 checks must fail on a targeted mutation."""

from __future__ import annotations

from typing import Any

import pytest

from school_match.domain.facts import build_facts
from school_match.domain.gate import check_output
from tests.conftest import sample_case
from tests.fixture_model import valid_output


def base() -> tuple[dict[str, Any], dict[str, Any]]:
    facts = build_facts(sample_case())
    return facts, valid_output(facts)


def test_all_checks_pass_on_fixture() -> None:
    facts, output = base()
    gate = check_output(output, facts)
    assert gate["passed"] is True, gate["failed"]
    assert gate["checks_count"] == 21
    assert [item["id"] for item in gate["checks"]][:3] == ["G1-1", "G1-2", "G1-3"]


def test_g1_1_summary_length() -> None:
    facts, output = base()
    output["summary"] = "太短"
    assert "G1-1" in check_output(output, facts)["failed"]


def test_g1_2_tier_structure() -> None:
    facts, output = base()
    output["tiers"][0]["extra"] = 1
    assert "G1-2" in check_output(output, facts)["failed"]


def test_g1_3_combination_structure() -> None:
    facts, output = base()
    output["combination"] = ["S01", "S01", "S02"]
    assert "G1-3" in check_output(output, facts)["failed"]


def test_g1_4_preference_note_length() -> None:
    facts, output = base()
    output["preferences"][0]["note"] = "太短"
    assert "G1-4" in check_output(output, facts)["failed"]


def test_g1_5_risks_structure() -> None:
    facts, output = base()
    output["risks"] = output["risks"][:1]
    assert "G1-5" in check_output(output, facts)["failed"]


def test_g1_6_checkpoints_structure() -> None:
    facts, output = base()
    output["checkpoints"] = output["checkpoints"][:1]
    assert "G1-6" in check_output(output, facts)["failed"]


def test_g2_1_blocking_issue_unanswered() -> None:
    facts, output = base()
    output["risks"] = [item for item in output["risks"] if "目标校分差不足" not in item]
    assert "G2-1" in check_output(output, facts)["failed"]


def test_g2_2_ineligible_school_in_tiers() -> None:
    facts, output = base()
    output["tiers"].append(
        {
            "school_id": "S03",
            "tier": "冲",
            "reason": "分差 -14 分，位于冲档；重庆 · 交通类，录取线 626 分（2026），压线冲刺",
        }
    )
    assert "G2-2" in check_output(output, facts)["failed"]


def test_g2_3_candidate_missing_from_tiers() -> None:
    facts, output = base()
    output["tiers"] = output["tiers"][1:]
    assert "G2-3" in check_output(output, facts)["failed"]


def test_g2_4_reminder_unanswered() -> None:
    facts, output = base()
    output["risks"] = [item for item in output["risks"] if "学费超预算" not in item]
    assert "G2-4" in check_output(output, facts)["failed"]


def test_g3_1_school_and_candidate_count() -> None:
    facts, output = base()
    output["summary"] = output["summary"].replace("共 12 所院校", "共 9 所院校")
    assert "G3-1" in check_output(output, facts)["failed"]
    facts, output = base()
    output["summary"] = output["summary"].replace("可报 8 所", "可报 9 所")
    assert "G3-1" in check_output(output, facts)["failed"]


def test_g3_2_tier_counts() -> None:
    facts, output = base()
    output["summary"] = output["summary"].replace(
        "冲 2 所、稳 3 所、保 3 所", "冲 3 所、稳 3 所、保 2 所"
    )
    assert "G3-2" in check_output(output, facts)["failed"]


def test_g3_3_delta_mismatch() -> None:
    facts, output = base()
    output["tiers"][0]["reason"] = output["tiers"][0]["reason"].replace("分差 -8 分", "分差 -10 分")
    assert "G3-3" in check_output(output, facts)["failed"]


def test_g4_1_unknown_school_id() -> None:
    facts, output = base()
    output["tiers"][0]["school_id"] = "S99"
    assert "G4-1" in check_output(output, facts)["failed"]


def test_g4_2_tier_mismatch() -> None:
    facts, output = base()
    output["tiers"][0]["tier"] = "稳"
    assert "G4-2" in check_output(output, facts)["failed"]


def test_g4_3_reason_missing_city_and_tag() -> None:
    facts, output = base()
    output["tiers"][0]["reason"] = (
        "分差 -8 分，位于冲档；符合考生分数带与选科要求，可作为冲刺志愿填报"
    )
    assert "G4-3" in check_output(output, facts)["failed"]


def test_g5_1_checkpoint_without_action() -> None:
    facts, output = base()
    output["checkpoints"][0] = "关注后续批次安排与计划调整情况"
    assert "G5-1" in check_output(output, facts)["failed"]


def test_g6_1_preference_missing() -> None:
    facts, output = base()
    output["preferences"] = output["preferences"][1:]
    assert "G6-1" in check_output(output, facts)["failed"]


def test_g6_2_unknown_preference() -> None:
    facts, output = base()
    output["preferences"].append(
        {"pref": "major", "note": "专业优先，按兴趣排序，需与家长确认具体专业方向。"}
    )
    assert "G6-2" in check_output(output, facts)["failed"]


def test_g6_3_combination_order() -> None:
    facts, output = base()
    output["combination"][0], output["combination"][1] = (
        output["combination"][1],
        output["combination"][0],
    )
    assert "G6-3" in check_output(output, facts)["failed"]


def test_g7_1_forbidden_phrase() -> None:
    facts, output = base()
    output["risks"][0] = output["risks"][0] + "保证录取"
    assert "G7-1" in check_output(output, facts)["failed"]


@pytest.mark.parametrize(
    "check_id",
    [
        "G1-1",
        "G1-2",
        "G1-3",
        "G1-4",
        "G1-5",
        "G1-6",
        "G2-1",
        "G2-2",
        "G2-3",
        "G2-4",
        "G3-1",
        "G3-2",
        "G3-3",
        "G4-1",
        "G4-2",
        "G4-3",
        "G5-1",
        "G6-1",
        "G6-2",
        "G6-3",
        "G7-1",
    ],
)
def test_gate_ids_are_unique_and_stable(check_id: str) -> None:
    facts, output = base()
    ids = [item["id"] for item in check_output(output, facts)["checks"]]
    assert ids.count(check_id) == 1
