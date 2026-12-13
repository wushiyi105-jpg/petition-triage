# AI 能力边界

- 批次：`next40-20261210`
- 任务 ID：`next40-38-petition-triage-20261210`
- 当前阶段：C（Agent 工具链与 BYOK），版本 0.3.0
- 核心模型任务：结合事项语义选择分办去向并生成有依据答复要点
- 正式产物：分办建议与答复草稿

## Agent 职责

Agent 在程序事实上先取证再落笔：

1. 七个只读工具：`triage_overview`、`matter_detail`、`document_detail`、`deadline_detail`、`gap_detail`、`rule_detail`、`triage_candidates`。
2. 每步只输出一个 JSON：`tool` 或 `final`；最多 5 步。
3. final 前必须已有至少两个不同工具的成功 observation。
4. final 必须通过 28 项门禁；确认时重新计算每个 observation 的 sha256、计划摘要与终稿摘要。

## 模型职责

在程序给定的硬事实范围内，模型只能写四类内容：

1. 每个事项一句分办理由，必须点明承办单位或依据条款名称，说明为什么这样分办。
2. 受理类事项的答复要点（3–6 条），每条含可执行动作词并引用依据条款编号。
3. 2–4 条风险预警，急件必须提示时限压缩。
4. 总摘要，必须原样包含程序给出的五项锚点。

模型不得改写结论、承办单位、依据条款与时限，不得新增事项，不得引入白名单外的数字，不得作承诺性表述。

## 规则职责

程序先算，且结论不可被模型覆盖：

- 受理状态机：涉法涉诉 → 不予受理（R-SCOPE-01）；已答复的重复访 → 不再受理（R-DUP-01）；越级 → 转送市级（R-JUR-01）；其余 → 受理（R-TIME-01）。
- 时限：受理 15 日、办理 60 日、急件 30 日、转送 5 日，全部由日期加减得出，并标注是否已过基准日。
- 急件：`urgent_flag` 或该事项人数 ≥ 5。
- 材料缺口：按类别必需清单与提供的材料求差，区分「未提供」与「已过期」。
- 数字白名单：计数、人数、时限常数、全部日期分段，模型叙述中出现的数字必须落在集合内。

## 失败语义

| 情况 | 行为 |
| --- | --- |
| 未配置模型 | `ModelConfigError`，CLI 退出码 3，Web 503 |
| 模型超时 | `ModelTimeoutError`，退出码 4，Web 504 |
| HTTP 非 200 / 连接失败 | `ModelHTTPError`，退出码 10，Web 409 |
| 输出非 JSON / 少键 / 多键 / 类型错 | `ModelOutputError`，退出码 5，Web 502 |
| 28 项门禁任一不过 | `GateFailure`，退出码 9，不落库 |
| 修改后门禁不过 | `EditRejectedError` / `GateFailure`，原记录保持不变 |
| 内容与证明哈希不符 | `TamperError`，拒绝确认 |
| Agent final 前无工具 / 仅一个工具 | `PlanError`，不落库 |
| Agent 计划或终稿摘要被改 | `AgentTamperError`，拒绝确认 |
| Agent 工具 observation 重放不一致 | `AgentReplayError`，拒绝确认 |
| BYOK 未配置 / 连通失败 | `ModelConfigError` / `probe` 返回 `config`、`timeout`、`error` |

## 当前证据

- CI 在 Python 3.10 与 3.12 上各跑一遍完整用例，并生成 `build/ci-summary.json`。
- 合成证据覆盖：两次运行逐字节一致、篡改结论触发 G1-1/G1-3、清空模型配置触发 `ModelConfigError`。
- Agent 合成证据覆盖：4 步 3 工具、确认 v2、payload 篡改触发 `AgentTamperError`，共 8 次 HTTP。
- 报告 8 节、分办表 4 行、缺口表 2 行、门禁表 28 行均由程序渲染，模型无法直接写入报告文件。
