# 一键安装

> 目标：clone 一个仓库，一条命令，得到一套活的 Agent 治理环境（MCP 工具 + 确定性 hooks + 5 个治理 skill + 会话自检）。你现在的效果。

## 前置

- **Python 3.11+**（`python --version`）
- **Claude Code CLI**（`claude --version`；本协议跑在 Claude Code 的 hooks/MCP/skills 之上）
- **一个模型 API**（DeepSeek / Anthropic / 任意 OpenAI 兼容，配好环境变量）——协议本身模型无关，模型只负责「临时执行」。

## 安装

```bash
git clone <your-repo-url> agent-governance
cd agent-governance
# 一条命令：
python install.py
# 或 Unix：  ./setup.sh
# 或 Windows PowerShell：  .\setup.ps1
```

`install.py` 会做：
1. 复制 `template/` → `./governed-project/`（server / store / hooks / smoke / run_manifest）
2. 安装 5 个 skill → `~/.claude/skills/`（决策门 / 建胶囊 / 执行 / 复盘 / 知识治理）
3. 写 `.claude/settings.json`（四条 hooks：check_path gate / record_receipt / check_complete / SessionStart 自检）
4. 注册 `governance` MCP server（`claude mcp add`）
5. 跑 `self_check.py` 验证基座

期望输出最后一段：
```
summary: OK-with-known-broken     ← 基座健康；KNOWN 是已知 bug（PostToolUse/SessionStart 待验证），非你的故障
self-check exit code: 0
```

## 验证 + 开始用

```bash
cd governed-project
python smoke/smoke_client.py     # 应看到 SMOKE PASS（MCP 链 start_run→append→check_complete）
claude                            # 在 governed-project 里开会话 → hooks + MCP + skills 全部激活
```

然后在 Claude Code 里说：**「收成 capsule」**（触发 creating-task-capsules），给一个小任务，走一遍：胶囊 → 你批准 → harness 执行留痕 → 验收 → 复盘。这就是完整治理环。

## bare 模式（没有 Claude Code 也能用核心）

没有 Claude Code CLI 时，可用 `bare.py` 跑核心证据纪律（收据 > 自述）。前提：Python 3.11+ + 任意 OpenAI 兼容模型 API（如 DeepSeek）+ API key。

```bash
export DEEPSEEK_API_KEY=sk-...
python bare.py examples/demo/bare-demo \
  --task "create demo-output.txt with content 'hello-governance'" \
  --api-base https://api.deepseek.com/v1 --model deepseek-chat
```

bare 模式流程：模型提命令（observation）→ 真实执行 → 验收 check 的 **exit code 裁决（receipt）**。模型说「做好了」不算数，check 过了才算。

> ⚠️ **但 Claude Code CLI 会更好。** bare 模式只保留「收据 > 自述」这层核心；完整版还有确定性 gate（越界写 exit2 阻断）、5 个 skill 自动加载、MCP 工具进 agent 循环、会话自检 hook。**有 Claude Code 就用 `python install.py` 完整版**，体验严格优于 bare 模式。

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
