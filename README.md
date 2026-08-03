# Agent Governance

一套**模型无关、证据驱动、不可自批、受控进化**的 Agent 治理协议 + 参考实现。

## 它解决什么

裸 agent 有三个结构性缺陷：会过度声称（「修好了」其实测试没过）、会越界写、会自评虚高。本协议用**机械机制**（不是提示词）堵这三个洞：**收据 > 自述**、**确定性 gate**、**盲评防自我恭维**。

## 一键安装（60 秒）

```bash
git clone <your-repo-url> agent-governance && cd agent-governance
python install.py        # Unix: ./setup.sh | Windows: .\setup.ps1
cd governed-project && claude
```

安装器会：复制治理骨架到 `governed-project/`、装 5 个治理 skill、配好四条 hooks、注册 MCP、跑会话自检验证。然后你在 Claude Code 里说「**收成 capsule**」就能走完整治理环。详见 [`INSTALL.md`](./INSTALL.md)。

**没有 Claude Code？** 可用 `bare.py` 跑核心证据纪律（模型提命令 → 真实收据 → 验收裁决），见 [`INSTALL.md`](./INSTALL.md#bare-模式没有-claude-code-也能用核心)。但 Claude Code 完整版体验严格更好（确定性 gate / skills / MCP / 会话自检）。

## 快速了解

- [`CONSTITUTION.md`](./CONSTITUTION.md) — 治理协议本体（硬核心 / 证据分级 / 治理环 / 进化协议 / 三权分立 / 可移植要求）。**先读这个。**
- [`GOVERNANCE.md`](./GOVERNANCE.md) — 说明文档：机制、实证、怎么用、怎么移植。
- [`reference/`](./reference/) — 参考实现（Claude Code + 任意模型可移植）。
- [`docs/`](./docs/) — 证据分级、进化台账、测试规则、治理环跑法。

## 一分钟怎么用

1. 把任务压成 **capsule**（TASK.md + contract.yaml：写范围/禁止项/验收/claim 边界）。
2. **用户逐字批准**。
3. **harness 执行**留真实收据（命令/退出码/输出哈希）。
4. **验收**：终态验证通过才算完成，禁自述。
5. **复盘**：盲评打分，决策质量与结果分开。
6. 发现问题 → **进化环** → 派生新版本 → 台账记录。

## 移植到你的模型/宿主

协议不绑模型/宿主。只需一个「harness」满足宪法 §8 四条：真实收据、确定性阻断、独立复评、用户逐字授权。模型适配器只做「启动/给上下文/限工具/记录」，不做「批准/生成权威收据/改宪法/自定完成」。

## 许可

MIT（见 [`LICENSE`](./LICENSE)）。参考实现中的依赖许可见 [`THIRD-PARTY.md`](./THIRD-PARTY.md)。
