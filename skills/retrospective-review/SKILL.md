---
name: retrospective-review
description: 项目复盘与决策打分。使用时机：用户要求复盘、给历史决策打分、做项目进度调查、评估某阶段用户/agent/skill 的表现、生成进度树报告；也适合无人值守时段（如夜间）执行——本 skill 全程只读项目资料，仅向自己的输出目录写报告，不碰代码、不改文档、不 commit、不外发。产出：结构化决策台账（JSON）+ 可交互进度树（自包含 HTML）+ 复盘报告（Markdown）。
---

# Retrospective Review

事后给决策打分，产出可追溯的复盘报告。与 adversarial-decision-gate 互补：对抗是事前的，复盘是事后的。评分对象包括：对抗得出的结论、用户本人的想法与干预、agent 的执行、skill 设计本身。

## 客观性四条铁律（违反则评分无效）

1. **决策质量与结果分开**。等级只评"当时可知条件下的决策质量"；结果单独跟踪（已验证/部分验证/被证伪/未知）。两者背离必须显式标注——背离是最有信息量的信号（好决策坏结果=运气，坏决策好结果=侥幸）。
2. **每个等级必须挂证据**。证据 = 授权记录、裁决记录、receipt、commit、文档位置（路径:行号）。拿不出证据的判断标 `unknown`，禁止猜测，禁止"感觉分"。
3. **打分者盲化**。打分子代理只收到决策内容 + 后续证据，**不告知决策者身份**（用户/agent/对抗）；定级完成后才把身份映射回去。禁止边打分边知道在给谁打。
   - **降级模式（无子代理可用或未获授权时）**：禁止越权派子代理。降级标准四步——① 产出完整盲化包 + 身份映射表，同批留档供日后复评；② 主 agent 按盲化包自评定级；③ 全部定级标 `待盲化复评`（台账 `review_status: self_pending_blind`）；④ 报告中显式声明置信度降级。获授权后用原盲化包做真盲化复评，diff 两版定级，diff 结果入台账。
4. **反方证据强制上桌**。每个高等级（模范/合格）必须回答"有没有证据表明这是错的"；每个低等级（失误）必须回答"在当时信息条件下是不是已尽力"。只找支持证据的打分是粉饰。
   - **防自我恭维条款**：整批零低分（无失误/侥幸）时，该分布本身视为可疑信号而非喜报——主动抽检 1 条模范级结论做反方重点复核（有子代理走二次对抗，无则主 agent 换视角复核），抽检结果入台账。抽样固定 1 条，禁止扩大为全批重打。

## 评分标准（硬部分，不许灵活）

维度、等级锚定、主导维度声明规则见 [references/scoring-rubric.md](references/scoring-rubric.md)。核心约定：

- **5 个固定维度**：证据基础、需求契合、风险处理、时机与成本、升级恰当性
- **5 个命名等级**：模范 / 合格 / 侥幸 / 失误 / unknown
- **不做加权平均**。每次定级必须写「主导维度声明」：本次由哪个维度决定、为什么。权重是显式的判断，不是隐藏的公式
- 同一批评分只许用同一套 rubric，禁止中途改尺

## 流程

```
收集（只读）→ 抽取决策点 → 盲化打分 → 身份映射 → 决策台账 JSON
  → 进度树 HTML + 复盘报告 → 三路出口
```

1. **收集**：读 PROJECT-STATE / 授权记录 / 裁决记录 / capsule runs 与 report / git log / philosophy history / skill-feedback。只读，禁止修改任何项目文件
2. **抽取决策点**：每个决策点记录当时选项、所选项、当时理由、证据。来源不明时标 unknown，不脑补
3. **盲化打分**：按 rubric 逐决策定级，附主导维度声明与反方证据
4. **台账**：决策台账 JSON 结构见 [references/ledger-schema.md](references/ledger-schema.md)，它是权威产出，进度树只是渲染
5. **渲染**：用 [assets/progress-tree-template.html](assets/progress-tree-template.html) 把台账注入模板（替换 `__LEDGER_JSON__` 占位），产出自包含 HTML；同时产出 Markdown 复盘报告（分布统计 + 背离信号 + 主题聚类，不做总分平均）
6. **三路出口**：低分的对抗结论 → adversarial-decision-gate 校准记录候选；反复出现的判断偏差 → 哲学候选；agent 执行问题 → 执行侧反馈。出口只产候选，落地需用户批准

## Codex 真盲评编排

1. 主 agent 先生成身份中立的盲化包和单独身份映射表；不得把预期等级、怀疑点或原结论传给打分代理。
2. 用 `spawn_agent` 的 fresh-context 任务派出打分代理，只传盲化包、rubric 和输出契约。
3. 用 `wait_agent` 收回结果；若代理报告包不完整，补齐原盲化包后重新派单，不在同一上下文泄露身份。
4. 主 agent 将身份映射回台账，并把自评与真盲评差异写入 `blind_review_diff`；没有 diff 字段不得标 `blind_reviewed`。

### Claude Code 等价编排

- `spawn_agent` → `Agent` 工具：每次调用即独立 fresh context，天然满足盲化隔离；派单时只传盲化包、rubric 和输出契约，不得传预期等级或原结论。
- `wait_agent` → 回收 `Agent` 返回结果；若包不完整，用 `SendMessage` 续问或另派新 `Agent`，不在打分代理上下文里泄露身份。
- 其余盲化协议（派单前六字段自查、身份清洗按 blinding-lexicon、diff 入台账）与 Codex 路径完全一致。

## 确定性产物工具

先验证台账，再渲染 HTML；两步都显式使用 UTF-8：

```powershell
python scripts/validate_ledger.py <output>\ledger.json
python scripts/render_progress_tree.py <output>\ledger.json <output>\progress-tree.html
```

验证失败时不得手工绕过或继续发布报告。台账是权威产物，HTML 必须由同一份已验证台账生成。

## 无人值守安全边界

本 skill 设计为可无人值守运行（如夜间）。边界：只读项目文件；只写自己的输出目录（默认 `results/retrospective-review-<date>/`）；禁止 commit/stage/push；禁止联网外发；禁止修改哲学、授权记录、裁决记录等任何权威文档。违反任一边界即中止并报告。

## 报告原则

- 呈现分布与模式，不呈现单一总分——一个项目的好坏不能被压成一个数
- 用户、agent、各 skill 分列计分板，但每个分数都能点开看证据
- 坦露 unknown：证据缺失的区域本身就是发现（知识治理的盲点）
- 整批零低分不作喜报：视为可疑信号，按防自我恭维条款抽检并在报告中说明

> 当前版本 v2.2（2026-07-26）：增加 Codex 真盲评编排、UTF-8 台账验证器和确定性 HTML 渲染器。v2.1：盲化协议增加派单前六字段完整性自查；身份清洗独立为 references/blinding-lexicon.md；子代理发现包不完整时须上交保留意见；D5 模范锚收紧。v1：盲化降级模式 + 防自我恭维抽检条款 + 台账 review_status/diff。暂缓观察：盲评代理抽查引用（规模大了再议）、两轮制扶正（成本待评估）。
