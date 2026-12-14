# Changelog

## 0.4.1 - 2026-12-15

- SM-R1：确认时从原始 case 重建 draft/facts，比较完整 facts 正文、来源、标识与版本；
  `base`/`agent` 阶段严格区分，Agent 计划按连续步号、成功/失败工具正文与摘要、唯一末步、
  `final.output` 原模型稿绑定和派生摘要/解释完整重放；从可信对象重渲染 Markdown 并核对字节 SHA。
- SM-R1：合法 `OUTPUT_KEYS` 编辑保留原 Agent 计划与原模型稿，记录 `before`/`after` 字段值、
  版本、前后 SHA；确认先核原稿/计划，再逐字段重放编辑日志并过 21 项门禁。
- SM-R2：暴露逐字段 `resolved()` / `view()` 和实时 `effective_config()`；非空 `LLM_*`
  外部值按字段优先，空字段回退 SQLite；Web/CLI 不再调用 `apply_env()`，clear 只清保存值，
  不删除显式外部 Key；无 Key 端点不发送旧 Bearer。
- SM-R3：新增 `tests/test_evidence.py` 与 `tests/test_hardening.py`，CI 归档完整输入、逐轮
  HTTP exchange、工具失败恢复、Agent 计划、双合法模型稿、合法编辑前后稿/日志、确认 JSON/Markdown、
  live BYOK 和 15 文件原始字节 manifest；单字节篡改由 manifest 检出。

## 0.4.0 - 2026-12-12

- 阶段 C：新增 `domain/tools.py` 七个只读证据工具（总览/单校/档位/问题码/顺序/偏好/来源），
  每次观察带 SHA256；`TOOL_STEP_LIMIT=5`。
- 新增 `domain/plan.py` 的 tool-or-final 协议：键集精确校验、未知工具立即失败、终稿前至少两个不同工具。
- 新增 `domain/ai_settings.py` BYOK：本机 SQLite 单行、nonce 封印、末四位掩码，Web/CLI 共用。
- 计划摘要写入终稿，`assemble` 增加 `plan_sha256`；确认时重算事实、重放工具、重跑 21 项门禁。
- 七页 UI（落地/工作台/详情/方法/助手/设置/可靠性）与 9 张截图；CLI 增加 `agent` 与 4 个 settings 命令。
- 测试新增 9 例（总 102 例），覆盖工具边界、tool-or-final、重放防篡改、BYOK 与七页路由。

## 0.2.0 - 2026-12-11

- 阶段 B：领域层拆分为 spec / facts / model / gate / render / store / engine。
- 程序确定性计算批次、选科、区域与分差硬条件，输出冲稳保分档、软偏好冲突与问题清单。
- 运行时模型在可报候选内组织冲稳保组合与志愿顺序，经 21 项门禁校验后落库。
- CLI 8 命令、Web 11 端点、工作台与方案详情页；SQLite 多版本、修订重跑门禁、确认前摘要复核。
- 样例更新为 12 所虚构院校（可报 8、冲 2 / 稳 3 / 保 3），64 例左右测试与双版本 CI 合成证据。

## 0.1.0 - 2026-12-10

- 阶段 A 原创骨架、输入样例、契约测试与基础 CI。

