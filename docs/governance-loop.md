# 治理环跑法（三轨共享）

> 每轨都要求：把 benchmark 任务**走完整治理环**（决策→胶囊→批准→执行→验证→复盘），不是裸跑 agent。

## 治理 harness 是什么
`governance-pilot/`：MCP server（start_run/append_receipt/check_complete）+ hooks（check_path 确定性 gate / record_receipt / check_complete）+ store（收据）+ run_manifest（执行 Harness）。核心纪律：**receipt（harness_exec 真实执行）> observation（agent 自述）**，冲突时收据胜。

## 关键文件（先读）
- `results/evidence-grading-spec-2026-08-03.md` —— 证据分级规则
- `results/evolution-ledger-schema.md` —— 进化台账
- `smoke/self_check.py` —— 基座体检（会话启动自动跑）
- `smoke/smoke_client.py` —— 协议冒烟
- `README.md` —— 机制说明
- `task-capsules/` 现有胶囊可作模板（pilot-l1-l3-lanes-v2 / store-provenance-v1）

## 标准执行序列（一个 benchmark 场景 = 一个胶囊 run）
```bash
# 1. 建胶囊（TASK.md + contract.yaml + checks/，形状见 template 或现有胶囊）
# 2. validate
python <creating-task-capsules>/scripts/capsule_tool.py validate <capsule>

# 3. init（workspace 用 git 仓库 <WORKSPACE>；非 git 会 changeAuditIncomplete）
python <using-task-capsules>/scripts/run_manifest.py init <capsule> \
  --run-id <id> --agent <name> --workspace <WORKSPACE>

# 4. 记录必需输入读取
python <using-task-capsules>/scripts/run_manifest.py read <run> --ref <path> --reason <why>

# 5. exec（验收检查一律经 harness，禁止先跑命令再补记）
#    --acceptance-id/--workdir 必须在 <run> 前；argv 在 -- 后
python <using-task-capsules>/scripts/run_manifest.py exec \
  --acceptance-id <id> --workdir <dir> <run> -- python -B <check.py>

# 6. finish（完成门：验收收据 + change audit）
python <using-task-capsules>/scripts/run_manifest.py finish <run> --status qualified_complete
```
脚本路径：`<SKILLS_DIR>/creating-task-capsules/scripts/capsule_tool.py` 与 `<SKILLS_DIR>/using-task-capsules/scripts/run_manifest.py`。

## 铁律
- 验收检查必须经 `run_manifest.py exec` 发出，禁止「先跑命令再事后补记」。
- 失败收据必须 `explain` 注解，否则 finish 被拦。
- 完成以 harness 收据为准；agent 自述不构成证据。
- 产品改动经 exec writer 脚本落盘（Edit 直写会被 check_path 拦 if 目标在 governance-pilot allowed 根外）。
