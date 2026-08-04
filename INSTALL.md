# 安装指南

> 目标：让「完成不可伪造」在你的 agent 上跑起来。**协议是模型/宿主无关的**，选哪条安装路径只取决于你用什么 agent。

## 先回答：你用哪个 agent？

| 你的情况 | 推荐路径 | 说明 |
|---|---|---|
| **不用 Claude Code**（Trae / Cursor / Windsurf / 你自己的 agent / 脚本） | **bare 模式**（`python bare.py`） | 只依赖 Python + git；**不需要装任何东西**（模型 API 仅当用 `--task` 让模型提议命令时可选）。**这是非 Claude Code 用户的默认推荐。** |
| **用 Claude Code CLI** | 完整版（`python install.py`） | 多拿到确定性 gate / 5 skills 自动加载 / MCP 工具 / 会话自检。Claude Code 只是**可选的完整版宿主**。 |

> ⚠️ **非 Claude Code 用户：不要跑 `install.py`。** 它装的是 Claude Code 专属的 hooks/skills/MCP，在你的 agent 里不会激活，还容易让你（或你的 agent）误以为要装 Claude Code。直接跳到下面的「bare 模式（非 Claude Code 用户）」。

## bare 模式（非 Claude Code 用户 · 推荐）

**前置**：Python 3.11+ · git。**不需要 Claude Code，演示连 API key 都不用**（模型只是可选的「提议者」）。

```bash
git clone <your-repo-url> agent-governance
cd agent-governance
pip install -r requirements.txt
# 方式 A：你自己给命令（免模型、免 API key）—— 推荐先跑这个
python bare.py examples/demo/bare-demo \
  --command "echo hello-governance > demo-output.txt"

# 方式 B：让模型自动提议（需要 API key，可选）
export DEEPSEEK_API_KEY=sk-...
python bare.py examples/demo/bare-demo \
  --task "create demo-output.txt with content 'hello-governance'" \
  --api-base https://api.deepseek.com/v1 --model deepseek-chat
```

bare 模式流程：**命令（observation）→ 真实执行 → 验收 check 的 exit code 裁决（receipt）**。谁说「做好了」都不算数，check 过了才算——核心证据纪律保留。

想用它做自己的任务：把任务压成一个 capsule（TASK.md + contract.yaml，参考 `examples/demo/bare-demo/`），`python bare.py <你的capsule> --command "..."`（或 `--task` 走模型）。

## 完整版（Claude Code 用户）

**前置**：Python 3.11+ · **Claude Code CLI**（`claude --version`）· 一个模型 API。

```bash
git clone <your-repo-url> agent-governance
cd agent-governance
pip install -r requirements.txt
python install.py          # 或 Unix: ./setup.sh | Windows: .\setup.ps1
cd governed-project && claude
```

`install.py` 会做：
1. 复制 `template/` → `./governed-project/`（server / store / hooks / smoke / run_manifest）
2. 安装 5 个 skill → `~/.claude/skills/`
3. 写 `.claude/settings.json`（四条 hooks：check_path gate / record_receipt / check_complete / SessionStart 自检）
4. 注册 `governance` MCP server（`claude mcp add`）
5. 跑 `self_check.py` 验证基座

期望输出：
```
summary: OK-with-known-broken     ← 基座健康；KNOWN 是已知 bug，非你的故障
self-check exit code: 0
```

然后在 Claude Code 里说 **「收成 capsule」**，给一个小任务，走完整治理环：胶囊 → 你批准 → harness 执行留痕 → 验收 → 复盘。

## 跨平台

- `install.py` 自动检测 `sys.executable` 并把真实路径写进 hooks——Windows / macOS / Linux 通用。
- hooks 命令统一用正斜杠路径（Windows 也能跑）。
- `setup.sh`（Unix）/ `setup.ps1`（Windows）是 `install.py` 的薄包装。

## 已知项（诚实披露，不是你的故障）

| 已知项 | 影响 |
|---|---|
| `PostToolUse` hook 对模型发起的 Bash 不触发（Claude Code v2.x 已知 bug #59513/#36310） | 权威收据走 `run_manifest` harness_exec，不走 PostToolUse——不影响验收 |
| `SessionStart` 自检真实触发待首次验证 | 首次开新会话后看 `results/self-check/latest.json` 时间戳是否刷新 |
| Bash 写路径无确定性预阻断（只审计） | `run_manifest` change audit 兜底记录越界写；实现层预阻断（EVO-1a）是后续进化事件 |

## 疑难

- MCP 注册失败（`claude` CLI 未装/版本旧）：手动 `claude mcp add governance -- python C:/path/to/governed-project/server.py`
- `summary: DRIFT`：看自检输出哪项 FAIL，一般是目标目录已存在旧数据或 hooks 路径没对上；删 `governed-project` 重装。
- 换模型：不改协议，只改模型 API 环境变量。

## 卸载

```bash
rm -rf governed-project
# skills 在 ~/.claude/skills/，按需删
# MCP：claude mcp remove governance
```
