---
name: creating-task-capsules
description: Use when an agent must turn a long engineering prompt, scattered project references, or a multi-agent handoff into a compact approved baseline with strict write scope, executable evidence requirements, progressive disclosure, and auditable revisions.
---

# Creating Task Capsules

Compile task facts into a small execution baseline. Optimize for reliable attention and observable evidence, not directory completeness.

## Shape

Create only:

```text
<capsule>/
  TASK.md
  contract.yaml
  runs/
```

Link authoritative project files instead of copying them. Generated revision metadata belongs under `runs/`.

## Compile

1. Separate user decisions, executable facts, evidence, observations, and unknowns.
2. Put scope, prohibitions, interfaces, irreversible actions, and claim limits in the mandatory baseline.
3. Keep `TASK.md` near 80 lines: goal, in/out scope, authority, unknowns, read routes, and baseline-change rule.
4. Keep `contract.yaml` machine-checkable and set new engineering baselines to:

```yaml
execution_evidence: harness_v1
change_audit: workspace_git_v1
```

5. Use `draft` while requirements move; use `approved` only after exact user authorization.
6. Validate before handoff.

Optional typed `preconditions` may assert a read-only starting state such as a JSON subset. They may block run creation, never repair state. Optional `artifacts` may bind approved baseline-derived paths using only `{baseline}`; bindings default to `kind: path` and must stay within `allowed_paths`. Pure scalar bindings require explicit `kind: value`.

Optional references require `ref`, `read_when`, and `reason`. Facts that change permission or completion semantics are mandatory.

## Acceptance

Use the lightest observable type:

- `command`: one Harness-executed check.
- `red_green`: required failing defect signature followed by a green receipt after workspace state changes.
- `projection`: selected path must include required evidence and exclude contamination.
- `state_transition`: captures before, user action, and after state rather than element existence.
- `inspect`: bounded human or tool inspection when execution is impossible.

### Projection stdout contract

A `projection` checker executed via Harness `exec` must print **exactly one JSON object** to stdout (no surrounding prose). That object must include:

- `observed`: a required array of strings (evidence ids and/or rendered tokens present on the projected surface)

Harness completion checks:

- every `mustInclude` entry is present in `observed`
- no `mustExclude` entry is present in `observed`

Product-specific identifiers such as `evidenceId` values belong in the capsule `contract.yaml`, not this Skill.

Load `assets/typed-acceptance.examples.yaml` only when a typed check is needed.

## Revise

Never edit an approved capsule in place:

First inspect a non-writing revision plan. `allowed_paths` additions are mechanical candidates; acceptance, authority, and forbidden changes remain human-reviewed semantic changes.

```powershell
python <skill-dir>\scripts\capsule_tool.py plan-revision <old> --from-run <old-run>
```

```powershell
python <skill-dir>\scripts\capsule_tool.py revise <old> <new> `
  --new-baseline <n> --from-run <old-run> --approved
```

Automatic revision currently handles `allowed_paths`; acceptance, authority, forbidden rules, or task meaning require explicit user-reviewed revision. The source run must match the frozen baseline content digest. A plan does not authorize or apply any change.

## Validate

```powershell
python <skill-dir>\scripts\capsule_tool.py validate <capsule>
```

Validation covers structure, typed acceptance/preconditions, artifact token shape, optional-context hazards, UTF-8, replacement characters, and invisible controls. It cannot prove the task abstraction is correct.

## Common mistakes

- Copying a project Wiki into the capsule.
- Checking only positive presence in a multi-path task.
- Calling a final green check a TDD red/green proof.
- Rewriting unchanged fields during a permission-only revision.
