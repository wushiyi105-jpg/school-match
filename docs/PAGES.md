# 页面清单

| # | 路径 | 页面 | 内容 | 截图 |
| --- | --- | --- | --- | --- |
| 1 | `/` | 落地 | 定位、21 项门禁说明、已生成方案列表 | `01-landing.png` |
| 2 | `/workbench` | 工作台 | 案例 JSON、载入样例、运行模型、计数与阻断结果 | `02-workbench.png` |
| 3 | `/reviews/{id}` | 方案详情 | 摘要、梯度、志愿顺序、偏好、风险、核对点、四层摘要、确认 | `03-detail.png` |
| 4 | `/method` | 方法 | 硬条件、分档阈值、软偏好、阻断/提醒 | `04-method.png` |
| 5 | `/assistant` | 模型助手 | 7 个工具说明与 tool-or-final 协议 | `05-assistant.png` |
| 6 | `/settings` | 设置 | BYOK 地址/模型/Key、掩码状态、试连通、清除 | `06-settings.png` |
| 7 | `/about` | 可靠性 | 门禁、摘要、确认重放与边界 | `07-about.png` |

响应式：`08-landing-390.png`、`09-method-390.png` 为 390 宽移动视口，无横向滚动。

截图来源：`.tmp/sm_seed.py` 用合成 HTTP 生成 `SM-1659A733FBF0` 写入 `.tmp/sm-shot.sqlite3`，
uvicorn 35747 + Edge CDP 9342 抓取。所有院校与分数均为合成占位，不含真实数据。
