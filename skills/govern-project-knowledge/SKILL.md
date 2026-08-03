---
name: govern-project-knowledge
description: Use when creating a software project, onboarding an AI or developer, auditing a knowledge base, maintaining STATUS/ROADMAP/CURRENT-HANDOFF/ONBOARDING files, reducing project context, or checking stale, conflicting, oversized, broken, or unmapped documentation. Apply this skill after significant code changes and whenever the user mentions progressive disclosure, knowledge decay, documentation drift, project memory, handoff quality, or keeping AI coding context current.
---

# Govern Project Knowledge

Keep project knowledge small, navigable, current, and verifiable. Treat code and tests as facts, locked decisions as constraints, and prose as a maintained index rather than memory.

## Choose A Mode

| Mode | Use it for | Default behavior |
|---|---|---|
| `init` | New or undocumented projects | Preview missing files; write only after approval |
| `audit` | Existing projects or suspected knowledge decay | Read-only report |
| `maintain` | After code or architecture changes | Identify affected docs; do not rewrite them automatically |

Projects may use either knowledge posture:

- `pragmatic`: govern facts and handoffs without a philosophy layer.
- `reflective`: add an evolving project philosophy for important design decisions.

Do not impose one project's philosophy on another. This skill supplies the formation and review process, not universal values.

## Workflow

1. Locate the project root and inspect existing entry documents.
2. Run the relevant script from this skill's `scripts/` directory.
3. Verify semantic claims against code, tests, and locked decisions. The script only checks mechanical facts.
4. Present findings before proposing edits.
5. Obtain explicit approval before changing any existing project document.
6. Update only affected authoritative documents. Do not mechanically touch every document.
7. Re-run `audit` and the project's normal tests after approved edits.

## Commands

Use the Python executable available in the workspace.

```text
python <skill>/scripts/initialize_project.py <project-root>
python <skill>/scripts/initialize_project.py <project-root> --apply
python <skill>/scripts/initialize_project.py <project-root> --reflective
python <skill>/scripts/initialize_project.py <project-root> --reflective --apply
python <skill>/scripts/activate_project.py <project-root> reflective
python <skill>/scripts/activate_project.py <project-root> reflective --apply
python <skill>/scripts/activate_project.py <project-root> pragmatic --apply
python <skill>/scripts/audit_knowledge.py <project-root>
python <skill>/scripts/audit_knowledge.py <project-root> --strict --json
python <skill>/scripts/maintain_knowledge.py <project-root> --base <git-ref>
```

`init` is dry-run unless `--apply` is supplied. Never add `--apply` until the user approves the preview.

Reflective initialization also installs an idempotent managed routing block in `AGENTS.md` and `CLAUDE.md`. Use `activate_project.py` to preview activation separately or to return to pragmatic mode. Never edit content outside the managed markers.

## Authority Order

Resolve conflicts in this order:

1. Executable code and passing tests
2. Locked decision records and schemas
3. Current handoff and status
4. Stable domain knowledge
5. Plans, reports, and archived material

Do not silently repair a conflict by picking convenient prose. Report the conflict and cite evidence.

## Progressive Disclosure Rules

- Keep entry documents at or below 200 lines unless the project config grants an explicit exception.
- Keep active implementation plans short: one boundary plus small gate cards, not a long execution script.
- Split plan evidence, audit history, and rationale into notes or decision records; do not put them in the execution entry point.
- Make `_knowledge/README.md` the topic-to-file navigation map.
- Keep current state out of stable architecture documents.
- Keep implementation detail out of `ROADMAP.md`.
- Archive completed plans; do not use them as current facts.
- Record machine-checkable shared facts as `<!-- kg:fact key=value -->` in authoritative docs.
- Mark unverifiable claims as `unknown`; do not guess.
- Prefer links to duplication. A summary should point to authority, not become another authority.

Read [governance-rules.md](references/governance-rules.md) when interpreting audit findings. Read [maintenance-workflow.md](references/maintenance-workflow.md) before approved documentation edits.

## Plan Hygiene Gate

Use this gate before writing or approving a plan that an agent will execute.

- Active plans should stay under 200 lines; 80-150 lines is better.
- Structure long work as `Boundary` plus `Gate W1`, `Gate W2`, and so on.
- Each gate card should fit in 20-40 lines and name the goal, allowed files, forbidden changes, verification commands, and rollback path.
- When handing work to an implementation agent, pass exactly one gate card plus links to the boundary and authority docs.
- Do not paste the entire active plan unless the task is a plan review or plan refactor.
- Put source-code inventories, audit rounds, pseudo-implementation, and design essays outside the active plan.
- If a plan starts growing, stop adding detail and split it before implementation begins.

Red flags:

- The plan has many rounds of correction history in the main body.
- The plan includes large source fact tables or pseudo-code.
- The next agent must read the whole file to execute one small slice.
- A handoff prompt includes every gate when the agent is supposed to execute only one.
- The plan duplicates facts already owned by code, tests, status, or decision records.

## Reflective Mode

Read [philosophy-workflow.md](references/philosophy-workflow.md) when a project enables reflective mode or when repeated implementation friction suggests a deeper design conflict.

At session entry, read only the `Philosophy Fingerprint` in `PROJECT-PHILOSOPHY.md`. Read the full document only for product positioning, architecture trade-offs, agent authority, automation boundaries, tolerance, recovery, or repeated drift from user intent.

Suggest a reflection pause only when one of these signals is present:

- the same issue causes two or more repair rounds;
- fixing one boundary repeatedly damages another;
- a metric rewards behavior that conflicts with user intent;
- several feature bugs reveal the same responsibility or value conflict;
- the user says the project is drifting from its original purpose;
- a technical solution exists, but the reason for choosing it remains unsettled.

The user decides whether to pause. After discussion, propose one to three candidate principles with scope, counterexample, and downside. A candidate becomes current only after explicit approval.

## Report Structure

Report in this order:

1. Blocking conflicts and broken references
2. Stale or unverifiable claims
3. Oversized entry points and context-cost problems
4. Missing ownership mappings
5. Proposed minimal changes
6. Items requiring user approval

## Safety Boundaries

- Do not overwrite or delete existing documents during initialization.
- Do not update prose merely to make the audit green.
- Do not claim a document is current because its timestamp is recent.
- Do not treat a clean audit as proof of semantic correctness.
- Do not read secrets, call networks, or execute project side effects.
- Do not install CI hooks automatically; propose them separately.
- Do not promote philosophy candidates or revise current principles without user approval.
