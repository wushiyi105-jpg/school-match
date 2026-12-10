"""FastAPI entry point for school_match."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.templating import Jinja2Templates

from school_match import __version__
from school_match.domain.engine import (
    CaseValidationError,
    ConfirmedVersionError,
    EditsRejected,
    GateFailure,
    ReviewNotFound,
    TamperError,
    apply_edits,
    build_draft,
    confirm_plan,
    run_plan,
)
from school_match.domain.facts import FactsError
from school_match.domain.model import (
    ModelConfigError,
    ModelHTTPError,
    ModelOutputError,
    ModelTimeout,
)
from school_match.domain.spec import GATE_CHECKS
from school_match.domain.store import Store

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[2]
app = FastAPI(title="择校匹配", version=__version__)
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
        name="index.html",
        context={
            "title": "择校匹配",
            "difference": "志愿填报决策支持",
            "model_task": "在硬条件匹配候选中按用户偏好组织冲稳保待确认组合",
            "artifact": "院校梯度对照方案",
            "summary": summary,
            "records": records,
            "gate_checks": GATE_CHECKS,
        },
    )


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
