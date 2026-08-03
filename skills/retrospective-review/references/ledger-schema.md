# 决策台账 JSON 结构（权威产出）

顶层：

```json
{
  "version": "1",
  "generated_at": "<ISO 时间>",
  "project": "<项目名>",
  "stage_axis": ["<阶段1>", "<阶段2>", "..."],
  "decisions": [ "<Decision，见下>" ],
  "scoreboards": {
    "user": { "模范": 0, "合格": 0, "侥幸": 0, "失误": 0, "unknown": 0 },
    "agent": { "..." : "同上" },
    "adversarial": { "..." : "同上" },
    "skills": { "<skill 名>": { "..." : "同上" } }
  },
  "divergence_signals": ["<决策质量与结果背离的 decision id + 一句话>"],
  "unknown_zones": ["<证据缺失区域描述>"]
}
```

Decision：

```json
{
  "id": "D-<日期>-<序号>",
  "date": "<YYYY-MM-DD>",
  "stage": "<所属阶段，须属于 stage_axis>",
  "title": "<一句话决策主题>",
  "conflict": "<什么和什么打架>",
  "options": ["<当时的选项>"],
  "chosen": "<所选项>",
  "rationale_at_time": "<当时理由，仅引用当时记录>",
  "actor": "user | agent | adversarial",
  "related_skill": "<相关 skill 名，无则 null>",
  "evidence_at_time": ["<路径:行号 或 receipt/commit id>"],
  "outcome": "validated | partial | refuted | unknown",
  "outcome_evidence": ["<后续证据>"],
  "ratings": {
    "D1": { "level": "模范|合格|侥幸|失误|unknown", "evidence": ["..."] },
    "D2": { "...": "同上" },
    "D3": { "...": "同上" },
    "D4": { "...": "同上" },
    "D5": { "...": "同上" }
  },
  "decisive_dimension": "D1-D5",
  "decisive_reason": "<为什么该维度主导本次定级>",
  "overall": "模范|合格|侥幸|失误|unknown",
  "counter_evidence": "<反方证据 或 已检索未发现的说明 + 检索范围>",
  "divergence": "<决策质量与结果是否背离，无则 null>",
  "review_status": "blind_reviewed | self_pending_blind",
  "blind_review_diff": "<盲化复评后的差异说明，未复评则 null>"
}
```

规则：

- `rationale_at_time` 只许引用决策时点已存在的记录；混入事后知识的定级无效
- `actor` 在盲化打分完成后才回填；降级模式（自评）下打分者也拿不到身份
- `review_status`：降级模式自评填 `self_pending_blind`；用原盲化包完成真盲化复评后改 `blind_reviewed`，diff 写入 `blind_review_diff`，两版定级都保留
- 每个 level 非 unknown 的 ratings 项必须至少一条 evidence
- scoreboards 由 decisions 聚合生成，禁止手填
- 台账写进输出目录 `ledger.json`，与进度树 HTML、复盘报告同批产出
