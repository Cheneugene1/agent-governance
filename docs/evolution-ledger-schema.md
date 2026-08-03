# 进化台账 Schema（F3② · draft）

> 记录每一次进化事件：从「机制与叙述不一致」到「派生新版本 + 验证 + 台账」。每个证据字段按 `evidence-grading-spec` 标等级（receipt/fact/observation/proposal/unknown/decision/approval）。
> 状态：draft（与 evidence-grading-spec 同源；晋升时机一致）。实例：`results/evolution-ledger.json`。

## 一、事件字段

| 字段 | 类型 | 必填 | 说明 | 证据等级 |
|---|---|---|---|---|
| `id` | string | ✅ | 事件编号，如 EVO-1 | — |
| `status` | enum | ✅ | `open` / `closed_<direction>` / `deferred` / `reverted` | — |
| `date` | YYYY-MM-DD | ✅ | 闭合/记录日期 | — |
| `claim` | `{text, grade}` | ✅ | 原系统声称（含过度承诺处） | fact / observation |
| `reality` | `{text, grade}` | ✅ | 实际行为（与 claim 的差异即发现） | receipt / fact |
| `classification` | `{type, basis}` | ✅ | `mechanical` / `semantic`；basis 引 spec 规则 | decision |
| `approved` | `{by, date, ref}` | ✅ | 用户逐字授权引用（semantic 必填） | approval |
| `direction_chosen` | string | ✅ | 方向 A / B / 并存 | decision |
| `change` | `{text, ref}` | ✅ | 派生新版本（capsule / 文件） | — |
| `evidence` | `[{type, ref, grade}]` | ✅ | 完成门 / 收据 / 事实引用 | 必须 receipt 或 fact |
| `tests` | `{historical: [], negative_path: []}` | ✅ | 回归 + 负路径验证引用 | receipt |
| `artifacts` | [path] | 可选 | 产物位置 | — |
| `linked_decision` | string | 可选 | 对抗门裁决记录 / 裁决 ID | decision |

## 二、校验规则

1. `id` 全局唯一。
2. `grade` ∈ {receipt, fact, observation, proposal, unknown, decision, approval}。
3. `status` ∈ {open, closed_*, deferred, reverted}。
4. `classification.type` ∈ {mechanical, semantic}；**semantic 必须有 `approved`（用户逐字授权）**；mechanical 可引用机械证明。
5. `claim` / `reality` 的 `grade` 不得为 proposal（必须是已发生的陈述）。
6. `evidence` 每项的 `grade` 必须为 receipt 或 fact（权威/可复核，禁 observation 当证据）。
7. 引用的 `change.ref` / `artifacts` 路径应存在（可验证）。
8. `tests.historical` / `negative_path` 非空（闭合事件必须有两类测试）。

## 三、落地

- 台账实例：`results/evolution-ledger.json`
- 校验脚本：`results/scripts/validate_evolution_ledger.py`（stdlib，与 retrospective `validate_ledger.py` 同型）
- 本 schema 覆盖方向文档阶段二「Evolution Event / Evolution Proposal / Verification Result / Rollback Record」的台账侧；盲评 bundle 与证据分级分别见 retrospective-review skill 与 evidence-grading-spec。
