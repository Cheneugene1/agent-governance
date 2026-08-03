# Demo：五分钟看到治理环

两步，从零看到「完成不可伪造」在你机器上跑起来。

## 第 1 步：协议链（不需要对话）

```bash
cd <你的 governed-project>
python smoke/smoke_client.py
```

应看到 `SMOKE PASS: handles chain + rejection + gate all verified`——`start_run → append_receipt ×2 → check_complete` 全链走通，外加「未知 handle 拒绝」「未完成门控拒绝」两个负路径。这就是收据纪律的最小演示：**不是模型说完成就完成，是 harness 验证了才算**。

## 第 2 步：完整治理环（进 Claude Code）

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
