---
name: using-task-capsules
description: Use when an agent receives a task capsule, approved handoff baseline, TASK.md plus contract.yaml, or must execute long engineering work with strict allowed paths, progressive disclosure, command receipts, dirty-worktree auditing, and bounded completion claims.
---

# Using Task Capsules

Execute the approved baseline while the Harness records facts. Manifest receipts outrank agent observations; `report.md` is generated from the manifest.

> **Claude Code 承载说明**：本 skill 中"Harness"指记录命令 receipt 的运行时。Claude Code 没有 Codex 那样的平台级 Harness——`run_manifest.py` 脚本本身就是 Harness：每次 `exec`/`inspect`/`read` 调用即记录工作目录、时间戳、退出码、stdout/stderr 引用与哈希、工作区指纹。执行纪律 = 所有验收检查一律经 `run_manifest.py exec` 发出，禁止"先跑命令再事后补记"。契约里的 `harness_v1` / `execution_evidence` / `change_audit` 语义不变。

## Start

Read `TASK.md` and `contract.yaml`, validate, then initialize before optional reads or writes:

If the contract declares typed `preconditions`, run the read-only check first. `init` repeats it and refuses to create a run when it fails.

```powershell
python <skill-dir>\scripts\run_manifest.py precheck <capsule> --workspace <repo-root>
```

```powershell
python <skill-dir>\scripts\run_manifest.py init <capsule> `
  --run-id <id> --agent <name> --workspace <repo-root>
```

For `workspace_git_v1`, init records allowed-path state and pre-existing Git dirt. Read all required inputs. Read optional context only when its observable trigger is true, then record it.

```powershell
python <skill-dir>\scripts\run_manifest.py read <run> --ref <path> --reason <reason>
```

## Execute

Use `exec` for contract checks. It runs argv without a shell and records workdir, timestamps, exit code, stdout/stderr refs and hashes, and workspace state. A command check satisfies completion only when the recorded command exactly matches the approved `acceptance.run`; output hashes are rechecked at finish.

Init freezes Harness source/Python identity in the manifest. Receipts reference that Harness identity. Approved contracts may bind artifact locations to environment variables; relative paths resolve from the manifest workspace and must remain in `allowed_paths`. `exec` injects the frozen values and ignores conflicting caller environment values.

Receipt `workspace_state_*` fingerprints always use the **manifest workspace root** supplied at `init` (`--workspace`). They do **not** follow the command `--workdir`.

Receipt schema for workspace fingerprints:

- When `workspace` is set: `workspace_state_before` / `workspace_state_after` are 64-char content SHA digests; do not set `workspace_state_error`.
- When `workspace` is missing: `workspace_state_before: null`, `workspace_state_after: null`, and `workspace_state_error: "workspace not supplied"`. Never emit a lookalike empty-state SHA. `red_green` completion treats incomplete fingerprints as gate failures (`workspace fingerprint incomplete`), not as valid workspace-change evidence.

For `workspace_git_v1`, `changedDuringRun` compares **content identity** (`exists` + content SHA). Pure mtime, size-metadata, or Git status-letter drift does not count as a change. Creates, deletes, and SHA changes do. Outside-allowlist content changes still appear in `outsideAllowedPaths`.

```powershell
python <skill-dir>\scripts\run_manifest.py exec `
  --acceptance-id <id> --workdir <dir> <run> -- python -m pytest -q
```

注意两点（实测确认）：`--acceptance-id`/`--workdir` 必须放在 `<run>` 之前——`argv` 是 `REMAINDER`，会吞掉位置参数之后的一切。契约 `acceptance.run` 必须写成 argv 的单空格 join 形式（含空格的参数不要内嵌引号，如 `python -c print('x')`），因为 `exec` 记录 `command` 时就是 `" ".join(argv)`，`finish` 按字符串相等比对。

For `red_green`, execute the same acceptance ID with `--phase red`, change product state, then `--phase green`. For `projection` and `state_transition`, the checker must print **exactly one JSON object** on stdout matching the contract. Use `assets/typed-acceptance.examples.yaml` for shapes.

For external inspection output, avoid shell-escaped JSON. Use one source only; the receipt stores the object, source mode, and content SHA, never the input file path:

```powershell
python <skill-dir>\scripts\run_manifest.py inspect <run> `
  --acceptance-id <id> --result pass --data-file <result.json>
```

`command` and `changes` are legacy external declarations. They do not satisfy `harness_v1` completion.

## Observations

Agent interpretation is explicitly non-authoritative:

```powershell
python <skill-dir>\scripts\run_manifest.py observe <run> `
  --acceptance-id <id> --outcome unknown --text <observation>
```

If an observation says pass while the latest receipt failed, the report emits `evidence_conflict` and completion is rejected.

Historical context belongs in `note --kind execution_context`. A failed receipt remains immutable evidence; `explain` appends a separate annotation without altering the receipt:

```powershell
python <skill-dir>\scripts\run_manifest.py explain <run> `
  --receipt-id <cmd-id> --text <why-it-failed>
```

## Status

Record a structured issue before non-completion:

- Contract field must change: `baseline_change_required`.
- Authorized work unfinished: `execution_incomplete`, then `partial`.
- External dependency prevents progress: `external_blocked`, then `blocked`.

Never edit an approved baseline. The creating Skill derives its successor.

## Finish

Add only human judgment with `note`, then finish. The finalizer always runs change audit, including for non-completion statuses.

```powershell
python <skill-dir>\scripts\run_manifest.py finish <run> --status <status>
```

Completion requires mandatory reads, authoritative receipts, typed checks, no evidence conflicts, and a complete automatic change audit within `allowed_paths`. Every status gets `completion_gate_findings`; non-complete reports still expose missing checks, changed files, failures, audit gaps, and outside paths.

## Common mistakes

- Running checks directly and recording them afterward.
- Calling `partial` when the baseline must change.
- Treating an agent note as evidence.
- Reading every optional reference "to be safe."
