"""FastAPI entry point for school_match."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from school_match import __version__
from school_match.domain.ai_settings import (
    clear_key,
    probe_saved,
    save_settings,
    settings_view,
)
from school_match.domain.engine import (
    CaseValidationError,
    ConfirmedVersionError,
    EditsRejected,
    GateFailure,
    ReviewNotFound,
    TamperError,
    apply_edits,
    build_draft,
    build_facts,
    confirm_plan,
    run_agent_plan,
    run_plan,
)
from school_match.domain.facts import FactsError
from school_match.domain.model import (
    ModelConfigError,
    ModelHTTPError,
    ModelOutputError,
    ModelTimeout,
)
from school_match.domain.plan import PlanError
from school_match.domain.spec import GATE_CHECKS
from school_match.domain.store import Store
from school_match.domain.tools import ToolRegistry

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[2]
app = FastAPI(title="择校匹配", version=__version__)
app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")
templates = Jinja2Templates(directory=str(ROOT / "templates"))


def _record_json(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "review_id": record["review_id"],
        "case_id": record["case_id"],
        "version": record["version"],
        "status": record["status"],
        "schools": record["schools"],
        "candidates": record["candidates"],
        "updated_at": record["updated_at"],
        "digests": record["payload"]["digests"],
        "output": record["payload"]["output"],
        "original_output": record["payload"].get("original_output"),
        "model_output": record["payload"].get("model_output"),
        "edited": record["payload"].get("edited", False),
        "edit_log": record["payload"].get("edit_log", []),
        "edits": record["edits"],
        "stage": record["payload"].get("stage", "base"),
        "model_meta": record["payload"].get("model_meta", {}),
        "gate": record["payload"]["gate"],
        "facts": record["payload"]["facts"],
        "markdown": record["markdown"],
    }


@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    store = Store()
    records = store.list_plans()
    summary = store.summary()
    return templates.TemplateResponse(
        request=request,
        name="landing.html",
        context={
            "title": "择校匹配",
            "version": __version__,
            "summary": summary,
            "records": records,
            "gate_checks": GATE_CHECKS,
        },
    )


@app.get("/workbench", response_class=HTMLResponse)
def workbench(request: Request) -> HTMLResponse:
    path = REPO_ROOT / "examples" / "school-match-case.json"
    sample = path.read_text(encoding="utf-8")
    return templates.TemplateResponse(
        request=request,
        name="workbench.html",
        context={
            "title": "工作台 · 择校匹配",
            "version": __version__,
            "sample": sample,
            "gate_checks": GATE_CHECKS,
        },
    )


@app.get("/method", response_class=HTMLResponse)
def method(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="method.html",
        context={"title": "方法 · 择校匹配", "version": __version__, "gate_checks": GATE_CHECKS},
    )


@app.get("/assistant", response_class=HTMLResponse)
def assistant(request: Request) -> HTMLResponse:
    case = json.loads(
        (REPO_ROOT / "examples" / "school-match-case.json").read_text(encoding="utf-8")
    )
    facts = build_facts(case)
    refs = [
        {"name": item["name"].strip(), "version": item["version"].strip()}
        for item in case["sources"]
    ]
    tools = ToolRegistry(facts, refs).describe()
    return templates.TemplateResponse(
        request=request,
        name="assistant.html",
        context={"title": "模型助手 · 择校匹配", "version": __version__, "tools": tools},
    )


@app.get("/about", response_class=HTMLResponse)
def about(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="about.html",
        context={"title": "可靠性 · 择校匹配", "version": __version__, "gate_checks": GATE_CHECKS},
    )


@app.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="settings.html",
        context={"title": "设置 · 择校匹配", "version": __version__},
    )


@app.get("/api/settings")
def get_settings() -> dict[str, Any]:
    return settings_view()


@app.post("/api/settings")
def post_settings(body: dict[str, Any]) -> dict[str, Any]:
    base_url = str(body.get("base_url", "")).strip()
    model = str(body.get("model", "")).strip()
    if not base_url or not model:
        raise HTTPException(status_code=422, detail="base_url and model are required")
    raw_key = body.get("api_key")
    key = str(raw_key).strip() if isinstance(raw_key, str) and raw_key.strip() else None
    return save_settings(base_url, model, key)


@app.delete("/api/settings")
def delete_settings() -> dict[str, Any]:
    return clear_key()


@app.post("/api/settings/probe")
def probe_settings() -> dict[str, Any]:
    try:
        return probe_saved()
    except ModelConfigError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (ModelTimeout, ModelHTTPError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ModelOutputError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/agent/plans")
def create_agent_plan(case: dict[str, Any]) -> dict[str, Any]:
    try:
        result = run_agent_plan(case, store=Store())
    except (CaseValidationError, FactsError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ModelConfigError as exc:
        raise HTTPException(status_code=503, detail=f"model not configured: {exc}") from exc
    except ModelOutputError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except (ModelTimeout, ModelHTTPError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except PlanError as exc:
        raise HTTPException(status_code=409, detail=f"plan error: {exc}") from exc
    except GateFailure as exc:
        raise HTTPException(
            status_code=409, detail={"message": "gate failed", "failed": exc.gate["failed"]}
        ) from exc
    plan = result["record"]["payload"].get("plan") or {}
    return {
        "review_id": result["digests"]["review_id"],
        "status": result["status"],
        "version": result["version"],
        "gate": result["gate"],
        "digests": result["digests"],
        "facts": {"counts": result["facts"]["counts"]},
        "agent_plan": {
            "step_count": plan.get("step_count"),
            "tool_calls": plan.get("tool_calls"),
            "tools": plan.get("tools", []),
        },
        "http_requests": result.get("http_requests"),
    }


@app.get("/reviews/{review_id}", response_class=HTMLResponse)
def review_detail(request: Request, review_id: str) -> HTMLResponse:
    record = Store().get(review_id)
    if record is None:
        raise HTTPException(status_code=404, detail="plan not found")
    payload = record["payload"]
    return templates.TemplateResponse(
        request=request,
        name="detail.html",
        context={
            "title": f"方案 {review_id}",
            "version": __version__,
            "record": record,
            "output": payload["output"],
            "facts": payload["facts"],
            "gate": payload["gate"],
            "plan": payload.get("plan") or {},
            "digests": payload["digests"],
            "original_output": payload.get("original_output"),
            "model_output": payload.get("model_output"),
            "edited": payload.get("edited", False),
            "edit_log": payload.get("edit_log", []),
            "stage": payload.get("stage", "base"),
        },
    )


@app.post("/reviews/{review_id}/confirm")
def review_confirm(review_id: str) -> RedirectResponse:
    try:
        confirm_plan(review_id, store=Store())
    except ReviewNotFound as exc:
        raise HTTPException(status_code=404, detail="plan not found") from exc
    except TamperError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return RedirectResponse(url=f"/reviews/{review_id}", status_code=303)


@app.post("/intake")
def intake(case: dict[str, Any]) -> dict[str, Any]:
    try:
        return build_draft(case)
    except CaseValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/plans")
def create_plan(case: dict[str, Any]) -> JSONResponse:
    try:
        result = run_plan(case, store=Store())
    except (CaseValidationError, FactsError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ModelConfigError as exc:
        raise HTTPException(status_code=503, detail=f"model not configured: {exc}") from exc
    except ModelOutputError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except (ModelTimeout, ModelHTTPError) as exc:
        raise HTTPException(status_code=502, detail=f"model call failed: {exc}") from exc
    except GateFailure as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "gate failed",
                "failed": exc.gate["failed"],
                "review_id": exc.review_id,
            },
        ) from exc
    return JSONResponse(
        {
            "review_id": result["digests"]["review_id"],
            "status": result["status"],
            "version": result["version"],
            "gate": result["gate"],
            "digests": result["digests"],
            "markdown": result["markdown"],
        }
    )


@app.get("/plans")
def list_plans() -> dict[str, Any]:
    store = Store()
    return {
        "plans": [_record_json(record) for record in store.list_plans()],
        "summary": store.summary(),
    }


@app.get("/plans/{review_id}")
def get_plan(review_id: str) -> dict[str, Any]:
    record = Store().get(review_id)
    if record is None:
        raise HTTPException(status_code=404, detail="plan not found")
    return _record_json(record)


@app.get("/plans/{review_id}/card", response_class=HTMLResponse)
def plan_card(request: Request, review_id: str) -> HTMLResponse:
    record = Store().get(review_id)
    if record is None:
        raise HTTPException(status_code=404, detail="plan not found")
    payload = record["payload"]
    return templates.TemplateResponse(
        request=request,
        name="card.html",
        context={
            "title": "方案详情",
            "record": record,
            "output": payload["output"],
            "facts": payload["facts"],
            "gate": payload["gate"],
            "digests": payload["digests"],
        },
    )


@app.get("/plans/{review_id}/sheet", response_class=PlainTextResponse)
def plan_sheet(review_id: str) -> PlainTextResponse:
    record = Store().get(review_id)
    if record is None:
        raise HTTPException(status_code=404, detail="plan not found")
    return PlainTextResponse(record["markdown"], media_type="text/markdown; charset=utf-8")


@app.post("/plans/{review_id}/edits")
def edit_plan(review_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    try:
        result = apply_edits(review_id, patch, store=Store())
    except ReviewNotFound as exc:
        raise HTTPException(status_code=404, detail="plan not found") from exc
    except ConfirmedVersionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except EditsRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except GateFailure as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "gate failed",
                "failed": exc.gate["failed"],
                "review_id": exc.review_id,
            },
        ) from exc
    return {
        "review_id": result["digests"]["review_id"],
        "version": result["version"],
        "status": result["status"],
        "gate": result["gate"],
        "edits": result["edits"],
    }


@app.post("/plans/{review_id}/confirm")
def confirm(review_id: str) -> dict[str, Any]:
    try:
        record = confirm_plan(review_id, store=Store())
    except ReviewNotFound as exc:
        raise HTTPException(status_code=404, detail="plan not found") from exc
    except TamperError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {
        "review_id": record["review_id"],
        "version": record["version"],
        "status": record["status"],
        "digests": record["payload"]["digests"],
    }


@app.get("/sample")
def sample() -> dict[str, Any]:
    path = REPO_ROOT / "examples" / "school-match-case.json"
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "version": __version__}
