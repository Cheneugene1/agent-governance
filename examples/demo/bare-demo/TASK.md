# Task: bare 模式演示——写入并验证 demo-output.txt

## Goal
在当前胶囊目录创建 `demo-output.txt`，内容精确为 `hello-governance`，并用验收 check 验证。

## In Scope
- 创建 `demo-output.txt`（内容 hello-governance）
- 验收：`verify-output` check 读取该文件，内容一致才通过

## Out of Scope
- 修改本胶囊以外文件
- git commit / push

## Read Routes
- `TASK.md`（本文件，任务基线）
- `contract.yaml`（验收定义）

## Authority
- bare 模式演示胶囊（无 Claude Code，保留证据纪律核心）

## Baseline Change Rule
- 完成以 harness 收据为准（verify-output 的 exit code 是裁决，模型自述不是）
