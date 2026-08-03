# Governance Rules

## Document Roles

| Document | Owns | Must not own |
|---|---|---|
| `ONBOARDING.md` | Reading order, commands, working agreement | Current sprint details |
| `STATUS.md` | Current delivered state and verified metrics | Long design rationale |
| `ROADMAP.md` | Ordered outcomes and gates | Detailed implementation steps |
| `_knowledge/CURRENT-HANDOFF.md` | Safe restart point and immediate next action | Project history |
| `_knowledge/README.md` | Topic-to-document index | Duplicated domain knowledge |
| `_knowledge/*.md` | Stable domain facts and boundaries | Volatile counters |
| Decision records | One locked decision and its rationale | Rolling status |
| Active plans | Boundary and small gate cards for the next execution slice | Audit history, pseudo-code, permanent architecture truth |
| Archived plans | Historical record after completion | Current state or execution authority |

## Active Plan Shape

An active plan is an execution entry point, not a notebook. Prefer:

- `Boundary`: target, non-goals, current baseline, invariants, acceptance bar.
- `Gate W1/W2/...`: one card per implementation slice.
- Each gate card: goal, allowed files, forbidden changes, verification, rollback.
- `Audit Notes` or decision records: evidence tables, correction history, rationale.

Keep active plans below 200 lines unless explicitly exempted. When a plan needs more
detail, split the detail out instead of extending the active execution file.

## Metadata

Managed Markdown should begin with:

```yaml
---
knowledge_status: current
owner: project
last_verified_commit: unknown
source_of_truth: code-and-tests
---
```

Allowed status values are `current`, `draft`, `superseded`, and `archived`.

`last_verified_commit` means the content was checked against that commit. It is not a last-edited timestamp. Use `unknown` until verification actually occurs.

## Shared Facts

Use shared facts only for important values repeated across entry documents:

```markdown
<!-- kg:fact tests.total=598 -->
<!-- kg:fact migration.governed=0/17 -->
<!-- kg:fact enforcement=none -->
```

The audit reports conflicting values for the same key. Keep the number of shared facts small.

## Severity

- `ERROR`: broken link, conflicting shared fact, missing required entry point, invalid metadata state.
- `WARN`: oversized document, missing metadata, changed source since verification, unmapped code change.
- `INFO`: optional improvement or review reminder.

Warnings become blocking only in `--strict` mode. Adopt strict mode after the initial backlog is understood.

## Semantic Review

Mechanical checks cannot establish whether architecture prose is true. For each affected document:

1. Identify its declared source of truth.
2. Inspect relevant code and tests.
3. Compare locked decisions.
4. Remove duplicated volatile facts or convert them to shared fact markers.
5. Update `last_verified_commit` only after verification.
