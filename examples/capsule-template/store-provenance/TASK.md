# Task: store 收据 provenance 字段落地（证据分级 Spec 代码侧）

## Goal
按证据分级 spec 把收据的"出身"落成代码：`store.append_receipt` 的收据记录新增 `provenance` 字段（默认 `external_receipt`，agent 经 MCP 声明 = observation 级）；`hooks/record_receipt.py` 记 `hook_observation`（exit_code=None，观察级）。

## In Scope
- store.py `append_receipt`：新增 `provenance: str = "external_receipt"` 参数，写入收据 dict
- record_receipt.py：调用 append_receipt 时传 `provenance="hook_observation"`
- 行为兼容：既有 exit_code/stdout_sha/stderr_sha/workdir 语义不变，smoke_client 兼容

## Out of Scope
- server.py / 其他 hooks / check_path 语义
- 改变既有收据字段语义
- MCP server 重启生效（新会话加载）
- git commit / push

## Authority
- evidence-grading-spec-2026-08-03.md（approved，用户批准晋升 + 代码落地）

## Read Routes
- `governance-pilot/store.py`（append_receipt 签名与收据 dict）
- `governance-pilot/hooks/record_receipt.py`（append_receipt 调用点）

## Baseline Change Rule
- 本胶囊 approved 后禁止原地改；改动需 plan-revision → revise
- 完成以 harness 收据为准，agent 自述不构成证据
