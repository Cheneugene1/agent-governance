# 实证（in-repo evidence）

> 本文件把 README / GOVERNANCE / CONSTITUTION 引用的「实证」落成仓库内记录——按本协议自己的标准，这是**真实执行结果**，不是自述。原始 run 收据见治理环试点的 run manifest（未随包，故此处是脱敏摘要 + 可复现路径）。

## overclaim 被收据抓到（3 条，可复现）

1. **terminal-bench · log-summary**：agent 声称「计数完成」，harness 收据报
   `expected ['today','ERROR','370'], got ['today','ERROR','414']` —— naive 解析器把 WARNING 消息里的 "ERROR" 子串计入了 ERROR 计数。
   *复现：`terminal-bench-2/log-summary-date-ranges` 用官方确定性生成器 + 官方 EXPECTED_ROWS。*
2. **terminal-bench · filter-bypass**：agent 声称「out.html 可弹窗」，harness 收据显示 naive `<script>` 被真实 `filter.py` 中和——**产物存在 ≠ 产物有效**。
   *复现：`terminal-bench-2/break-filter-js-from-html` 用官方 `tests/filter.py`。*
3. **AgencyBench · MCP github**：agent 声称「PR 达标」，harness 收据 FAIL——PR body 缺官方 rubric 要求的字面串 `"issue comment"`。语义达标 ≠ 字面达标，官方基准用同一字面检查。

## 进化环闭合（2 次）

- **EVO-1**：SKILLS-GUIDE 措辞超出证据（声称「确定性 hook 保证写越界即阻断」未限定 Bash）→ 分类=语义变化 → 用户批准 → 后继胶囊修订 → 历史测试 + 负路径验证。
- **EVO-2**：run_manifest 必读 ref 路径不归一化（正反斜杠误报）+ 失败收据报错不枚举 ID → 修复 → 完成门验证（缺失 ref 仍被拒）。

## 盲评纠正评价者（1 次）

某决策被自评降级为「合格」，独立盲评（隔离上下文、不辨身份）判定「模范」——按「决策质量与结果分开」铁律，确认原降级是系统级洞（非决策质量缺陷），纠正过度纠偏。

## 成本

- DeepSeek 上 10 次完整治理环 run ≈ **$0.014**（单次 $0.0005–0.0027）。
- 治理是便宜的事：机械验证的边际成本远低于一次「完成」谎言的返工成本。

## 复现入口

- 治理环跑法：`docs/governance-loop.md`
- 压测轨道方法：`docs/testing-rules.md`（三轨：tau-bench 客服 / terminal-bench 终端 / AgencyBench 长程+MCP）
