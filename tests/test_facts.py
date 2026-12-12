"""Deterministic facts tests: eligibility, tiering, soft flags and problems."""

from __future__ import annotations

import copy

import pytest

from school_match.domain.facts import FactsError, build_facts
from tests.conftest import sample_case


def _rows(facts: dict) -> dict[str, dict]:
    return {row["school_id"]: row for row in facts["schools"]}


def _single_school_case(line: int, **overrides) -> dict:
    case = copy.deepcopy(sample_case())
    school = case["facts"]["schools"][0]
    school["line"] = line
    school.update(overrides)
    case["facts"]["schools"] = [school]
    case["facts"]["target_schools"] = []
    return case


def test_sample_counts() -> None:
    facts = build_facts(sample_case())
    counts = facts["counts"]
    assert counts["schools"] == 12
    assert counts["candidates"] == 8
    assert (counts["rush"], counts["stable"], counts["safe"]) == (2, 3, 3)
    assert counts["excluded"] == 4
    assert counts["soft_flags"] == 4


def test_tier_by_delta() -> None:
    rows = _rows(build_facts(sample_case()))
    assert rows["S01"]["delta"] == -8 and rows["S01"]["tier"] == "冲"
    assert rows["S04"]["delta"] == 4 and rows["S04"]["tier"] == "稳"
    assert rows["S07"]["delta"] == 22 and rows["S07"]["tier"] == "保"
    assert rows["S03"]["tier"] == "不匹配"


def test_reject_reasons() -> None:
    rows = _rows(build_facts(sample_case()))
    assert rows["S03"]["reject_reasons"] == ["分差过大"]
    assert rows["S10"]["reject_reasons"] == ["批次不符"]
    assert rows["S11"]["reject_reasons"] == ["选科不符"]
    assert rows["S12"]["reject_reasons"] == ["区域不符"]
    assert all(not rows[key]["eligible"] for key in ("S03", "S10", "S11", "S12"))


def test_soft_flags() -> None:
    rows = _rows(build_facts(sample_case()))
    assert rows["S02"]["soft_flags"] == ["学费超预算"]
    assert rows["S08"]["soft_flags"] == ["非首选城市"]
    assert set(rows["S09"]["soft_flags"]) == {"办学性质不符", "学费超预算"}
    assert rows["S01"]["soft_flags"] == []


def test_ranking_orders_by_tier_then_delta() -> None:
    facts = build_facts(sample_case())
    assert facts["ranking"] == ["S01", "S02", "S04", "S05", "S06", "S07", "S08", "S09"]
    assert len(set(facts["ranking"])) == len(facts["ranking"])


def test_delta_boundaries() -> None:
    assert build_facts(_single_school_case(624))["schools"][0]["tier"] == "冲"
    assert build_facts(_single_school_case(625))["schools"][0]["tier"] == "不匹配"
    assert build_facts(_single_school_case(612))["schools"][0]["tier"] == "稳"
    assert build_facts(_single_school_case(597))["schools"][0]["tier"] == "保"


def test_problems_codes_and_counts() -> None:
    facts = build_facts(sample_case())
    codes = [problem["code"] for problem in facts["problems"]]
    assert codes == ["B-TARGET-FAR", "B-BATCH-MISS", "R-TUITION", "R-STALE"]
    assert facts["counts"]["blocking"] == 2
    assert facts["counts"]["reminders"] == 2
    assert facts["counts"]["by_code"]["B-TARGET-FAR"] == 1


def test_small_pool_problem() -> None:
    case = copy.deepcopy(sample_case())
    case["facts"]["schools"] = case["facts"]["schools"][:3]
    case["facts"]["schools"][0]["line"] = 610
    case["facts"]["schools"][1]["line"] = 630
    facts = build_facts(case)
    assert facts["counts"]["candidates"] == 1
    assert "R-SMALL-POOL" in {problem["code"] for problem in facts["problems"]}


def test_no_safe_problem() -> None:
    case = copy.deepcopy(sample_case())
    for school in case["facts"]["schools"]:
        school["line"] = max(school["line"], 606)
    facts = build_facts(case)
    codes = {problem["code"] for problem in facts["problems"]}
    assert "B-NO-SAFE" in codes


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda c: c["facts"]["student"].update({"score": 900}), "score"),
        (lambda c: c["facts"]["schools"][1].update({"school_id": "S01"}), "unique"),
        (lambda c: c["facts"].update({"target_schools": ["S99"]}), "unknown"),
        (lambda c: c["facts"].pop("as_of"), "as_of"),
        (lambda c: c["facts"]["preferences"].update({"boarding": "yes"}), "boarding"),
        (lambda c: c["facts"]["student"].update({"subjects": []}), "subjects"),
    ],
)
def test_validation_errors(mutate, message: str) -> None:
    case = copy.deepcopy(sample_case())
    mutate(case)
    with pytest.raises(FactsError, match=message):
        build_facts(case)
