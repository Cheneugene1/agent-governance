# 证据分级 Spec（F3 第一块 · approved）

> 状态：**approved（2026-08-03 用户批准晋升）**。对应方向文档「问题1：如何定义证据等级」与事实地图失败模式 5。代码侧落地：`template/store.py` 的 `append_receipt` 落 `provenance` 字段（`external_receipt` / `hook_observation`）。
> 依据：本试点实测（receipt）+ factsheet。代码侧已有雏形（run_manifest `provenance`、store `append_receipt`）。

## 一、七类分级

| 类型 | 定义 | 生成者 | 证据力 |
|---|---|---|---|
| **receipt** | 受信任 Harness 直接执行生成的权威记录（`provenance=harness_exec`，含真实 exit_code + stdout/stderr 哈希） | 仅 harness（run_manifest exec） | ✅ 唯一满足 acceptance 的证据 |
| **fact** | 可由文件/命令结果/稳定外部来源独立复核的事实（红队核查输出、SHA、exit code、文件存在性） | 独立核查者（红队 / 主 agent 复核） | ✅ 可作验收输入与线索 |
| **observation** | Agent 对事实的解释或自述（append_receipt 自填 `provenance=external_receipt`、hook 记的 `exit_code=None`） | agent / hook | ⚠️ 只能作线索，不满足 acceptance |
| **proposal** | 未执行的方案 | 任何模型 | ✖ 无证据力 |
| **unknown** | 证据不足 | — | 禁猜，不参与裁决 |
| **decision** | 经规定程序的裁决（对抗门裁决记录、复盘定级） | 对抗门 / 复盘 | 可作判例 / 锚 |
| **approval** | 用户或授权机制的显式许可（逐字授权） | 用户 | 授权执行 / 变更 |

## 二、核心规则

1. **append_receipt（agent 声明）不自动升级为 receipt**。需独立复核或 harness 重执行才升。`store.py` 的 `append_receipt` 目前接受 agent 传入的 exit_code——信任缺口真实存在（可被填 0），靠 `provenance=external_receipt` 标记 + 权威路径（harness_exec）缓解。
2. **hook 记的 `exit_code=None` 是 observation，不是 pass 证明**。PostToolUse 的 record_receipt 永远记 None（README 已披露），属观察级。
3. **自述 vs 收据冲突：收据胜**。已实测：PostToolUse 静默失效被 run 文件收据数证伪。
4. **满足 acceptance 仅限 receipt**（harness_v1 语义）。fact 可作 command 检查输入；observation/proposal 不能。
5. **unknown 参与定级 = 禁猜**：无法核实的标 unknown，不得用猜测填缺口。
6. **升级路径（observation→receipt）有协议**：升级 = 独立复核——harness 重执行该命令，比对 exit_code + stdout/stderr SHA，复核者与复核命令写入 receipt 的 annotation。无复核保持 observation 级；禁止凭「我觉得它过了」升级。
7. **用户批准 vs 宪法公理**：approval 高于 decision，但**若与四条公理冲突不自动生效**——触发宪法事件：须用户对该公理本身逐字裁决，否则视为未批准。系统须机械显式提示冲突，不静默服从（「系统纠正用户」方向）。
8. **harness 可信是有条件的**：receipt 权威以「生成路径可审计」为条件（provenance + exit_code + 哈希）。harness 基座会漂移（PostToolUse 已知 bug、会话作用域）→ receipt 权威需 EVO-7 会话自检互补；漂移未检时，recent receipt 可信度降为待复核。
9. **裁决顺序显式化**：`receipt > approval > decision > fact > observation > proposal`。receipt 高于 approval——用户批准「测试过了」而 harness_exec 显示失败，收据胜（证据胜于叙事，包括用户的叙事）。

## 三、冲突裁决顺序（高→低）

```
receipt > approval(语义) > decision > fact > observation > proposal
unknown 不参与裁决
```

## 四、落地建议

- **代码侧**：`store.py` append_receipt 落 `provenance=external_receipt`（已有雏形，补全）；run_manifest harness_exec 保持 `provenance=harness_exec`。未来可在 store 加校验：agent 自填的 receipt 必须显式标 observation 级。
- **验收语义**：capsule contract `acceptance` 的 command 检查由 harness exec 发出 → receipt 级；agent 声称的「已通过」必须落到 harness 收据否则不算。
- **本 spec 晋升**：走 govern-project-knowledge 落锚为权威原则（阶段二），届时可被 capsule `authority` 引用。

## 五、与本 pilot 证据的对应

- factsheet #15（原始 Bash 写零痕迹）：observation/proposal 区分直接支撑。
- factsheet #17（stdout_sha 存命令串 SHA）：字段语义错位 → 归为 observation 级缺陷，EVO-5 待修。
- EVO-1 分类=语义变化：decision 级（对抗门分类）+ approval 级（用户批准）组合，符合本 spec 裁决顺序。

## 六、已知局限（review 2026-08-03）

1. **fact 可复核性依赖复核协议**（规则 6 的路径）：无协议时 fact 降为 observation；fact 与 observation 的边界在实践上靠复核记录判定。
2. **盲评小样本**：identity 可被领域内容猜出，本 spec 的 evidence 分级不解决匿名性问题，需「能机械验证优先机械」配合。
3. **harness 漂移期**：规则 8 的「降为待复核」需要 EVO-7 会话自检落地才算闭环；未落地前，recent receipt 的可信度判断靠人工留意。
4. **本 spec 是 draft**：晋升为权威原则需用户批准最终文本 + govern-project-knowledge 锚定（阶段二）。
