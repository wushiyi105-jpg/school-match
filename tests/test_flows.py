"""End-to-end flows across engine, CLI, web and synthetic HTTP evidence."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from school_match.domain.engine import (
    ConfirmedVersionError,
    EditsRejected,
    GateFailure,
    TamperError,
    apply_edits,
    confirm_plan,
    run_plan,
)
from school_match.domain.facts import build_facts
from school_match.domain.model import HttpTransport, ModelConfig
from school_match.domain.store import Store
from school_match.iface.cli import app as cli_app
from school_match.iface.web import app as web_app
from tests.conftest import ModelState, sample_case
from tests.fixture_model import valid_output

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_PATH = ROOT / "examples" / "school-match-case.json"
runner = CliRunner()
client = TestClient(web_app)


def test_write_lf_keeps_lf_bytes(tmp_path: Path) -> None:
    from school_match.iface.cli import _write_lf

    path = tmp_path / "sheet.md"
    _write_lf(path, "第一行\n第二行\n")
    assert path.read_bytes() == "第一行\n第二行\n".encode()


def _config(base_url: str) -> ModelConfig:
    return ModelConfig(base_url=base_url, model="synthetic", api_key="test", timeout_seconds=5)


@pytest.fixture()
def db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "school-match.sqlite3"
    monkeypatch.setenv("SCHOOL_MATCH_DB", str(path))
    return path


def _run(model_server: str, model_state: ModelState, db: Path) -> dict:
    model_state.payload = valid_output(build_facts(sample_case()))
    return run_plan(
        sample_case(),
        transport=HttpTransport(_config(model_server)),
        store=Store(db),
    )


def test_run_plan_passes_and_persists(model_server: str, model_state: ModelState, db: Path) -> None:
    result = _run(model_server, model_state, db)
    assert result["status"] == "model_validated"
    assert result["gate"]["passed"] is True
    assert result["http_requests"] == 1
    assert result["digests"]["review_id"].startswith("SM-")
    assert "## 5. 梯度对照方案" in result["markdown"]
    stored = Store(db).get(result["digests"]["review_id"])
    assert stored is not None and stored["status"] == "model_validated"


def test_gate_failure_is_explicit(model_server: str, model_state: ModelState, db: Path) -> None:
    payload = valid_output(build_facts(sample_case()))
    payload["summary"] = "太短"
    model_state.payload = payload
    with pytest.raises(GateFailure) as excinfo:
        run_plan(sample_case(), transport=HttpTransport(_config(model_server)), store=Store(db))
    assert "G1-1" in excinfo.value.gate["failed"]
    stored = Store(db).get(excinfo.value.review_id)
    assert stored is not None and stored["status"] == "gate_failed"


def test_edits_create_new_version(model_server: str, model_state: ModelState, db: Path) -> None:
    result = _run(model_server, model_state, db)
    revised = apply_edits(
        result["digests"]["review_id"],
        {
            "summary": result["output"]["summary"].replace(
                "建议按冲稳保顺序填报", "建议按冲稳保梯度顺序填报"
            )
        },
        store=Store(db),
    )
    assert revised["version"] == 2
    assert revised["digests"]["review_id"] != result["digests"]["review_id"]
    assert revised["gate"]["passed"] is True
    assert revised["edits"]


def test_edits_reject_unknown_keys(model_server: str, model_state: ModelState, db: Path) -> None:
    result = _run(model_server, model_state, db)
    with pytest.raises(EditsRejected, match="unknown"):
        apply_edits(result["digests"]["review_id"], {"score": 700}, store=Store(db))


def test_edits_with_bad_numbers_fail_gate(
    model_server: str, model_state: ModelState, db: Path
) -> None:
    result = _run(model_server, model_state, db)
    with pytest.raises(GateFailure):
        apply_edits(
            result["digests"]["review_id"],
            {"summary": result["output"]["summary"].replace("可报 8 所", "可报 10 所")},
            store=Store(db),
        )


def test_confirm_then_edit_is_rejected(
    model_server: str, model_state: ModelState, db: Path
) -> None:
    result = _run(model_server, model_state, db)
    confirmed = confirm_plan(result["digests"]["review_id"], store=Store(db))
    assert confirmed["status"] == "confirmed"
    with pytest.raises(ConfirmedVersionError):
        apply_edits(
            confirmed["review_id"],
            {"summary": confirmed["payload"]["output"]["summary"]},
            store=Store(db),
        )


def test_confirm_is_idempotent(model_server: str, model_state: ModelState, db: Path) -> None:
    result = _run(model_server, model_state, db)
    first = confirm_plan(result["digests"]["review_id"], store=Store(db))
    second = confirm_plan(result["digests"]["review_id"], store=Store(db))
    assert first["status"] == second["status"] == "confirmed"
    assert first["updated_at"] == second["updated_at"]


def test_tampered_payload_is_detected(model_server: str, model_state: ModelState, db: Path) -> None:
    result = _run(model_server, model_state, db)
    review_id = result["digests"]["review_id"]
    conn = sqlite3.connect(db)
    row = conn.execute("SELECT payload FROM plans WHERE review_id = ?", (review_id,)).fetchone()
    payload = json.loads(row[0])
    payload["output"]["summary"] = payload["output"]["summary"] + "（被改）"
    conn.execute(
        "UPDATE plans SET payload = ? WHERE review_id = ?",
        (json.dumps(payload, ensure_ascii=False), review_id),
    )
    conn.commit()
    conn.close()
    with pytest.raises(TamperError):
        confirm_plan(review_id, store=Store(db))


def test_cli_intake_writes_draft(tmp_path: Path) -> None:
    out = tmp_path / "draft.json"
    result = runner.invoke(cli_app, ["intake", "-i", str(SAMPLE_PATH), "-o", str(out)])
    assert result.exit_code == 0, result.output
    draft = json.loads(out.read_text(encoding="utf-8"))
    assert draft["status"] == "model_pending"
    assert draft["hard_fact_summary"]["candidates"] == 8


def test_cli_run_requires_model_config(db: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    result = runner.invoke(cli_app, ["run", "-i", str(SAMPLE_PATH)])
    assert result.exit_code == 3
    assert "模型未配置" in result.output


def test_cli_run_with_synthetic_server(
    model_server: str, model_state: ModelState, db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model_state.payload = valid_output(build_facts(sample_case()))
    monkeypatch.setenv("LLM_BASE_URL", model_server)
    monkeypatch.setenv("LLM_MODEL", "synthetic")
    monkeypatch.setenv("LLM_API_KEY", "test")
    result = runner.invoke(cli_app, ["run", "-i", str(SAMPLE_PATH)])
    assert result.exit_code == 0, result.output
    assert "门禁 21 项全部通过" in result.output


def test_web_intake_rejects_empty_sources() -> None:
    case = sample_case()
    case["sources"] = []
    response = client.post("/intake", json=case)
    assert response.status_code == 422
    assert "sources" in response.json()["detail"]


def test_web_workbench_shows_kpis(db: Path) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "21 项门禁" in response.text
    assert "21" in response.text


def test_web_create_and_read_plan(
    model_server: str, model_state: ModelState, db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model_state.payload = valid_output(build_facts(sample_case()))
    monkeypatch.setenv("LLM_BASE_URL", model_server)
    monkeypatch.setenv("LLM_MODEL", "synthetic")
    monkeypatch.setenv("LLM_API_KEY", "test")
    created = client.post("/plans", json=sample_case())
    assert created.status_code == 200, created.text
    review_id = created.json()["review_id"]
    card = client.get(f"/plans/{review_id}/card")
    assert card.status_code == 200 and "方案详情" in card.text
    sheet = client.get(f"/plans/{review_id}/sheet")
    assert sheet.status_code == 200 and "冲稳保分档与推荐顺序" in sheet.text
    listing = client.get("/plans")
    assert listing.status_code == 200 and listing.json()["plans"]
    confirmed = client.post(f"/plans/{review_id}/confirm")
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "confirmed"
    blocked = client.post(f"/plans/{review_id}/edits", json={"summary": "x"})
    assert blocked.status_code == 409


def test_web_create_without_model_config(db: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    response = client.post("/plans", json=sample_case())
    assert response.status_code == 503


def test_synthetic_http_evidence(
    model_server: str, model_state: ModelState, db: Path, tmp_path: Path
) -> None:
    facts = build_facts(sample_case())
    model_state.payload = valid_output(facts)
    result = run_plan(
        sample_case(), transport=HttpTransport(_config(model_server)), store=Store(db)
    )
    evidence = {
        "synthetic": True,
        "model_run_status": result["status"],
        "http_requests": result["http_requests"],
        "gate_passed": result["gate"]["passed"],
        "gate_checks": result["gate"]["checks_count"],
        "counts": facts["counts"],
        "schools": [
            {
                "school_id": row["school_id"],
                "tier": row["tier"],
                "delta": row["delta"],
                "eligible": row["eligible"],
                "soft_flags": row["soft_flags"],
            }
            for row in facts["schools"]
        ],
        "problems": [
            {"code": problem["code"], "severity": problem["severity"]}
            for problem in facts["problems"]
        ],
        "combination": result["output"]["combination"],
        "tiers": len(result["output"]["tiers"]),
        "output": result["output"],
        "gate": result["gate"],
        "markdown": result["markdown"],
        "model_meta": result["record"]["payload"].get("model_meta", {}),
        "original_output": result["record"]["payload"].get("original_output"),
        "review_id": result["digests"]["review_id"],
        "input_sha256": result["digests"]["input_sha256"],
        "facts_sha256": result["digests"]["facts_sha256"],
        "final_sha256": result["digests"]["final_sha256"],
        "sheet_bytes": len(result["markdown"].encode("utf-8")),
    }
    target = os.environ.get("SCHOOL_MATCH_SYNTHETIC_EVIDENCE")
    path = Path(target) if target else tmp_path / "synthetic-http-evidence.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    assert evidence["gate_checks"] == 21
    assert evidence["counts"]["schools"] == 12
    assert evidence["sheet_bytes"] > 3000
