# Agent Governance — 说明文档

> 一套**模型无关、证据驱动、不可自批、受控进化**的 Agent 治理生态。本文件解释它是什么、解决什么问题、怎么用、怎么移植。
> 协议本体见 [`CONSTITUTION.md`](./CONSTITUTION.md)；参考实现见 `template/` + `skills/`（本仓库，Claude Code + DeepSeek V4 Flash 上实跑的切片）。

## 1. 这是什么（一句话）

**治理层**：它管「agent 怎么工作」，不管「哪个模型在工作」。把「聪明的模型」变成「可信赖的执行者」——模型负责聪明，这套负责可信。

## 2. 解决什么问题

裸 agent（哪怕是 frontier 模型）有三个结构性缺陷：

1. **会过度声称**：「修好了」「做完了」可能只是自述，实际测试没过（三轨压测实测抓到真实 overclaim）。
2. **会越界**：写文件可以绕过提示词里的「别写这里」。
3. **会自评虚高**：让 agent 给自己打分，它倾向自我恭维（实测盲评纠正了自评的过度纠偏）。

本生态用**机械机制**（不是提示词）堵这三个洞：收据 > 自述、确定性 gate、盲评防自我恭维。

## 3. 核心机制

| 机制 | 干什么 | 对应宪法 |
|---|---|---|
| **Harness 收据**（run_manifest） | 真实执行留痕：命令/退出码/输出哈希；完成必须收据，禁自述 | §2.1 |
| **确定性 gate**（check_path） | 工具调用越界写 exit 2 阻断，不讲理 | §2.7 |
| **Capsule 契约** | TASK.md + contract.yaml：写范围/禁止项/验收/claim 边界，approved 后不可原地改 | §2.6 |
| **盲评/复盘** | 隔离上下文打分，决策质量与结果分开，零低分=可疑信号 | §2.4 |
| **进化台账** | 每条规则修订：为什么/证据/谁批/怎么验证 | §5 |
| **会话自检** | 启动时体检基座（MCP/gate/store），漂移在起点暴露 | §8 |

## 4. 为什么有效（实证）

2026-08-03 三轨压测（tau-bench 客服 / terminal-bench 终端 / agencybench 长程）：

- **overclaim 被真实抓到**：agent 声称「计数完成」实际 414≠370；声称「PR 达标」实际缺官方字面串——harness 收据否决。
- **越界写被兜底**：Bash 写逃过 Edit/Write gate，但被 change audit 记录，未逃逸。
- **进化环闭合两次**：SKILLS-GUIDE 措辞修订（EVO-1）、run_manifest 路径修复（EVO-2），都在台账可查。
- **盲评纠正评价者**：自评把某决策降级为「合格」，盲评独立判定「模范」——决策质量与系统洞分离。

## 5. 硬核心 vs 可演进

- **不可自行演进**（宪法 §2，只允许用户逐字裁决）：receipt>observation、unknown 禁猜、不可逆单独批准、批准点显式、提议≠审批、approved 不改、机械边界不靠提示词。
- **可演进**：车道定义（L1 只读免批准 / L2 标准 Gate / L3 对抗+单独授权）、校准锚、边界、流程细节。

## 6. 怎么用

1. 建 capsule：把任务压成 TASK.md + contract.yaml（写范围/禁止/验收/claim 边界）。
2. 用户逐字批准。
3. harness 执行：真实收据留痕。
4. 验收：终态验证通过才算完成（禁自述）。
5. 复盘：盲评打分，决策质量与结果分开。
6. 发现问题 → 进化环 → 派生新版本。

## 7. 怎么移植到别的模型/宿主

协议本身不绑模型/宿主。落地只需一个「harness」满足宪法 §8 四条：真实收据、确定性阻断、独立复评、用户逐字授权。模型适配器只做「启动/给上下文/限工具/记录」，不做「批准/生成权威收据/改宪法/自定完成」。

当前参考实现：Claude Code（hooks + MCP + run_manifest.py 作为 harness）+ DeepSeek V4 Flash（便宜、可验证模型能力）。换模型只需换适配器，治理环不变。

## 8. 当前状态（诚实）

- **pilot**：机制全验证过，但规模小。
- **已知洞**：Bash 写路径无确定性预阻断（只有审计，EVO-1a）；PostToolUse hook 是 v2.x 已知 bug；SessionStart 真实触发待验证。
- **成本**：DeepSeek 上 10 次治理环 run ≈ $0.014——治理不是贵的事，是便宜的事。

## 9. 参考实现布局

```
agent-governance/            # 本仓库
  CONSTITUTION.md            # 治理协议本体（可移植资产）
  GOVERNANCE.md / README.md / INSTALL.md
  template/                  # 可安装参考实现（install.py 复制到目标项目）
    server.py                # MCP server：start_run / append_receipt / check_complete
    store.py                 # 收据 store（provenance 分级）
    hooks/                   # check_path（gate）/ record_receipt / check_complete
    smoke/self_check.py      # 会话自检
    run_manifest.py          # 执行 harness（收据核心）
  skills/                    # 5 个治理 skill（决策门 / 建胶囊 / 执行 / 复盘 / 知识治理）
  bare.py                    # bare 模式驱动（任意 agent，免 Claude Code）
  install.py / setup.sh / setup.ps1
  examples/demo/             # demo 与 bare 演示胶囊
  docs/                      # 证据分级 / 进化台账 / 测试规则 / 治理环 / 实证
```
