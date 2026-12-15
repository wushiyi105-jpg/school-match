"""Typer command line for school_match."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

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
    apply_edits,
    build_draft,
    confirm_plan,
    load_case,
    run_agent_plan,
    run_plan,
)
from school_match.domain.facts import FactsError
from school_match.domain.model import ModelConfigError, ModelOutputError
from school_match.domain.plan import PlanError
from school_match.domain.store import Store

app = typer.Typer(help="择校匹配：在硬条件候选中组织冲稳保组合")
console = Console()


def _write_lf(path: Path, text: str) -> None:
    """Write text with LF endings on every platform so byte digests stay stable."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


@app.command()
def intake(
    input_path: Annotated[Path, typer.Option("--input", "-i", exists=True, dir_okay=False)],
    out: Annotated[Path, typer.Option("--out", "-o", dir_okay=False)],
) -> None:
    """Validate a case and write a model-pending draft."""
    try:
        case = load_case(input_path)
        draft = build_draft(case)
    except (CaseValidationError, json.JSONDecodeError, OSError) as exc:
        console.print(f"[red]输入无效：{exc}[/red]")
        raise typer.Exit(2) from exc
    out.parent.mkdir(parents=True, exist_ok=True)
    _write_lf(out, json.dumps(draft, ensure_ascii=False, indent=2) + "\n")
    console.print(f"[green]已写出草稿：{out}[/green]")
    console.print("状态：model_pending（阶段 A 草稿壳，尚未调用模型）")


@app.command()
def run(
    input_path: Annotated[Path, typer.Option("--input", "-i", exists=True, dir_okay=False)],
    sheet: Annotated[Path | None, typer.Option("--sheet", "-s", dir_okay=False)] = None,
) -> None:
    """Call the runtime model, gate the output and persist the plan."""
    try:
        case = load_case(input_path)
        result = run_plan(case)
    except (CaseValidationError, FactsError, json.JSONDecodeError, OSError) as exc:
        console.print(f"[red]输入无效：{exc}[/red]")
        raise typer.Exit(2) from exc
    except ModelConfigError as exc:
        console.print(f"[red]模型未配置：{exc}[/red]")
        raise typer.Exit(3) from exc
    except ModelOutputError as exc:
        console.print(f"[red]模型输出不合法：{exc}[/red]")
        raise typer.Exit(4) from exc
    except GateFailure as exc:
        console.print(f"[red]门禁未通过：{', '.join(exc.gate['failed'])}[/red]")
        raise typer.Exit(5) from exc
    if sheet is not None:
        _write_lf(sheet, result["markdown"])
    counts = result["facts"]["counts"]
    console.print(f"[green]方案完成：{result['digests']['review_id']}[/green]")
    console.print(
        f"院校 {counts['schools']} 所，可报 {counts['candidates']} 所，"
        f"冲 {counts['rush']} / 稳 {counts['stable']} / 保 {counts['safe']}"
    )
    console.print(f"门禁 {result['gate']['checks_count']} 项全部通过")


@app.command()
def agent(
    input_path: Annotated[Path, typer.Option("--input", "-i", exists=True, dir_okay=False)],
    sheet: Annotated[Path | None, typer.Option("--sheet", "-s", dir_okay=False)] = None,
) -> None:
    """Let the runtime model read evidence through tools, then submit the plan."""
    try:
        case = load_case(input_path)
        result = run_agent_plan(case)
    except (CaseValidationError, FactsError, json.JSONDecodeError, OSError) as exc:
        console.print(f"[red]输入无效：{exc}[/red]")
        raise typer.Exit(2) from exc
    except ModelConfigError as exc:
        console.print(f"[red]模型未配置：{exc}[/red]")
        raise typer.Exit(3) from exc
    except ModelOutputError as exc:
        console.print(f"[red]模型输出不合法：{exc}[/red]")
        raise typer.Exit(4) from exc
    except PlanError as exc:
        console.print(f"[red]计划不合规：{exc}[/red]")
        raise typer.Exit(4) from exc
    except GateFailure as exc:
        console.print(f"[red]门禁未通过：{', '.join(exc.gate['failed'])}[/red]")
        raise typer.Exit(5) from exc
    if sheet is not None:
        _write_lf(sheet, result["markdown"])
    plan = result["record"]["payload"]["plan"]
    console.print(f"[green]方案完成：{result['digests']['review_id']}[/green]")
    console.print(
        f"证据 {plan['step_count']} 步 / 工具 {plan['tool_calls']} 次：{', '.join(plan['tools'])}"
    )
    console.print(plan["explanation"])


@app.command("settings-show")
def settings_show() -> None:
    """Show the saved BYOK configuration (key masked)."""
    view = settings_view()
    console.print(json.dumps(view, ensure_ascii=False, indent=2))


@app.command("settings-set")
def settings_set(
    base_url: Annotated[str, typer.Option("--base-url")],
    model: Annotated[str, typer.Option("--model")],
    api_key: Annotated[str | None, typer.Option("--api-key")] = None,
) -> None:
    """Save endpoint, model and optional key to the local database."""
    view = save_settings(base_url, model, api_key)
    console.print(f"[green]已保存：{view['base_url']} / {view['model']}[/green]")


@app.command("settings-clear")
def settings_clear() -> None:
    """Remove the saved API key."""
    clear_key()
    console.print("[green]Key 已清除[/green]")


@app.command("settings-probe")
def settings_probe() -> None:
    """Send one minimal request to prove the saved key works."""
    try:
        result = probe_saved()
    except ModelConfigError as exc:
        console.print(f"[red]模型未配置：{exc}[/red]")
        raise typer.Exit(3) from exc
    console.print(f"[green]连通成功：{result}[/green]")


@app.command()
def show(review_id: Annotated[str, typer.Argument()]) -> None:
    """Print the stored markdown plan."""
    stored = Store().get(review_id)
    if stored is None:
        console.print(f"[red]未找到方案：{review_id}[/red]")
        raise typer.Exit(1)
    console.print(stored["markdown"])


@app.command()
def export(
    review_id: Annotated[str, typer.Argument()],
    out: Annotated[Path, typer.Option("--out", "-o", dir_okay=False)],
) -> None:
    """Export the stored markdown plan to a file."""
    stored = Store().get(review_id)
    if stored is None:
        console.print(f"[red]未找到方案：{review_id}[/red]")
        raise typer.Exit(1)
    out.parent.mkdir(parents=True, exist_ok=True)
    _write_lf(out, stored["markdown"])
    console.print(f"[green]已导出：{out}[/green]")


@app.command()
def revise(
    review_id: Annotated[str, typer.Argument()],
    patch: Annotated[Path, typer.Option("--patch", "-p", exists=True, dir_okay=False)],
) -> None:
    """Apply a JSON patch to an unconfirmed plan and re-run the gates."""
    try:
        payload = json.loads(patch.read_text(encoding="utf-8"))
        result = apply_edits(review_id, payload, store=Store())
    except (ReviewNotFound, ConfirmedVersionError, EditsRejected) as exc:
        console.print(f"[red]无法修订：{exc}[/red]")
        raise typer.Exit(1) from exc
    except GateFailure as exc:
        console.print(f"[red]修订后门禁未通过：{', '.join(exc.gate['failed'])}[/red]")
        raise typer.Exit(5) from exc
    console.print(
        f"[green]新版本：{result['digests']['review_id']}（v{result['version']}）[/green]"
    )


@app.command()
def confirm(review_id: Annotated[str, typer.Argument()]) -> None:
    """Confirm a plan after verifying its digest."""
    try:
        stored = confirm_plan(review_id, store=Store())
    except ReviewNotFound as exc:
        console.print(f"[red]未找到方案：{review_id}[/red]")
        raise typer.Exit(1) from exc
    console.print(f"[green]已确认：{stored['review_id']}（v{stored['version']}）[/green]")


@app.command()
def history() -> None:
    """List stored plans with status and version."""
    store = Store()
    records = store.list_plans()
    if not records:
        console.print("暂无记录")
        return
    for record in records:
        console.print(
            f"{record['review_id']} v{record['version']} {record['status']} "
            f"院校{record['schools']} 可报{record['candidates']} {record['updated_at']}"
        )
    summary = store.summary()
    console.print(f"合计 {summary['plans']} 条，已确认 {summary['confirmed']} 条")


@app.command()
def doctor() -> None:
    """Report package, sample and database availability."""
    sample = Path(__file__).resolve().parents[2] / "examples" / "school-match-case.json"
    console.print(f"package=school_match version={__version__}")
    console.print(f"sample={'ok' if sample.exists() else 'missing'} path={sample}")
    console.print(f"db={Store().path}")
    if not sample.exists():
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
