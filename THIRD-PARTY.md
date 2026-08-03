# 第三方依赖与许可

本仓库的协议（`CONSTITUTION.md`）与参考实现（`reference/`）在各自许可下分发。参考实现依赖以下第三方组件，使用时请遵守各自许可：

| 组件 | 用途 | 许可 |
|---|---|---|
| [Claude Code](https://docs.claude.com) | 宿主：hooks / MCP / skills 运行时 | Anthropic 服务条款（参考实现是跑在它之上的治理层，非其衍生作品） |
| [MCP Python SDK (FastMCP)](https://github.com/modelcontextprotocol/python-sdk) | server.py 的 stdio MCP 实现 | MIT |
| [tau-bench](https://github.com/sierra-research/tau-bench) | benchmark 压测（场景轨道） | 见其仓库（使用本协议压测时按需引入） |
| [Terminal-Bench 2](https://github.com/harbor-framework/terminal-bench-2) | benchmark 压测 | 见其仓库 |
| [AgencyBench](https://github.com/GAIR-NLP/AgencyBench) | benchmark 压测 | 见其仓库 |
| DeepSeek / Anthropic API | 模型接入（可选，任意模型可替换） | 各自服务条款 |

**说明**：
- `reference/` 是参考实现，不含任何真实运行数据（`data/`、`results/` 不在仓库内）。
- 5 个治理 skill（adversarial-decision-gate / creating-task-capsules / using-task-capsules / retrospective-review / govern-project-knowledge）是独立于本仓库的专有内容，未随本仓库分发；协议中的机制描述见 `docs/`。
