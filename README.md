# Agent Governance

一套**模型无关、证据驱动、不可自批、受控进化**的 Agent 治理协议 + 参考实现。

## 它解决什么

裸 agent 有三个结构性缺陷：会过度声称（「修好了」其实测试没过）、会越界写、会自评虚高。本协议用**机械机制**（不是提示词）堵这三个洞：**收据 > 自述**、**确定性 gate**、**盲评防自我恭维**。

## 60 秒上手

**先回答：你用哪个 agent？**

| 你的 agent | 推荐 | 命令 |
|---|---|---|
| **其他 agent**（Trae / Cursor / Windsurf / 你自己的） | **bare 模式**（推荐） | `python bare.py examples/demo/bare-demo --task "create demo-output.txt with content 'hello-governance'"` |
| **Claude Code CLI** | 完整版（严格更好） | `python install.py && cd governed-project && claude` |

**非 Claude Code 用户，直接用 bare 模式（不需要装任何东西，模型 API + git 就行）：**

```bash
git clone <your-repo-url> agent-governance && cd agent-governance
export DEEPSEEK_API_KEY=sk-...      # 任意 OpenAI 兼容模型
python bare.py examples/demo/bare-demo \
  --task "create demo-output.txt with content 'hello-governance'"
```

bare 模式：模型提命令（observation）→ 真实执行 → 验收 check 的 **exit code 裁决（receipt）**——模型说「做好了」不算数，check 过了才算。**不要跑 install.py**——它装的是 Claude Code 专属的 hooks/skills/MCP，在你的 agent 里不会激活。

**有 Claude Code CLI？** 完整版严格更好（确定性 gate / 5 skills / MCP / 会话自检），见 [`INSTALL.md`](./INSTALL.md)。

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
