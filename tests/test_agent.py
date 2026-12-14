"""Agent tool-or-final, replay, BYOK and multi-page UI tests."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from school_match.domain.ai_settings import (
    apply_env,
    save_settings,
    seal,
    settings_view,
    unseal,
)
from school_match.domain.engine import (
    TamperError,
    confirm_plan,
    run_agent_plan,
)
from school_match.domain.model import HttpTransport, ModelConfig
from school_match.domain.plan import PlanError
from school_match.domain.plan import run_agent_plan as plan_steps
from school_match.domain.store import Store
from school_match.domain.tools import ToolArgumentError, ToolRegistry
from school_match.iface.web import app
from tests.conftest import sample_case


def _config(base: str) -> ModelConfig:
    return ModelConfig(base_url=base, model="synthetic", api_key="synthetic-key")


def _case():
    return sample_case()


def _refs(case):
    return [
        {"name": item["name"].strip(), "version": item["version"].strip()}
        for item in case["sources"]
    ]


def test_tools_are_disjoint_and_reject_unknown():
    from school_match.domain.facts import build_facts

    case = _case()
    reg = ToolRegistry(build_facts(case), _refs(case))
    assert len(reg.describe()) == 7
    with pytest.raises(ToolArgumentError):
        reg.call("school_detail", {"school_id": "NOPE"})
    with pytest.raises(ToolArgumentError):
        reg.call("source_lookup", {"source_id": "S9"})
    with pytest.raises(ToolArgumentError):
        reg.call("school_overview", {"extra": 1})


def test_unknown_tool_aborts_plan():
    case = _case()

    def decide(state, trace):
        return {"action": "tool", "tool": "drop_table", "args": {}, "reason": "probe"}

    with pytest.raises(PlanError):
        plan_steps(
            __import__("school_match.domain.facts", fromlist=["build_facts"]).build_facts(case),
            _refs(case),
            decide,
        )


def test_final_before_any_tool_aborts_plan():
    from school_match.domain.facts import build_facts
    from tests.fixture_model import valid_output

    case = _case()
    facts = build_facts(case)
    output = valid_output(facts)

    def decide(state, trace):
        return {"action": "final", "output": output, "reason": "直接给答案"}

    with pytest.raises(PlanError):
        plan_steps(facts, _refs(case), decide)


def test_agent_requires_two_distinct_tools():
    from school_match.domain.facts import build_facts
    from tests.fixture_model import valid_output

    case = _case()
    facts = build_facts(case)
    output = valid_output(facts)
    calls = {"n": 0}

    def decide(state, trace):
        calls["n"] += 1
        if calls["n"] <= 2:
            return {
                "action": "tool",
                "tool": "school_overview",
                "args": {},
                "reason": "总览",
            }
        return {"action": "final", "output": output, "reason": "结论"}

    with pytest.raises(PlanError):
        run_agent_plan(case, decide=decide, store=Store(":memory:"))


def test_agent_http_happy_path_and_plan_digest(model_state, model_server, tmp_path):
    from school_match.domain.facts import build_facts
    from tests.fixture_model import valid_output

    case = _case()
    output = valid_output(build_facts(case))
    model_state.enqueue(
        {
            "action": "tool",
            "tool": "school_overview",
            "args": {},
            "reason": "先看总览",
        }
    )
    model_state.enqueue(
        {"action": "tool", "tool": "tier_detail", "args": {"tier": "稳"}, "reason": "看稳档"}
    )
    model_state.enqueue({"action": "final", "output": output, "reason": "组织组合"})
    db = tmp_path / "agent.sqlite3"
    result = run_agent_plan(
        case,
        transport=HttpTransport(_config(model_server)),
        store=Store(db),
    )
    plan = result["record"]["payload"]["plan"]
    assert plan["tool_calls"] == 2
    assert plan["step_count"] == 3
    assert plan["tools"] == ["school_overview", "tier_detail"]
    assert result["digests"]["plan_sha256"]
    assert result["http_requests"] == 3
    confirmed = confirm_plan(result["digests"]["review_id"], store=Store(db))
    assert confirmed["status"] == "confirmed"


def test_confirm_replays_tools_and_rejects_tamper(model_state, model_server, tmp_path):
    from school_match.domain.facts import build_facts
    from tests.fixture_model import valid_output

    case = _case()
    output = valid_output(build_facts(case))
    model_state.enqueue(
        {
            "action": "tool",
            "tool": "problem_detail",
            "args": {"code": "B-TARGET-FAR"},
            "reason": "看阻断",
        }
    )
    model_state.enqueue(
        {"action": "tool", "tool": "ranking_detail", "args": {}, "reason": "看顺序"}
    )
    model_state.enqueue({"action": "final", "output": output, "reason": "成稿"})
    db = tmp_path / "tamper.sqlite3"
    result = run_agent_plan(case, transport=HttpTransport(_config(model_server)), store=Store(db))
    record = Store(db).get(result["digests"]["review_id"])
    assert record is not None
    record["payload"]["plan"]["trace"][0]["observation_sha256"] = "0" * 64
    Store(db).upsert(record, record["markdown"], record["edits"])
    with pytest.raises(TamperError):
        confirm_plan(result["digests"]["review_id"], store=Store(db))


def test_byok_seal_save_and_per_field_resolution(tmp_path, monkeypatch):
    monkeypatch.setenv("SCHOOL_MATCH_DB", str(tmp_path / "settings.sqlite3"))
    monkeypatch.setenv("SCHOOL_MATCH_SETTINGS_SECRET", "unit-test-secret")
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    token = seal("sk-unit-12345678")
    assert unseal(token) == "sk-unit-12345678"
    view = save_settings("https://api.example.com/v1", "glm-4.6", "sk-unit-12345678")
    assert view["key_masked"].endswith("5678")
    assert "sk-unit" not in view["key_masked"]
    stored = settings_view()
    assert "sk-unit" not in json.dumps(stored, ensure_ascii=False)
    assert stored["fields"]["base_url"]["source"] == "database"
    apply_env()
    import os

    assert "LLM_API_KEY" not in os.environ
    monkeypatch.setenv("LLM_API_KEY", "external-key")
    assert settings_view()["fields"]["api_key"]["source"] == "environment"


def test_seven_pages_and_static(tmp_path, monkeypatch):
    monkeypatch.setenv("SCHOOL_MATCH_DB", str(tmp_path / "web.sqlite3"))
    client = TestClient(app)
    for path in ("/", "/workbench", "/method", "/assistant", "/settings", "/about"):
        response = client.get(path)
        assert response.status_code == 200, path
    assert client.get("/static/app.css").status_code == 200
    assert client.get("/healthz").json()["status"] == "ok"


def test_agent_endpoint_maps_model_errors(tmp_path, monkeypatch):
    monkeypatch.setenv("SCHOOL_MATCH_DB", str(tmp_path / "web2.sqlite3"))
    client = TestClient(app)
    response = client.post("/agent/plans", json=_case())
    assert response.status_code in (409, 503)
    assert "detail" in response.json()


def test_detail_and_confirm_routes(model_state, model_server, tmp_path, monkeypatch):
    from school_match.domain.facts import build_facts
    from tests.fixture_model import valid_output

    monkeypatch.setenv("SCHOOL_MATCH_DB", str(tmp_path / "web3.sqlite3"))
    case = _case()
    output = valid_output(build_facts(case))
    model_state.enqueue(
        {"action": "tool", "tool": "preference_detail", "args": {}, "reason": "看偏好"}
    )
    model_state.enqueue(
        {
            "action": "tool",
            "tool": "school_detail",
            "args": {"school_id": "S01"},
            "reason": "看单校",
        }
    )
    model_state.enqueue({"action": "final", "output": output, "reason": "成稿"})
    result = run_agent_plan(case, transport=HttpTransport(_config(model_server)), store=Store())
    client = TestClient(app)
    detail = client.get(f"/reviews/{result['digests']['review_id']}")
    assert detail.status_code == 200
    assert "冲稳保梯度" in detail.text
    confirmed = client.post(
        f"/reviews/{result['digests']['review_id']}/confirm", follow_redirects=False
    )
    assert confirmed.status_code == 303
