# Agent Governance

**模型负责聪明，这套负责可信。** 一套**模型无关、证据驱动、不可自批、受控进化**的 Agent 治理协议 + 参考实现。

> 「治理」= 给 agent 装一层**不可伪造的验收**：谁说「做好了」都不算数，真实执行的 check 过了才算。

## 它解决什么

裸 agent 有三个结构性缺陷：会**过度声称**（「修好了」其实测试没过）、会**越界写**、会**自评虚高**。本协议用机械机制（不是提示词）堵这三个洞：**收据 > 自述**、**确定性 gate**、**盲评防自我恭维**。bare 模式演示第一个（overclaim 被收据否决）；完整版覆盖全部三个。

## 快速上手（你的 agent 就能跑，不用装任何东西）

**先回答：你用哪个 agent？**

| 你的 agent | 推荐 | 命令 |
|---|---|---|
| **其他 agent**（Trae / Cursor / Windsurf / 你自己的） | **bare 模式** | `python bare.py examples/demo/bare-demo --command "echo hello-governance > demo-output.txt"` |
| **Claude Code CLI** | 完整版（可选厚体验） | `python install.py && cd governed-project && claude` |

```bash
git clone <your-repo-url> agent-governance && cd agent-governance
pip install -r requirements.txt
python bare.py examples/demo/bare-demo \
  --command "echo hello-governance > demo-output.txt"
```

两条命令跑通 demo：命令（observation）→ 真实执行 → 验收 check 的 **exit code 裁决（receipt）**——谁说「做好了」都不算数，check 过了才算。`--command` 直接给命令，**不需要 API key**；想让模型自动提议命令，加 `--task --model --key-env`（可选）。**不要跑 install.py**——它装的是 Claude Code 专属的 hooks/skills/MCP，在你的 agent 里不会激活。

**有 Claude Code？** 完整版在此基础上多拿到确定性 gate / 5 skills / MCP / 会话自检，见 [`INSTALL.md`](./INSTALL.md)。

## 三档车道（先理解这个，「批准」就不重了）

- **L1 只读免批准** — 只读动作直接做，不问。
- **L2 标准 Gate** — 常规写操作，胶囊逐字批准。
- **L3 对抗 + 单独授权** — 重大 / 不可逆 / 跨界，双轴对抗 + 你批准。

关键：**验收 check 就是独立评审者**——它机械、无利益、不可被说动，所以「不可自批」不需要第二个 agent。

## 快速了解

- [`CONSTITUTION.md`](./CONSTITUTION.md) — 协议本体：7 条硬核心 / 证据分级 / 进化协议 / 三权分立 / 可移植要求。
- [`GOVERNANCE.md`](./GOVERNANCE.md) — 说明文档：机制、怎么用、怎么移植。
- [`docs/evidence.md`](./docs/evidence.md) — **仓库内实证**：真实抓到的 overclaim、进化环、盲评纠正、成本。
- [`template/`](./template/) + [`skills/`](./skills/) — 参考实现（任意模型/宿主可移植）。

## 一分钟怎么用（完整版流程；bare 模式自动走精简环）

1. 把任务压成 **capsule**（TASK.md + contract.yaml：写范围/禁止项/验收/claim 边界）。
2. **用户逐字批准**（只对 L2/L3；L1 免批准）。
3. **harness 执行**留真实收据（命令/退出码/输出哈希）。
4. **验收**：终态验证通过才算完成，禁自述。
5. **复盘**：盲评打分，决策质量与结果分开。
6. 发现问题 → **进化环** → 派生新版本 → 台账记录。

## 移植到你的模型/宿主

协议不绑模型/宿主。只需一个「harness」满足宪法 §8 四条：真实收据、确定性阻断、独立复评、用户逐字授权。模型适配器只做「启动/给上下文/限工具/记录」，不做「批准/生成权威收据/改宪法/自定完成」。为什么不用平台内置 hooks？——它们绑宿主且不保证这套硬核心；这是协议，hooks 只是宿主之一。

## 许可

MIT（见 [`LICENSE`](./LICENSE)）。参考实现中的依赖许可见 [`THIRD-PARTY.md`](./THIRD-PARTY.md)。
