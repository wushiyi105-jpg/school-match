# Changelog

## 0.4.3 - 2026-12-15

- 真实模型 T1 复跑在第三步终稿生成时长时间无响应：本地代理记录到上游连接在 1654.94 秒后被中止，
  产品侧最终报 `model call timed out`。为模型请求增加 `max_tokens=8192` 上限，避免单次补全
  无界生成；提示词、工具协议、21 项门禁和数据结构不变。
- 真实模型 T1 另一次首轮回复把多个工具调用和终稿拼成一份带 `user`/`assistant` 前缀的对话记录。
  在每步指令中明确：只输出当前这一步的一个 JSON，不模拟后续轮次、不写角色前缀、不返回多个 JSON。
  提示词、工具协议、21 项门禁和数据结构不变。
- 对 Agent 决策启用兼容解析：若模型仍返回多步记录，只取首个 JSON 对象作为当前步决策，后续
  推测步骤不执行；实际工具观察仍由正式工具逐次产生并写入计划轨迹。工具不足两个时指令禁止 final。
- 修复 Windows 下 `intake` / `run` / `agent` / `export` 写文件时文本模式把 LF 转成 CRLF，
  导致实际产物 SHA256 与 `digests.markdown_sha256` 不一致；统一以 `newline="\n"` 写字节。
- 明确 `risks` 与 `checkpoints` 的每个元素必须是字符串，避免模型输出 `{"text": ...}` 对象
  导致形状检查（G1-5/G1-6）与问题 token 覆盖（G2-1/G2-4）失败；门禁本身不变。
- 明确 `combination` 必须是 `school_id` 字符串数组，避免模型输出带 `order`/`tier` 的对象
  导致顺序与覆盖检查（G1-3/G6-1/G6-2/G6-3）失败；门禁本身不变。
- 明确 `preferences[].pref` 必须逐字使用 `cities` / `school_type` / `boarding` / `tuition_max`，
  中文说明只能放 `note`，避免偏好维度检查（G6-1/G6-2）把标签当成未知键；门禁本身不变。
- `run` / `agent` 不再在输入校验前构造 `Store`，缺参输入安全退出时不会留下空 SQLite 文件。

## 0.4.2 - 2026-12-15

- 真实模型 T1 首跑暴露 `G2-1` / `G2-4` / `G6-3`：模型把问题 token 改写成近义词，并从
  `combination` 删除了两所可报候选。提示词明确要求：`combination` 覆盖全部可报候选并按
  `facts.ranking` 原顺序排列；每条风险逐字包含对应问题 token，问题超过 4 条时把剩余 token
  放入 summary。产品入口、门禁和数据结构不变。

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

