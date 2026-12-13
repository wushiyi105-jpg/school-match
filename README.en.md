# 择校匹配

志愿填报决策支持. This repository is an independent task tool for the "教育/培训" domain, not a generic chat wrapper.

## Stage

Stage B: the runtime model participates in the core task. Code deterministically computes eligibility
(batch, subjects, enrolment region) and tiers (冲 -12~-1, 稳 0~+14, 保 ≥+15); the model only organises
the 冲/稳/保 combination inside eligible candidates, explains each tier, and lists risks and checkpoints.
Model output must pass 21 deterministic gates before persistence; missing configuration, timeouts,
invalid output, or gate failures keep an explicit failure state and never fabricate success.

## Core model task

> 在硬条件匹配候选中按用户偏好组织冲稳保待确认组合

Formal artifact: 院校梯度对照方案 (8-section markdown plus a web detail page).

## Quick start

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
python -m school_match intake --input examples/school-match-case.json --out draft.json
LLM_BASE_URL=... LLM_MODEL=... python -m school_match run -i examples/school-match-case.json -s plan.md
uvicorn school_match.iface.web:app --reload
```

CLI: `intake / run / show / export / revise / confirm / history / doctor`.
Web: `/`, `/intake`, `/plans`, `/plans/{id}/card`, `/plans/{id}/sheet`, `/plans/{id}/edits`,
`/plans/{id}/confirm`, `/sample`, `/healthz`.

## Author

Genevieve Archer · GitHub @wushiyi105-jpg · JohnAbuhl@outlook.com
