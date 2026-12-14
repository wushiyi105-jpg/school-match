"""Generate agent evidence over synthetic HTTP (CI only; no real key)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from school_match.domain.engine import run_agent_plan  # noqa: E402
from school_match.domain.facts import build_facts  # noqa: E402
from school_match.domain.model import HttpTransport, ModelConfig  # noqa: E402
from school_match.domain.store import Store  # noqa: E402
from tests.fixture_model import valid_output  # noqa: E402

CASE = json.loads((ROOT / "examples" / "school-match-case.json").read_text(encoding="utf-8"))
OUTPUT = valid_output(build_facts(CASE))
STEPS = [
    {"action": "tool", "tool": "school_overview", "args": {}, "reason": "先看总览"},
    {"action": "tool", "tool": "tier_detail", "args": {"tier": "稳"}, "reason": "看稳档候选"},
    {
        "action": "tool",
        "tool": "problem_detail",
        "args": {"code": "B-TARGET-FAR"},
        "reason": "读取阻断",
    },
    {"action": "final", "output": OUTPUT, "reason": "组织冲稳保组合"},
]
COUNT = {"n": 0}
EXCHANGES: list[dict[str, object]] = []


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        step = STEPS[min(COUNT["n"], len(STEPS) - 1)]
        COUNT["n"] += 1
        body = json.dumps(
            {"choices": [{"message": {"content": json.dumps(step, ensure_ascii=False)}}]},
            ensure_ascii=False,
        ).encode()
        EXCHANGES.append(
            {
                "request": json.loads(raw.decode("utf-8")),
                "response": json.loads(body.decode("utf-8")),
            }
        )
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args: object) -> None:
        return


server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
try:
    target = Path(
        os.environ.get("SCHOOL_MATCH_AGENT_EVIDENCE", "evidence/agent-http-evidence.json")
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        result = run_agent_plan(
            CASE,
            transport=HttpTransport(
                ModelConfig(
                    base_url=f"http://127.0.0.1:{server.server_address[1]}",
                    model="synthetic",
                    api_key="synthetic-only",
                )
            ),
            store=Store(Path(tmp) / "agent.sqlite3"),
        )
    plan = result["record"]["payload"]["plan"]
    evidence = {
        "synthetic": True,
        "review_id": result["digests"]["review_id"],
        "model_run_status": result["status"],
        "http_requests": len(STEPS),
        "http_exchanges": EXCHANGES,
        "tool_calls": plan["tool_calls"],
        "step_count": plan["step_count"],
        "tools": plan["tools"],
        "plan": plan,
        "output": result["output"],
        "model_meta": result["record"]["payload"].get("model_meta", {}),
        "plan_sha256": result["digests"]["plan_sha256"],
        "final_sha256": result["digests"]["final_sha256"],
        "gate_passed": result["gate"]["passed"],
        "gate_checks": result["gate"]["checks_count"],
        "gate": result["gate"],
        "counts": result["facts"]["counts"],
        "markdown": result["markdown"],
        "sheet_bytes": len(result["markdown"].encode("utf-8")),
    }
    target.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"review_id": evidence["review_id"], "plan_sha256": evidence["plan_sha256"]}))
finally:
    server.shutdown()
    server.server_close()
