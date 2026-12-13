# 信访分诊（petition-triage）

信访事项分诊：把一批信访诉求按事项语义与信访工作规则落到**承办单位、办理时限与材料缺口**，并产出可执行的答复要点。

本仓是 `next40-20261210` 批次第 38 个独立项目，不做通用聊天壳。

## 阶段

阶段 C：运行时模型真实参与核心任务，程序负责所有硬判定；Agent 先查只读工具，再交六字段终稿。当前版本 0.3.0（阶段 B 基线 0.2.0）。

- 程序算：受理结论（受理转办 / 不予受理 / 越级转送 / 重复访不再受理）、承办单位、依据条款、受理与办理时限、急件判定、材料缺口。
- Agent 取证：七个只读工具（`triage_overview`、`matter_detail`、`document_detail`、`deadline_detail`、`gap_detail`、`rule_detail`、`triage_candidates`），最多 5 步，final 前至少两个不同工具。
- 模型写：每个事项的分办理由、答复要点、风险预警与总摘要，必须回显程序判定，28 项门禁逐项校验。
- 确认重放：重新计算每个工具 observation 的 sha256、计划与终稿摘要；任一项不一致即拒绝。
- 无模型、超时、非法输出、门禁不过一律显式失败，不落库。

## 核心模型任务

> 结合事项语义选择分办去向并生成有依据答复要点

正式产物：分办建议与答复草稿（Markdown 报告 + 机器可读分诊包）。

## 快速开始

```bash
pip install -e ".[dev]"
export PETITION_TRIAGE_MODEL_BASE_URL=https://api.example.com/v1
export PETITION_TRIAGE_MODEL_API_KEY=...
export PETITION_TRIAGE_MODEL_NAME=...
python -m petition_triage intake examples/petition-triage-case.json --out build/draft.json
python -m petition_triage run examples/petition-triage-case.json
python -m petition_triage show PTR-XXXXXXXXXXXX
```

## 硬事实口径

| 判定 | 口径 | 依据 |
| --- | --- | --- |
| 涉法涉诉 | 事项类别为涉法涉诉或标记 `legal_dispute` → 不予受理，引导司法途径 | R-SCOPE-01 |
| 重复访 | 非首次且此前已书面答复 → 不再受理，告知复查复核 | R-DUP-01 |
| 越级访 | `escalated=true` → 转送市级对应部门，5 日内转送 | R-JUR-01 |
| 常规办理 | 县级受理，15 日内告知受理、60 日内办结 | R-TIME-01 |
| 急件 | `urgent_flag` 或该事项 `headcount ≥ 5` → 30 日内办结 | R-TIME-02 / R-URG-01 |
| 材料缺口 | 按类别核定必需材料，缺失记 `absent`，提供但有效期早于基准日记 `expired` | R-MAT-01 |

判定优先级：涉法涉诉 → 重复访 → 越级 → 常规受理，先命中先定态。

## CLI

| 命令 | 用途 |
| --- | --- |
| `intake` | 只做输入校验与程序预判，不调模型 |
| `run` | 调模型 + 跑 28 门禁 + 落库（可 `--out` 导出记录） |
| `show` / `export` | 打印报告；`--format md\|txt\|json` |
| `revise` | 只允许改 `reasons`（按事项）与 `summary`，改后重跑门禁 |
| `confirm` | 校验证明哈希后锁定 |
| `history` / `doctor` | 审计轨迹；版本、库、样例、模型配置检查 |

退出码：`2` 输入 / `3` 模型未配置 / `4` 超时 / `5` 输出不合规 / `6` 编辑被拒 / `7` 报告不存在 / `8` 已确认 / `9` 门禁未过 / `10` HTTP 失败。

## Web

八个页面：`/`、`/workbench`、`/reports/page`、`/intake/page`、`/agent/page`、`/page?report_id=`、`/settings/page`、`/about`。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/` | 首页：报告数、已确认数、累计门禁、最近清单 |
| POST | `/intake` | 程序预判草稿 |
| GET/POST | `/reports` | 最近记录 / 生成报告 |
| GET | `/reports/page` | 报告台账页 |
| GET | `/reports/{id}` | 记录 JSON（payload + 门禁 + Agent 计划） |
| GET | `/page?report_id=` | 报告页 |
| GET | `/package/{id}` | 分诊包纯文本 |
| GET | `/matters/{id}` | 事项判定明细 |
| POST | `/edits` | 改理由或摘要 |
| POST | `/confirm` | 确认锁定（阶段 B 路径） |
| POST | `/agent/run` | 运行 Agent，落 Agent 记录 |
| GET | `/api/agent` | Agent 状态、工具数、最近记录 |
| POST | `/agent/confirm` | 重放工具与摘要后确认 |
| GET | `/runs` | 运行统计与最近记录 |
| GET/POST/DELETE | `/settings` | BYOK 读取 / 保存 / 清空 |
| POST | `/settings/probe` | 测试连通，一条最小请求 |
| GET | `/sample` | 样例案件 |
| GET | `/healthz` | 健康检查 |

## 配置

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| `PETITION_TRIAGE_MODEL_BASE_URL` | 是 | OpenAI 兼容基址，不含 `/chat/completions` |
| `PETITION_TRIAGE_MODEL_API_KEY` | 是 | 运行时密钥，禁止入库入仓 |
| `PETITION_TRIAGE_MODEL_NAME` | 是 | 模型名 |
| `PETITION_TRIAGE_MODEL_TIMEOUT` | 否 | 秒，默认 45 |
| `PETITION_TRIAGE_DB` | 否 | SQLite 路径，默认 `build/petition-triage.sqlite3` |
| `PETITION_TRIAGE_SYNTHETIC_EVIDENCE` | 否 | 设置后把报告、分诊包、摘要写到该目录 |

## 门禁（28 项）

- G1 事实回显（5）：计数六项、结论文数、受理/不予受理、缺口、转送与不再受理。
- G2 分办结论（5）：覆盖与去重、顺序、取值合法、承办单位一致、依据条款一致。
- G3 理由（4）：长度 30–140、点明单位或依据、无承诺性用语、数字在白名单内。
- G4 答复要点（5）：3–6 条、每个受理事项至少一条、编号连续、含动作词且引用条款、长度 20–120。
- G5 风险（4）：2–4 条、等级合法、长度 12–90、急件必须提示时限压缩。
- G6 摘要（3）：长度 120–400、含五项锚点、无禁用词且数字在白名单内。
- G7 结构（2）：八节齐全有序、分办表与缺口表行数匹配。

## 样例实算

`examples/petition-triage-case.json`：4 个事项 → 受理 2（物业急件、欠薪）、不予受理 1（涉法涉诉）、越级转送 1（教育）。

- 事项 4 项、受理 2 项、急件 1 项、材料缺口 2 份、最近截止 2026-12-13
- 缺口：`劳动合同或工资凭证` 未提供；`学籍或就读证明` 已过期（2026-09-30）
- 办理截止：急件 2027-01-04、常规 2027-01-30、转送 2026-12-13
- 28/28 门禁通过，报告 8149 字节，分诊包 2788 字节

## 目录

```
petition_triage/domain/   spec / facts / model / gate / render / store / engine
                        tools / plan / agent / ai_settings
petition_triage/iface/    cli.py web.py
petition_triage/templates base + 8 页
tests/                    contract / facts / model / gate / flows / agent_stagec + 合成模型桩
scripts/ci_evidence.py    确定性、门禁失败、未配置三类证据
scripts/agent_evidence.py Agent 4 步 3 工具、确认 v2、篡改链路共 8 次 HTTP
scripts/seed_ui.py        截图用本地库（一条 confirmed v2 Agent 记录 + demo BYOK）
```

作者：Anastasia Wells · GitHub @wushiyi105-jpg · VictoriaParrett@outlook.com
