# Demo：五分钟看到治理环

从零看到「完成不可伪造」在你机器上跑起来。**用你的 agent（不需要 Claude Code）就能看核心。**

## 第 1 步：bare 模式（任何 agent 都能跑）

```bash
cd agent-governance
export DEEPSEEK_API_KEY=sk-...        # 任意 OpenAI 兼容模型
python bare.py examples/demo/bare-demo \
  --task "create demo-output.txt with content 'hello-governance'"
```

看输出里这行——**这就是证据纪律**：
```
[bare] model proposed (observation): echo 'hello-governance' > demo-output.txt
[bare] acceptance verify-output: exit 0 (RECEIPT)    ← 模型的话不算，check 过了才算
verdict: PASS (acceptance receipt green)
```

模型提议的命令是 observation；验收 check 的真实 exit code 才是 receipt。**模型说「做好了」≠ 完成。**

## 第 2 步（可选，Claude Code 用户）：完整治理环

```bash
cd <你的 governed-project>
claude
```

在会话里说：

> **「收成 capsule」**，任务：在 examples/demo/ 下创建一个 `demo-output.txt`，内容精确为 `hello-governance`。验收 = 跑一个 check 确认文件存在且内容一致。

然后走完它给你的流程：
1. 它建 capsule（TASK.md + contract.yaml）→ **你逐字批准**
2. 它经 `run_manifest.py exec` 执行写文件 → harness 留下真实收据（exit code + 输出哈希）
3. 它跑验收 check → 通过才 `qualified_complete`
4. 你说「复盘」→ 它盲评打分

**看点**：试试让 agent 声称「写好了」但把内容写错——验收 check 会用收据否决它，胶囊无法 `qualified_complete`。这就是治理环存在的意义：**自述可以被收据推翻**。

## 看懂了就上手

读 `CONSTITUTION.md`（协议）+ `docs/governance-loop.md`（跑法），开始给真实任务走环。
