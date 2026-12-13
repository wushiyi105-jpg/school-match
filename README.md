# 择校匹配

志愿填报决策支持。本仓从「教育/培训」场景的独立任务出发，不做通用聊天壳。

分数线、批次、选科、区域与分差由程序确定性计算；运行时模型只在**可报候选**内按用户偏好
组织冲稳保待确认组合，并给出理由、风险与待确认清单。模型不能改写分数、分差、分档，
也不能把不匹配院校塞进方案。

## 核心模型任务

> 在硬条件匹配候选中按用户偏好组织冲稳保待确认组合

正式产物：院校梯度对照方案（8 节 markdown + Web 方案详情页）。

## 硬事实与分档

| 项目 | 规则 |
| --- | --- |
| 硬条件 | 批次一致、选科覆盖、招生区域含考生省份 |
| 冲 | 分差 -12 ~ -1 分 |
| 稳 | 分差 0 ~ +14 分 |
| 保 | 分差 ≥ +15 分 |
| 不匹配 | 硬条件不满足，或分差 < -12 分 |
| 软偏好 | 城市、办学性质、寄宿、学费预算，只提示不剔除 |

问题码：`B-NO-SAFE`（无保档）、`B-NO-CANDIDATE`（无可报）、`B-SOFT-ONLY`（全部软冲突）、
`B-TARGET-FAR`（目标校分差不足）、`B-BATCH-MISS`（批次剔除）、`R-SMALL-POOL`、
`R-TUITION`、`R-STALE`。阻断问题必须被方案逐条回应，否则门禁不通过。

## 21 项门禁

| 族 | 项数 | 内容 |
| --- | --- | --- |
| G1 结构 | 6 | summary 长度、tiers/combination/preferences/risks/checkpoints 结构 |
| G2 覆盖 | 4 | 阻断问题全覆盖、不得含不匹配院校、可报候选全覆盖、提醒须说明 |
| G3 数字 | 3 | 院校与可报计数、冲稳保计数、逐校分差 |
| G4 证据 | 3 | 院校编号真实、分档与程序一致、理由引用城市或标签 |
| G5 可执行 | 1 | 待确认事项含确认动作 |
| G6 偏好与顺序 | 3 | 偏好维度全覆盖、无自造维度、志愿顺序等于推荐顺序 |
| G7 话术 | 1 | 禁用「保证录取」「包过」等承诺 |

## 快速开始

```bash
python -m venv .venv
. .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

python -m school_match intake --input examples/school-match-case.json --out draft.json
python -m school_match settings-set --base-url https://api.example.com/v1 --model glm-4.6 --api-key sk-...
python -m school_match agent -i examples/school-match-case.json -s plan.md
python -m school_match settings-probe
uvicorn school_match.iface.web:app --reload
```

CLI 13 命令：`intake / run / agent / show / export / revise / confirm / history / doctor /
settings-show / settings-set / settings-clear / settings-probe`，
退出码 2 输入、3 模型未配置、4 模型输出不合法、5 门禁未通过。

七页 UI：`/` 落地、`/workbench` 工作台、`/reviews/{id}` 方案详情、`/method` 方法、
`/assistant` 模型助手、`/settings` BYOK、`/about` 可靠性。API 保留 `/intake`、`/plans`、
`/plans/{id}`、`/plans/{id}/card`、`/plans/{id}/sheet`、`/plans/{id}/edits`、
`/plans/{id}/confirm`、`/agent/plans`、`/api/settings`（GET/POST/DELETE）、
`/api/settings/probe`、`/sample`、`/healthz`。

## 四能力

- **接任务**：`POST /intake` 或 `school_match intake` 校验并返回 `model_pending` 草稿。
- **执行**：`POST /plans` 或 `school_match run` 真实调用运行时模型，程序事实随提示词下发。
- **返回结果**：方案编号 `SM-` + 结论摘要，8 节 markdown，可导出。
- **修订与确认**：`edits` 生成新版本并重跑门禁，`confirm` 前重算摘要，篡改会被拦截。

## 输入样例

`examples/school-match-case.json` 为合成样例：12 所虚构院校、四川 612 分考生、
冲 2 / 稳 3 / 保 3、4 所不匹配、2 条阻断问题。请勿当作真实招生数据。

## 目录

```text
school_match/
  domain/       spec / facts / model / gate / render / store / engine
  iface/        Typer CLI / FastAPI Web
  templates/    工作台与方案详情
examples/       合成输入
docs/           商用标准、AI 能力边界、构建状态
tests/          契约、事实、模型、门禁与端到端测试
```

## 开发边界

- Python 3.10+；依赖用途见 `pyproject.toml`。
- 不在仓库内提交真实 Key；`.env.example` 仅列变量名。
- CI 用合成 OpenAI 兼容 HTTP 端点跑通真实模型路径，真实模型效果另行记录。
- 商用标准全文见 `docs/PRODUCT_STANDARD.md`，能力边界见 `docs/AI_CAPABILITIES.md`。

## 作者

Genevieve Archer · GitHub @wushiyi105-jpg · JohnAbuhl@outlook.com
