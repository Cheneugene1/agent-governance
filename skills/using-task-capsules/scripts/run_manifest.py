from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml


STATUSES = {
    "audit_complete",
    "qualified_complete",
    "partial",
    "blocked",
    "baseline_change_required",
}
COMPLETION_STATUSES = {"audit_complete", "qualified_complete"}
BASELINE_FIELDS = {"allowed_paths", "acceptance", "authority", "forbidden"}

_WIN_DRIVE = re.compile(r"^[A-Za-z]:$")
_WIN_PATH = re.compile(r"^[A-Za-z]:[\\/]")
_UNSUPPORTED_WILDCARD = re.compile(r"[*?\[\]]")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def manifest_path(run_dir: Path) -> Path:
    return run_dir / "manifest.json"


def load_manifest(run_dir: Path) -> dict[str, Any]:
    return json.loads(manifest_path(run_dir).read_text(encoding="utf-8"))


def clean_text(value: str, field: str) -> str:
    if "\ufffd" in value:
        raise ValueError(f"{field} contains Unicode replacement character")
    invalid = [char for char in value if unicodedata.category(char) == "Cc" and char not in "\n\r\t"]
    if invalid:
        raise ValueError(f"{field} contains control characters")
    return value


def save_manifest(run_dir: Path, data: dict[str, Any]) -> None:
    manifest_path(run_dir).write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def input_ref(item: Any) -> str:
    return item["ref"] if isinstance(item, dict) else str(item)


def normalize_ref(ref: str) -> str:
    """Case-fold + slash-normalize a ref for path-format-insensitive comparison."""
    return (ref or "").replace("\\", "/").lower()


def decode_argv(value: str | None) -> list[str] | None:
    if value is None:
        return None
    decoded = json.loads(value)
    if not isinstance(decoded, list) or not all(isinstance(item, str) for item in decoded):
        raise ValueError("argv JSON must be an array of strings")
    return decoded


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def harness_identity() -> dict[str, str]:
    return {
        "schema": "harness_v1",
        "run_manifest_sha256": sha256_bytes(Path(__file__).read_bytes()),
        "python_version": sys.version,
        "captured_at": now(),
    }


def baseline_identity(capsule_dir: Path) -> str:
    payload = (capsule_dir / "TASK.md").read_bytes() + b"\0" + (capsule_dir / "contract.yaml").read_bytes()
    return sha256_bytes(payload)


def identity_digest(identity: dict[str, Any]) -> str:
    return str(identity["run_manifest_sha256"])


def file_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"exists": False, "sha256": None, "mtime_ns": None, "size": None}
    if not path.is_file():
        return {"exists": True, "sha256": None, "mtime_ns": path.stat().st_mtime_ns, "size": None}
    content = path.read_bytes()
    stat = path.stat()
    return {
        "exists": True,
        "sha256": sha256_bytes(content),
        "mtime_ns": stat.st_mtime_ns,
        "size": stat.st_size,
    }


def content_identity(entry: dict[str, Any] | None) -> tuple[Any, Any]:
    """Content identity for dirty-snapshot change detection.

    - ``None`` means the path is absent from the dirty snapshot (clean / not present as dirt).
    - ``exists=False`` means the path is dirty as missing/deleted on disk.
    - ``exists=True`` pairs with the content SHA.
    """
    if entry is None:
        return ("clean_or_absent", None)
    if not entry.get("exists"):
        return ("missing", None)
    return ("present", entry.get("sha256"))


def file_content_changed(
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
) -> bool:
    """True when a path was created, deleted, or its content SHA changed.

    Ignores mtime-only, size-metadata-only, and Git status-letter drift.
    """
    return content_identity(before) != content_identity(after)


def content_files_view(snapshot: dict[str, Any]) -> dict[str, Any]:
    view: dict[str, Any] = {}
    for path, meta in (snapshot.get("files") or {}).items():
        kind, digest = content_identity(meta if isinstance(meta, dict) else None)
        view[path] = {"kind": kind, "sha256": digest}
    return view


def git_dirty_snapshot(workspace: Path) -> dict[str, Any]:
    try:
        result = subprocess.run(
            ["git", "status", "--porcelain=v1", "-z", "--untracked-files=all"],
            cwd=workspace,
            capture_output=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        return {"gitAvailable": False, "error": str(exc), "files": {}}

    records = result.stdout.decode("utf-8", errors="surrogateescape").split("\0")
    files: dict[str, Any] = {}
    index = 0
    while index < len(records):
        record = records[index]
        if not record:
            index += 1
            continue
        status = record[:2]
        path = record[3:]
        files[Path(path).as_posix()] = {"status": status, **file_state(workspace / path)}
        if "R" in status or "C" in status:
            index += 1
        index += 1
    return {"gitAvailable": True, "error": None, "files": files}


def snapshot_fingerprint(snapshot: dict[str, Any]) -> str:
    payload = json.dumps(content_files_view(snapshot), sort_keys=True, ensure_ascii=False).encode("utf-8")
    return sha256_bytes(payload)


def normalize_audit_path(path: str, workspace: Path) -> str:
    candidate = Path(path)
    if candidate.is_absolute():
        try:
            return candidate.resolve().relative_to(workspace.resolve()).as_posix()
        except ValueError:
            return str(candidate)
    return candidate.as_posix()


def audit_paths_outside_allowed(paths: list[str], allowed: list[str], workspace: Path | None) -> list[str]:
    outside: list[str] = []
    for path in paths:
        candidates = [path]
        if workspace is not None and not Path(path).is_absolute():
            candidates.append(str((workspace / path).resolve()))
        if not any(path_is_allowed(candidate, allowed) for candidate in candidates):
            outside.append(path)
    return sorted(set(outside))


def snapshot_allowed_paths(workspace: Path | None, allowed_paths: list[str]) -> dict[str, Any]:
    states: dict[str, Any] = {}
    for pattern in allowed_paths:
        kind = _pattern_kind(pattern)
        target_text = pattern[:-3].rstrip("\\/") if kind == "double_star_descendants" else pattern
        target = Path(target_text)
        if not target.is_absolute():
            if workspace is None:
                states[pattern] = {"exists": None, "error": "workspace not supplied"}
                continue
            target = workspace / target
        states[pattern] = {"patternKind": kind, **file_state(target)}
    return states


def _is_within_workspace(path: Path, workspace: Path | None) -> bool:
    if workspace is None:
        return False
    try:
        path.resolve().relative_to(workspace.resolve())
        return True
    except ValueError:
        return False


def snapshot_external_allowed_paths(
    workspace: Path | None,
    allowed_paths: list[str],
) -> dict[str, Any]:
    """Snapshot content identities for allowed paths outside the Git workspace.

    Git remains authoritative for paths inside ``workspace``. External paths are
    enumerated separately so their changes are observable without double counting.
    """
    files: dict[str, Any] = {}
    roots: dict[str, Any] = {}
    errors: list[str] = []

    for pattern in allowed_paths:
        kind = _pattern_kind(pattern)
        target_text = pattern[:-3].rstrip("\\/") if kind == "double_star_descendants" else pattern
        target = Path(target_text)
        if not target.is_absolute():
            if workspace is None:
                errors.append(f"{pattern}: workspace not supplied")
                continue
            target = workspace / target
        target = target.absolute()
        try:
            if target.is_symlink():
                errors.append(f"{target}: symlink is not allowed in external content audit")
                continue
        except OSError as exc:
            errors.append(f"{target}: {exc}")
            continue
        if _is_within_workspace(target, workspace):
            continue

        try:
            roots[pattern] = {
                "patternKind": kind,
                "target": str(target),
                "exists": target.exists(),
            }
            if kind != "double_star_descendants" or not target.is_dir():
                files[str(target)] = file_state(target)
                continue

            walk_errors: list[str] = []

            def on_walk_error(exc: OSError) -> None:
                walk_errors.append(str(exc))

            for current, directories, names in os.walk(
                target,
                topdown=True,
                onerror=on_walk_error,
                followlinks=False,
            ):
                for name in list(directories):
                    candidate = (Path(current) / name).absolute()
                    try:
                        if candidate.is_symlink():
                            errors.append(
                                f"{candidate}: symlink is not allowed in external content audit"
                            )
                            directories.remove(name)
                    except OSError as exc:
                        errors.append(f"{candidate}: {exc}")
                        directories.remove(name)
                for name in names:
                    candidate = (Path(current) / name).absolute()
                    try:
                        if candidate.is_symlink():
                            errors.append(
                                f"{candidate}: symlink is not allowed in external content audit"
                            )
                            continue
                        files[str(candidate)] = file_state(candidate)
                    except OSError as exc:
                        errors.append(f"{candidate}: {exc}")
            errors.extend(f"{target}: {message}" for message in walk_errors)
        except OSError as exc:
            errors.append(f"{target}: {exc}")

    return {
        "complete": not errors,
        "errors": errors,
        "roots": roots,
        "files": files,
    }


def _path_style(path: str) -> str:
    """Deterministic style selection for matching semantics."""
    if path.startswith("\\\\?\\") or path.startswith("//?/"):
        return "windows"
    if path.startswith("\\\\") or path.startswith("//"):
        return "windows"
    if _WIN_PATH.match(path):
        return "windows"
    if "\\" in path and "/" not in path:
        return "windows"
    return "posix"


def _strip_win_long_prefix(path: str) -> str:
    if path.startswith("\\\\?\\"):
        return path[4:]
    if path.startswith("//?/"):
        return path[4:]
    return path


def _split_raw_components(path: str, style: str) -> list[str]:
    path = _strip_win_long_prefix(path)
    if style == "windows":
        normalized = path.replace("/", "\\")
        # Keep drive as first component: "C:" + rest
        if _WIN_PATH.match(normalized):
            drive = normalized[:2]
            rest = normalized[2:]
            parts = [drive] + [p for p in rest.split("\\") if p not in ("", ".")]
            return parts
        if normalized.startswith("\\\\"):
            # UNC: \\server\share\...
            body = normalized.lstrip("\\")
            parts = [p for p in body.split("\\") if p not in ("", ".")]
            return ["UNC"] + parts
        return [p for p in normalized.split("\\") if p not in ("", ".")]
    # POSIX
    if path.startswith("/"):
        parts = [p for p in path.split("/") if p not in ("", ".")]
        return [""] + parts  # "" marks absolute root
    return [p for p in path.split("/") if p not in ("", ".")]


def _normalize_components(parts: list[str]) -> list[str] | None:
    """Resolve '.' already removed; reject paths whose '..' escapes the start."""
    out: list[str] = []
    for part in parts:
        if part == "..":
            if not out:
                return None
            # Never pop the absolute marker / drive / UNC anchor alone into escape
            if len(out) == 1 and (out[0] == "" or _WIN_DRIVE.match(out[0]) or out[0] == "UNC"):
                return None
            out.pop()
            continue
        out.append(part)
    return out


def _components(path: str, style: str | None = None) -> list[str] | None:
    chosen = style or _path_style(path)
    return _normalize_components(_split_raw_components(path, chosen))


def _eq_component(a: str, b: str, *, casefold: bool) -> bool:
    if casefold:
        return a.casefold() == b.casefold()
    return a == b


def _is_descendant(path_parts: list[str], root_parts: list[str], *, casefold: bool) -> bool:
    if len(path_parts) <= len(root_parts):
        return False
    for index, root_part in enumerate(root_parts):
        if not _eq_component(path_parts[index], root_part, casefold=casefold):
            return False
    return True


def _pattern_kind(pattern: str) -> str:
    """Return exact | double_star_descendants | unsupported."""
    style = _path_style(pattern)
    sep = "\\" if style == "windows" else "/"
    normalized = pattern.replace("/", "\\") if style == "windows" else pattern
    if normalized.endswith(sep + "**") or normalized.endswith("/**") or pattern.endswith("/**") or (
        style == "windows" and (normalized.endswith("\\**") or pattern.endswith("\\**"))
    ):
        # Ensure the only wildcard is the trailing /**
        root = pattern[:-3] if pattern.endswith("**") else pattern
        root = root.rstrip("\\/") 
        # After stripping trailing **, remaining wildcards are unsupported.
        if _UNSUPPORTED_WILDCARD.search(root):
            return "unsupported"
        return "double_star_descendants"
    if _UNSUPPORTED_WILDCARD.search(pattern):
        return "unsupported"
    return "exact"


def path_is_allowed(changed_path: str, allowed_paths: list[str]) -> bool:
    """True when changed_path is authorized by an exact entry or a trailing /** root."""
    for pattern in allowed_paths:
        kind = _pattern_kind(pattern)
        if kind == "unsupported":
            continue  # fail-closed for this pattern
        style = _path_style(pattern)
        if _path_style(changed_path) != style:
            continue
        casefold = style == "windows"
        changed_parts = _components(changed_path, style)
        if changed_parts is None:
            continue  # traversal escape in changed path => not allowed by this pattern
        if kind == "exact":
            pattern_parts = _components(pattern, style)
            if pattern_parts is None:
                continue
            if len(changed_parts) != len(pattern_parts):
                continue
            if all(
                _eq_component(changed_parts[i], pattern_parts[i], casefold=casefold)
                for i in range(len(pattern_parts))
            ):
                return True
            continue
        # double_star_descendants
        root = pattern[:-3].rstrip("\\/") if pattern.endswith("**") else pattern
        root_parts = _components(root, style)
        if root_parts is None:
            continue
        if _is_descendant(changed_parts, root_parts, casefold=casefold):
            return True
    return False


def paths_outside_allowed(changed_files: list[str], allowed_paths: list[str]) -> list[str]:
    """Return sorted changed paths not covered by any allowed exact/** pattern."""
    return sorted({path for path in changed_files if not path_is_allowed(path, allowed_paths)})


def artifact_path_is_allowed(path: str, allowed_paths: list[str]) -> bool:
    if path_is_allowed(path, allowed_paths):
        return True
    return any(
        _pattern_kind(pattern) == "double_star_descendants"
        and path_is_allowed(path + ("\\.__capsule_probe" if _path_style(path) == "windows" else "/.__capsule_probe"), [pattern])
        for pattern in allowed_paths
    )


def resolve_artifact_bindings(contract: dict[str, Any], workspace: Path | None = None) -> dict[str, str]:
    artifacts = contract.get("artifacts") or {}
    if not artifacts:
        return {}
    if contract.get("status") != "approved":
        raise ValueError("artifact bindings require an approved baseline")
    baseline = contract.get("baseline")
    allowed = list(contract.get("allowed_paths", []))
    bindings: dict[str, str] = {}
    for name, spec in artifacts.items():
        if not isinstance(spec, dict) or not isinstance(spec.get("value"), str) or not isinstance(spec.get("env"), str):
            raise ValueError(f"invalid artifact binding: {name}")
        value = spec["value"].replace("{baseline}", str(baseline))
        if re.search(r"\{[^{}]+\}", value):
            raise ValueError(f"unsupported artifact token: {name}")
        kind = spec.get("kind", "path")
        if kind not in {"path", "value"}:
            raise ValueError(f"invalid artifact kind: {name}")
        if kind == "path":
            candidate = Path(value)
            if not candidate.is_absolute() and not _WIN_PATH.match(value):
                if workspace is None:
                    raise ValueError(f"relative artifact path requires workspace: {value}")
                candidate = (workspace / candidate).resolve()
                value = str(candidate)
            if not artifact_path_is_allowed(value, allowed):
                raise ValueError(f"artifact path outside allowed_paths: {value}")
        bindings[clean_text(spec["env"], "artifact env")] = clean_text(value, "artifact value")
    return dict(sorted(bindings.items()))


def precheck_capsule(capsule_dir: Path, workspace: Path) -> dict[str, Any]:
    contract = yaml.safe_load((capsule_dir / "contract.yaml").read_text(encoding="utf-8"))
    if not isinstance(contract, dict):
        raise ValueError("contract.yaml must be a mapping")
    checks: list[dict[str, Any]] = []
    for spec in contract.get("preconditions", []):
        check = {"id": spec.get("id"), "type": spec.get("type"), "status": "fail"}
        try:
            if spec.get("type") != "json_equals":
                raise ValueError("unsupported precondition type")
            source = Path(spec["path"])
            source = source if source.is_absolute() else workspace / source
            actual = json.loads(source.read_text(encoding="utf-8"))
            check["status"] = "pass" if mapping_contains(actual, spec.get("expected")) else "fail"
            if check["status"] == "fail":
                check["message"] = "JSON value does not match expected subset"
        except (OSError, UnicodeError, json.JSONDecodeError, KeyError, ValueError) as exc:
            check["message"] = str(exc)
        checks.append(check)
    return {"status": "pass" if all(item["status"] == "pass" for item in checks) else "fail", "checks": checks}


def init_run(capsule_dir: Path, run_id: str, agent: str, workspace: Path | None = None) -> Path:
    contract_path = capsule_dir / "contract.yaml"
    task_path = capsule_dir / "TASK.md"
    if not contract_path.is_file() or not task_path.is_file():
        raise ValueError("capsule requires TASK.md and contract.yaml")
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    if not isinstance(contract, dict):
        raise ValueError("contract.yaml must be a mapping")

    workspace = workspace.resolve() if workspace else None
    if contract.get("preconditions"):
        if workspace is None:
            raise ValueError("preconditions require workspace")
        precheck = precheck_capsule(capsule_dir, workspace)
        if precheck["status"] != "pass":
            raise ValueError(f"precondition failed: {precheck['checks']}")
    artifact_bindings = resolve_artifact_bindings(contract, workspace)
    run_dir = capsule_dir / "runs" / clean_text(run_id, "run_id")
    run_dir.mkdir(parents=True, exist_ok=False)
    recorded_at = now()
    identity = harness_identity()
    audit_mode = contract.get("change_audit", "legacy_manual")
    initial_snapshot = git_dirty_snapshot(workspace) if workspace else {
        "gitAvailable": False,
        "error": "workspace not supplied",
        "files": {},
    }
    data = {
        "run_id": run_id,
        "agent": clean_text(agent, "agent"),
        "task_id": contract.get("id"),
        "baseline": contract.get("baseline"),
        "baseline_status": contract.get("status"),
        "baseline_identity_sha256": baseline_identity(capsule_dir),
        "status": "running",
        "started_at": recorded_at,
        "finished_at": None,
        "contract_snapshot": {
            "required_inputs": contract.get("required_inputs", []),
            "acceptance": contract.get("acceptance", []),
            "allowed_paths": contract.get("allowed_paths", []),
            "execution_evidence": contract.get("execution_evidence", "legacy_external"),
            "change_audit": audit_mode,
        },
        "inputs_read": [
            {"ref": "TASK.md", "reason": "mandatory entry", "recorded_at": recorded_at},
            {"ref": "contract.yaml", "reason": "mandatory contract", "recorded_at": recorded_at},
        ],
        "commands": [],
        "receipt_annotations": [],
        "inspections": [],
        "observations": [],
        "evidence_conflicts": [],
        "completion_gate_findings": [],
        "issues": [],
        "changed_files": None,
        "workspace": str(workspace) if workspace else None,
        "harness_identity": identity,
        "artifact_bindings": artifact_bindings,
        "change_audit": {
            "mode": audit_mode,
            "preexistingDirty": sorted(initial_snapshot["files"]),
            "initialSnapshot": initial_snapshot,
            "allowedPathBaseline": snapshot_allowed_paths(workspace, list(contract.get("allowed_paths", []))),
            "externalAllowedPathBaseline": snapshot_external_allowed_paths(
                workspace, list(contract.get("allowed_paths", []))
            ),
            "externalAllowedPathFinal": None,
            "workspaceChangedDuringRun": None,
            "externalAllowedChangedDuringRun": None,
            "externalAuditIncomplete": False,
            "externalAuditErrors": [],
            "finalSnapshot": None,
            "changedDuringRun": None,
            "manualMismatch": False,
            "outsideAllowedPaths": [],
            "changeAuditIncomplete": audit_mode == "workspace_git_v1" and not initial_snapshot["gitAvailable"],
        },
        "notes": {"work": [], "unverified": [], "execution_context": []},
    }
    save_manifest(run_dir, data)
    render_report(run_dir, data)
    return run_dir


def record_read(run_dir: Path, ref: str, reason: str) -> None:
    data = load_manifest(run_dir)
    ref = clean_text(ref, "ref")
    if not any(item["ref"] == ref for item in data["inputs_read"]):
        data["inputs_read"].append(
            {"ref": ref, "reason": clean_text(reason, "reason"), "recorded_at": now()}
        )
    save_manifest(run_dir, data)


def record_command(
    run_dir: Path,
    command: str,
    exit_code: int,
    acceptance_id: str | None = None,
    workdir: str | None = None,
    argv: list[str] | None = None,
    explanation: str | None = None,
) -> None:
    data = load_manifest(run_dir)
    receipt_id = f"cmd-{len(data.get('commands', [])) + 1:03d}"
    data["commands"].append(
        {
            "receipt_id": receipt_id,
            "command": clean_text(command, "command"),
            "workdir": clean_text(workdir, "workdir") if workdir else None,
            "argv": [clean_text(item, "argv") for item in argv] if argv else None,
            "exit_code": exit_code,
            "acceptance_id": acceptance_id,
            "explanation": clean_text(explanation, "explanation") if explanation else None,
            "provenance": "external_receipt",
            "phase": None,
            "recorded_at": now(),
            "harness_identity_sha256": identity_digest(data["harness_identity"]),
        }
    )
    save_manifest(run_dir, data)


def record_inspection(
    run_dir: Path,
    acceptance_id: str,
    result: str,
    data_payload: dict[str, Any] | None = None,
) -> None:
    data = load_manifest(run_dir)
    data["inspections"].append(
        {
            "acceptance_id": acceptance_id,
            "result": clean_text(result, "inspection result"),
            "data": data_payload,
            "recorded_at": now(),
            "harness_identity_sha256": identity_digest(data["harness_identity"]),
        }
    )
    save_manifest(run_dir, data)


def record_inspection_input(
    run_dir: Path,
    acceptance_id: str,
    result: str,
    *,
    data_json: str | None = None,
    data_file: Path | None = None,
    data_stdin: bytes | None = None,
) -> None:
    supplied = sum(value is not None for value in (data_json, data_file, data_stdin))
    if supplied != 1:
        raise ValueError("exactly one inspection data source is required")
    if data_file is not None:
        raw = data_file.read_bytes()
        mode = "file"
    elif data_stdin is not None:
        raw = data_stdin
        mode = "stdin"
    else:
        raw = data_json.encode("utf-8")
        mode = "inline"
    payload = json.loads(raw.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("inspection input must be a JSON object")
    data = load_manifest(run_dir)
    data["inspections"].append({
        "acceptance_id": acceptance_id,
        "result": clean_text(result, "inspection result"),
        "data": payload,
        "data_input_mode": mode,
        "data_sha256": sha256_bytes(raw),
        "recorded_at": now(),
        "harness_identity_sha256": identity_digest(data["harness_identity"]),
    })
    save_manifest(run_dir, data)


def record_changed_files(run_dir: Path, paths: list[str]) -> None:
    data = load_manifest(run_dir)
    data["changed_files"] = [clean_text(path, "changed path") for path in paths]
    save_manifest(run_dir, data)


def finalize_change_audit(run_dir: Path) -> None:
    data = load_manifest(run_dir)
    audit = data.get("change_audit", {})
    if audit.get("mode") != "workspace_git_v1":
        return
    workspace_text = data.get("workspace")
    if not workspace_text:
        audit["changeAuditIncomplete"] = True
        audit["error"] = "workspace not supplied"
        save_manifest(run_dir, data)
        return

    workspace = Path(workspace_text)
    final_snapshot = git_dirty_snapshot(workspace)
    audit["finalSnapshot"] = final_snapshot
    if not final_snapshot.get("gitAvailable"):
        audit["changeAuditIncomplete"] = True
        audit["error"] = final_snapshot.get("error")
        save_manifest(run_dir, data)
        return

    initial_files = audit.get("initialSnapshot", {}).get("files", {})
    final_files = final_snapshot.get("files", {})
    workspace_changed = sorted(
        path
        for path in set(initial_files) | set(final_files)
        if file_content_changed(initial_files.get(path), final_files.get(path))
    )
    allowed_paths = list(data.get("contract_snapshot", {}).get("allowed_paths", []))
    external_final = snapshot_external_allowed_paths(workspace, allowed_paths)
    audit["externalAllowedPathFinal"] = external_final
    external_initial = audit.get("externalAllowedPathBaseline") or {
        "complete": False,
        "errors": ["external allowed-path baseline missing"],
        "files": {},
    }
    external_initial_files = external_initial.get("files") or {}
    external_final_files = external_final.get("files") or {}
    external_changed = sorted(
        path
        for path in set(external_initial_files) | set(external_final_files)
        if file_content_changed(external_initial_files.get(path), external_final_files.get(path))
    )
    external_errors = list(external_initial.get("errors") or []) + list(external_final.get("errors") or [])
    audit["workspaceChangedDuringRun"] = workspace_changed
    audit["externalAllowedChangedDuringRun"] = external_changed
    audit["externalAuditErrors"] = external_errors
    audit["externalAuditIncomplete"] = not (
        external_initial.get("complete") and external_final.get("complete")
    )
    changed = sorted(set(workspace_changed) | set(external_changed))
    audit["changedDuringRun"] = changed
    audit["changeAuditIncomplete"] = audit["externalAuditIncomplete"]
    audit["outsideAllowedPaths"] = audit_paths_outside_allowed(
        changed,
        allowed_paths,
        workspace,
    )
    if data.get("changed_files") is not None:
        manual = sorted(normalize_audit_path(path, workspace) for path in data["changed_files"])
        audit["manualMismatch"] = manual != changed
    save_manifest(run_dir, data)


def execute_command(
    run_dir: Path,
    acceptance_id: str,
    workdir: Path,
    argv: list[str],
    phase: str | None = None,
    explanation: str | None = None,
) -> int:
    if not argv:
        raise ValueError("exec argv cannot be empty")
    data = load_manifest(run_dir)
    started_at = now()
    # Fingerprints always use the manifest workspace root — never infer from argv workdir.
    workspace_text = data.get("workspace")
    if workspace_text:
        fingerprint_root = Path(workspace_text)
        before = git_dirty_snapshot(fingerprint_root)
    else:
        before = {
            "gitAvailable": False,
            "error": "workspace not supplied",
            "files": {},
        }
    try:
        command_env = os.environ.copy()
        command_env.update(data.get("artifact_bindings", {}))
        result = subprocess.run(argv, cwd=workdir, capture_output=True, shell=False, env=command_env)
        stdout = result.stdout
        stderr = result.stderr
        return_code = result.returncode
    except OSError as exc:
        stdout = b""
        stderr = f"{argv[0]}: {exc}".encode("utf-8", errors="backslashreplace")
        return_code = 127
    finished_at = now()
    if workspace_text:
        after = git_dirty_snapshot(Path(workspace_text))
    else:
        after = {
            "gitAvailable": False,
            "error": "workspace not supplied",
            "files": {},
        }

    receipts_dir = run_dir / "receipts"
    receipts_dir.mkdir(exist_ok=True)
    receipt_index = len(data.get("commands", [])) + 1
    stem = f"{receipt_index:03d}-{acceptance_id}-{phase or 'run'}"
    stdout_ref = Path("receipts") / f"{stem}.stdout.txt"
    stderr_ref = Path("receipts") / f"{stem}.stderr.txt"
    (run_dir / stdout_ref).write_bytes(stdout)
    (run_dir / stderr_ref).write_bytes(stderr)
    receipt: dict[str, Any] = {
        "receipt_id": f"cmd-{receipt_index:03d}",
        "command": subprocess.list2cmdline(argv),
        "workdir": str(workdir.resolve()),
        "argv": argv,
        "exit_code": return_code,
        "acceptance_id": acceptance_id,
        "explanation": explanation,
        "provenance": "harness_exec",
        "phase": phase,
        "started_at": started_at,
        "finished_at": finished_at,
        "stdout_ref": stdout_ref.as_posix(),
        "stderr_ref": stderr_ref.as_posix(),
        "stdout_sha256": sha256_bytes(stdout),
        "stderr_sha256": sha256_bytes(stderr),
        "recorded_at": finished_at,
        "harness_identity_sha256": identity_digest(data["harness_identity"]),
        "injected_artifacts": dict(data.get("artifact_bindings", {})),
    }
    if workspace_text:
        # Valid fingerprints are 64-char content SHA digests of the manifest workspace.
        receipt["workspace_state_before"] = snapshot_fingerprint(before)
        receipt["workspace_state_after"] = snapshot_fingerprint(after)
    else:
        # Explicit incomplete: never emit a lookalike empty-state SHA.
        receipt["workspace_state_before"] = None
        receipt["workspace_state_after"] = None
        receipt["workspace_state_error"] = "workspace not supplied"
    data["commands"].append(receipt)
    save_manifest(run_dir, data)
    return return_code


def recompute_evidence_conflicts(data: dict[str, Any]) -> None:
    conflicts: list[dict[str, str]] = []
    for observation in data.get("observations", []):
        receipts = [
            item for item in data.get("commands", [])
            if item.get("acceptance_id") == observation.get("acceptance_id")
        ]
        if not receipts:
            continue
        latest = receipts[-1]
        if observation.get("outcome") == "pass" and latest.get("exit_code") != 0:
            conflicts.append(
                {
                    "acceptance_id": observation["acceptance_id"],
                    "message": f"agent observation says pass but receipt exit {latest.get('exit_code')}",
                }
            )
    data["evidence_conflicts"] = conflicts


def record_observation(run_dir: Path, acceptance_id: str, outcome: str, text: str) -> None:
    if outcome not in {"pass", "fail", "unknown"}:
        raise ValueError("observation outcome must be pass, fail, or unknown")
    data = load_manifest(run_dir)
    data["observations"].append(
        {
            "acceptance_id": acceptance_id,
            "outcome": outcome,
            "text": clean_text(text, "observation"),
            "recorded_at": now(),
        }
    )
    recompute_evidence_conflicts(data)
    save_manifest(run_dir, data)


def record_issue(
    run_dir: Path,
    issue_type: str,
    field: str,
    requested_value: str,
    reason: str,
) -> None:
    if issue_type not in {"baseline_change_required", "external_blocked", "execution_incomplete"}:
        raise ValueError(f"invalid issue type: {issue_type}")
    if issue_type == "baseline_change_required" and field not in BASELINE_FIELDS:
        raise ValueError(f"baseline change field must be one of {sorted(BASELINE_FIELDS)}")
    data = load_manifest(run_dir)
    data["issues"].append(
        {
            "type": issue_type,
            "field": field,
            "requested_value": clean_text(requested_value, "requested_value"),
            "reason": clean_text(reason, "reason"),
            "recorded_at": now(),
        }
    )
    save_manifest(run_dir, data)


def record_note(run_dir: Path, kind: str, text: str) -> None:
    if kind not in {"work", "unverified", "execution_context"}:
        raise ValueError("note kind must be work, unverified, or execution_context")
    data = load_manifest(run_dir)
    data.setdefault("notes", {}).setdefault(kind, []).append(clean_text(text, "note"))
    save_manifest(run_dir, data)


def explain_command(run_dir: Path, receipt_id: str, text: str) -> None:
    data = load_manifest(run_dir)
    receipt = next(
        (item for item in data.get("commands", []) if item.get("receipt_id") == receipt_id),
        None,
    )
    if receipt is None:
        raise ValueError(f"command receipt not found: {receipt_id}")
    data.setdefault("receipt_annotations", []).append({
        "receipt_id": receipt_id,
        "text": clean_text(text, "command explanation"),
        "recorded_at": now(),
    })
    save_manifest(run_dir, data)


def receipt_explanation(data: dict[str, Any], receipt: dict[str, Any]) -> str | None:
    if receipt.get("explanation"):
        return receipt["explanation"]
    annotations = [
        item.get("text") for item in data.get("receipt_annotations", [])
        if item.get("receipt_id") == receipt.get("receipt_id")
    ]
    return annotations[-1] if annotations else None


def receipt_output(run_dir: Path, receipt: dict[str, Any]) -> str:
    chunks: list[str] = []
    for key in ("stdout_ref", "stderr_ref"):
        ref = receipt.get(key)
        if ref and (run_dir / ref).is_file():
            chunks.append((run_dir / ref).read_bytes().decode("utf-8", errors="replace"))
    return "\n".join(chunks)


def select_red_green_receipts(
    receipts: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    indexed = list(enumerate(receipts))
    greens = [
        (index, item) for index, item in indexed
        if item.get("phase") == "green"
    ]
    if not greens:
        return None, None
    green_index, green = max(
        greens,
        key=lambda pair: (
            pair[1].get("started_at", pair[1].get("recorded_at", "")),
            pair[0],
        ),
    )
    green_start = green.get("started_at", green.get("recorded_at", ""))
    reds = [
        (index, item) for index, item in indexed
        if item.get("phase") == "red"
        and index < green_index
        and item.get("finished_at", item.get("recorded_at", "")) <= green_start
    ]
    if not reds:
        return None, green
    _, red = max(
        reds,
        key=lambda pair: (
            pair[1].get("finished_at", pair[1].get("recorded_at", "")),
            pair[0],
        ),
    )
    return red, green


def receipt_output_hash_errors(run_dir: Path, receipt: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for stream in ("stdout", "stderr"):
        ref = receipt.get(f"{stream}_ref")
        expected = receipt.get(f"{stream}_sha256")
        if not ref or not expected:
            continue
        path = run_dir / ref
        actual = sha256_bytes(path.read_bytes()) if path.is_file() else None
        if actual != expected:
            errors.append(f"receipt output hash mismatch: {receipt.get('receipt_id')} {stream}")
    return errors


def receipt_json(run_dir: Path, receipt: dict[str, Any]) -> dict[str, Any] | None:
    ref = receipt.get("stdout_ref")
    if not ref or not (run_dir / ref).is_file():
        return None
    if receipt_output_hash_errors(run_dir, receipt):
        return None
    try:
        value = json.loads((run_dir / ref).read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeError):
        return None
    return value if isinstance(value, dict) else None


def mapping_contains(actual: Any, expected: Any) -> bool:
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            key in actual and mapping_contains(actual[key], value)
            for key, value in expected.items()
        )
    return actual == expected


def completion_errors(data: dict[str, Any], run_dir: Path | None = None) -> list[str]:
    errors: list[str] = []
    snapshot = data.get("contract_snapshot", {})
    read_refs = {normalize_ref(item["ref"]) for item in data.get("inputs_read", [])}
    for item in snapshot.get("required_inputs", []):
        ref = input_ref(item)
        if normalize_ref(ref) not in read_refs:
            errors.append(f"required input not read: {ref}")

    evidence_mode = snapshot.get("execution_evidence", "legacy_external")
    inspections_by_id = {
        item.get("acceptance_id"): item for item in data.get("inspections", [])
    }
    for check in snapshot.get("acceptance", []):
        check_id = check.get("id")
        check_type = check.get("type", "command" if "run" in check else "inspect")
        receipts = [
            item for item in data.get("commands", [])
            if item.get("acceptance_id") == check_id
        ]
        if evidence_mode == "harness_v1":
            receipts = [item for item in receipts if item.get("provenance") == "harness_exec"]

        if check_type == "red_green":
            red, green = select_red_green_receipts(receipts)
            if not red:
                errors.append(f"red receipt missing: {check_id}")
                continue
            if not green:
                errors.append(f"green receipt missing: {check_id}")
                continue
            if red.get("exit_code") == 0:
                errors.append(f"red receipt unexpectedly passed: {check_id}")
            if green.get("exit_code") != check.get("green", {}).get("expectedExit", 0):
                errors.append(f"green receipt failed: {check_id}")
            if red.get("finished_at", red.get("recorded_at", "")) > green.get("started_at", green.get("recorded_at", "")):
                errors.append(f"red receipt must precede green: {check_id}")
            red_incomplete = bool(red.get("workspace_state_error")) or red.get("workspace_state_after") is None
            green_incomplete = bool(green.get("workspace_state_error")) or green.get("workspace_state_before") is None
            if red_incomplete or green_incomplete:
                errors.append(f"workspace fingerprint incomplete: {check_id}")
            elif red.get("workspace_state_after") == green.get("workspace_state_before"):
                errors.append(f"no workspace state change between red and green: {check_id}")
            if run_dir is not None:
                output = receipt_output(run_dir, red)
                for pattern in check.get("red", {}).get("requiredFailurePatterns", []):
                    if pattern not in output:
                        errors.append(f"red failure pattern missing for {check_id}: {pattern}")
        elif check_type == "projection":
            receipt = inspections_by_id.get(check_id)
            payload = (receipt or {}).get("data", {})
            if evidence_mode == "harness_v1":
                command_receipt = receipts[-1] if receipts else None
                payload = receipt_json(run_dir, command_receipt) if run_dir and command_receipt else None
                receipt = command_receipt
            observed = set((payload or {}).get("observed", []))
            missing = sorted(set(check.get("mustInclude", [])) - observed)
            forbidden = sorted(set(check.get("mustExclude", [])) & observed)
            if not receipt:
                errors.append(f"projection receipt missing: {check_id}")
            if missing:
                errors.append(f"projection required values missing for {check_id}: {', '.join(missing)}")
            if forbidden:
                errors.append(f"projection excluded values present for {check_id}: {', '.join(forbidden)}")
        elif check_type == "state_transition":
            receipt = inspections_by_id.get(check_id)
            payload = (receipt or {}).get("data", {})
            if evidence_mode == "harness_v1":
                command_receipt = receipts[-1] if receipts else None
                payload = receipt_json(run_dir, command_receipt) if run_dir and command_receipt else None
                receipt = command_receipt
            if not receipt:
                errors.append(f"state transition receipt missing: {check_id}")
            elif not (
                isinstance(payload, dict)
                and mapping_contains(payload.get("before"), check.get("before"))
                and mapping_contains(payload.get("after"), check.get("after"))
                and payload.get("action") == check.get("action")
            ):
                errors.append(f"state transition mismatch: {check_id}")
        elif check_type == "command" or "run" in check:
            receipt = receipts[-1] if receipts else None
            if not receipt:
                prefix = "authoritative harness" if evidence_mode == "harness_v1" else "acceptance"
                errors.append(f"{prefix} receipt missing: {check_id}")
            elif receipt.get("exit_code") != 0:
                errors.append(f"acceptance failed: {check_id}")
            elif check.get("run") and receipt.get("command") != check.get("run"):
                errors.append(f"acceptance command mismatch: {check_id}")
        elif check_type == "inspect" and check_id not in inspections_by_id:
            errors.append(f"inspection receipt missing: {check_id}")

    failed = [
        item for item in data.get("commands", [])
        if item.get("exit_code") != 0
        and item.get("phase") != "red"
        and not receipt_explanation(data, item)
    ]
    if failed:
        errors.append(
            "unexplained failed command receipt: "
            + ", ".join(str(item.get("receipt_id", "?")) for item in failed)
        )
    if data.get("evidence_conflicts"):
        errors.append("evidence conflict between agent observation and receipt")
    if run_dir is not None:
        for receipt in data.get("commands", []):
            errors.extend(receipt_output_hash_errors(run_dir, receipt))

    audit_mode = snapshot.get("change_audit", "legacy_manual")
    if audit_mode == "workspace_git_v1":
        audit = data.get("change_audit", {})
        if audit.get("changeAuditIncomplete") or audit.get("changedDuringRun") is None:
            errors.append("automatic change audit incomplete")
        if audit.get("manualMismatch"):
            errors.append("manual changed-file declaration differs from automatic audit")
        workspace = Path(data["workspace"]) if data.get("workspace") else None
        outside = audit_paths_outside_allowed(
            list(audit.get("changedDuringRun") or []),
            list(snapshot.get("allowed_paths", [])),
            workspace,
        )
        if outside:
            errors.append(f"changed files outside allowed_paths: {', '.join(outside)}")
    elif data.get("changed_files") is None:
        errors.append("changed-file audit missing")
    else:
        outside = paths_outside_allowed(
            list(data["changed_files"]),
            list(snapshot.get("allowed_paths", [])),
        )
        if outside:
            errors.append(f"changed files outside allowed_paths: {', '.join(outside)}")
    return errors


def validate_finish(data: dict[str, Any], status: str, run_dir: Path | None = None) -> None:
    if status not in STATUSES:
        raise ValueError(f"invalid status: {status}")
    if data.get("baseline_status") == "draft" and status in COMPLETION_STATUSES:
        raise ValueError("draft baseline cannot finish with a completion status")

    issue_types = {item["type"] for item in data.get("issues", [])}
    if "baseline_change_required" in issue_types and status != "baseline_change_required":
        raise ValueError("baseline_change_required issue requires matching final status")
    if status == "baseline_change_required" and "baseline_change_required" not in issue_types:
        raise ValueError("baseline_change_required status requires a structured issue")
    if status == "blocked" and "external_blocked" not in issue_types:
        raise ValueError("blocked status requires an external_blocked issue")
    if status == "partial" and "execution_incomplete" not in issue_types:
        raise ValueError("partial status requires an execution_incomplete issue")
    if status in COMPLETION_STATUSES:
        errors = completion_errors(data, run_dir)
        if errors:
            raise ValueError("; ".join(errors))


def render_report(run_dir: Path, data: dict[str, Any]) -> None:
    def bullets(items: list[str], empty: str = "None recorded.") -> list[str]:
        return [f"- {item}" for item in items] or [f"- {empty}"]

    reads = [f"`{item['ref']}`: {item['reason']}" for item in data.get("inputs_read", [])]
    commands = [
        f"`{item.get('receipt_id', 'legacy')}` `{item['command']}` -> exit {item['exit_code']} [{item.get('provenance', 'legacy')}]"
        + (f" (`{item['acceptance_id']}`)" if item.get("acceptance_id") else "")
        + (f"; explanation: {receipt_explanation(data, item)}" if receipt_explanation(data, item) else "")
        for item in data.get("commands", [])
    ]
    issues = [
        f"{item['type']} on `{item['field']}` requesting `{item['requested_value']}`: {item['reason']}"
        for item in data.get("issues", [])
    ]
    audit = data.get("change_audit", {})
    changed = audit.get("changedDuringRun") if audit.get("mode") == "workspace_git_v1" else data.get("changed_files")
    changed_lines = [f"`{path}`" for path in changed] if changed is not None else []
    observations = [
        f"`{item['acceptance_id']}` says `{item['outcome']}`: {item['text']}"
        for item in data.get("observations", [])
    ]
    conflicts = [item["message"] for item in data.get("evidence_conflicts", [])]
    gate_findings = list(data.get("completion_gate_findings", []))
    lines = [
        "# Run Report",
        "",
        f"Run: `{data['run_id']}`  ",
        f"Baseline: `{data['task_id']}@{data['baseline']}`  ",
        f"Status: `{data['status']}`",
        "",
        "## Work Performed",
        "",
        *bullets(data.get("notes", {}).get("work", [])),
        "",
        "## Execution Context",
        "",
        *bullets(data.get("notes", {}).get("execution_context", [])),
        "",
        "## Context Read",
        "",
        *bullets(reads),
        "",
        "## Command Receipts",
        "",
        *bullets(commands),
        "",
        "## Agent Observations",
        "",
        *bullets(observations),
        "",
        "## Evidence Conflicts",
        "",
        *bullets(conflicts),
        "",
        "## Completion Gate Findings",
        "",
        *bullets(gate_findings),
        "",
        "## Changed Files",
        "",
        *bullets(changed_lines, "Audit not recorded."),
        f"- changeAuditIncomplete: `{str(audit.get('changeAuditIncomplete', False)).lower()}`",
        f"- preexistingDirty: `{len(audit.get('preexistingDirty', []))}`",
        f"- outsideAllowedPaths: `{json.dumps(audit.get('outsideAllowedPaths', []), ensure_ascii=False)}`",
        "",
        "## Unverified Scope",
        "",
        *bullets(data.get("notes", {}).get("unverified", [])),
        "",
        "## Issues And Baseline Changes",
        "",
        *bullets(issues),
        "",
    ]
    (run_dir / "report.md").write_text("\n".join(lines), encoding="utf-8")


def finish_run(run_dir: Path, status: str) -> None:
    finalize_change_audit(run_dir)
    data = load_manifest(run_dir)
    recompute_evidence_conflicts(data)
    data["completion_gate_findings"] = completion_errors(data, run_dir)
    save_manifest(run_dir, data)
    render_report(run_dir, data)
    validate_finish(data, status, run_dir)
    data["status"] = status
    data["finished_at"] = now()
    save_manifest(run_dir, data)
    render_report(run_dir, data)


def main() -> None:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command_name", required=True)

    init_parser = subparsers.add_parser("init")
    init_parser.add_argument("capsule_dir", type=Path)
    init_parser.add_argument("--run-id", required=True)
    init_parser.add_argument("--agent", required=True)
    init_parser.add_argument("--workspace", type=Path)

    precheck_parser = subparsers.add_parser("precheck")
    precheck_parser.add_argument("capsule_dir", type=Path)
    precheck_parser.add_argument("--workspace", required=True, type=Path)

    read_parser = subparsers.add_parser("read")
    read_parser.add_argument("run_dir", type=Path)
    read_parser.add_argument("--ref", required=True)
    read_parser.add_argument("--reason", required=True)

    command_parser = subparsers.add_parser("command")
    command_parser.add_argument("run_dir", type=Path)
    command_parser.add_argument("--command", required=True)
    command_parser.add_argument("--exit-code", required=True, type=int)
    command_parser.add_argument("--acceptance-id")
    command_parser.add_argument("--workdir")
    command_parser.add_argument("--argv-json")
    command_parser.add_argument("--explanation")

    inspect_parser = subparsers.add_parser("inspect")
    inspect_parser.add_argument("run_dir", type=Path)
    inspect_parser.add_argument("--acceptance-id", required=True)
    inspect_parser.add_argument("--result", required=True)
    inspect_data = inspect_parser.add_mutually_exclusive_group()
    inspect_data.add_argument("--data-json")
    inspect_data.add_argument("--data-file", type=Path)
    inspect_data.add_argument("--data-stdin", action="store_true")

    exec_parser = subparsers.add_parser("exec")
    exec_parser.add_argument("run_dir", type=Path)
    exec_parser.add_argument("--acceptance-id", required=True)
    exec_parser.add_argument("--workdir", required=True, type=Path)
    exec_parser.add_argument("--phase", choices=["red", "green"])
    exec_parser.add_argument("--explanation")
    exec_parser.add_argument("argv", nargs=argparse.REMAINDER)

    changes_parser = subparsers.add_parser("changes")
    changes_parser.add_argument("run_dir", type=Path)
    changes_parser.add_argument("--path", action="append", default=[])

    issue_parser = subparsers.add_parser("issue")
    issue_parser.add_argument("run_dir", type=Path)
    issue_parser.add_argument("--type", required=True)
    issue_parser.add_argument("--field", required=True)
    issue_parser.add_argument("--requested-value", required=True)
    issue_parser.add_argument("--reason", required=True)

    note_parser = subparsers.add_parser("note")
    note_parser.add_argument("run_dir", type=Path)
    note_parser.add_argument("--kind", required=True)
    note_parser.add_argument("--text", required=True)

    observe_parser = subparsers.add_parser("observe")
    observe_parser.add_argument("run_dir", type=Path)
    observe_parser.add_argument("--acceptance-id", required=True)
    observe_parser.add_argument("--outcome", required=True, choices=["pass", "fail", "unknown"])
    observe_parser.add_argument("--text", required=True)

    explain_parser = subparsers.add_parser("explain")
    explain_parser.add_argument("run_dir", type=Path)
    explain_parser.add_argument("--receipt-id", required=True)
    explain_parser.add_argument("--text", required=True)

    finish_parser = subparsers.add_parser("finish")
    finish_parser.add_argument("run_dir", type=Path)
    finish_parser.add_argument("--status", required=True)

    args = parser.parse_args()
    run_dir = getattr(args, "run_dir", None)
    if args.command_name == "init":
        print(init_run(
            args.capsule_dir.resolve(), args.run_id, args.agent,
            args.workspace.resolve() if args.workspace else None,
        ))
    elif args.command_name == "precheck":
        output = precheck_capsule(args.capsule_dir.resolve(), args.workspace.resolve())
        print(json.dumps(output, ensure_ascii=False, indent=2))
        raise SystemExit(1 if output["status"] == "fail" else 0)
    elif args.command_name == "read":
        record_read(run_dir.resolve(), args.ref, args.reason)
    elif args.command_name == "command":
        record_command(
            run_dir.resolve(), args.command, args.exit_code, args.acceptance_id,
            args.workdir, decode_argv(args.argv_json), args.explanation,
        )
    elif args.command_name == "inspect":
        if args.data_json is not None or args.data_file is not None or args.data_stdin:
            record_inspection_input(
                run_dir.resolve(), args.acceptance_id, args.result,
                data_json=args.data_json,
                data_file=args.data_file.resolve() if args.data_file else None,
                data_stdin=sys.stdin.buffer.read() if args.data_stdin else None,
            )
        else:
            record_inspection(run_dir.resolve(), args.acceptance_id, args.result)
    elif args.command_name == "exec":
        argv = args.argv[1:] if args.argv and args.argv[0] == "--" else args.argv
        raise SystemExit(execute_command(
            run_dir.resolve(), args.acceptance_id, args.workdir.resolve(), argv,
            args.phase, args.explanation,
        ))
    elif args.command_name == "changes":
        record_changed_files(run_dir.resolve(), args.path)
    elif args.command_name == "issue":
        record_issue(run_dir.resolve(), args.type, args.field, args.requested_value, args.reason)
    elif args.command_name == "note":
        record_note(run_dir.resolve(), args.kind, args.text)
    elif args.command_name == "observe":
        record_observation(run_dir.resolve(), args.acceptance_id, args.outcome, args.text)
    elif args.command_name == "explain":
        explain_command(run_dir.resolve(), args.receipt_id, args.text)
    else:
        finish_run(run_dir.resolve(), args.status)


if __name__ == "__main__":
    main()
