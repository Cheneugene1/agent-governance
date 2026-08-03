from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import unicodedata
from pathlib import Path
from typing import Any

import yaml


REQUIRED_FIELDS = {
    "id",
    "baseline",
    "status",
    "objective",
    "allowed_paths",
    "forbidden",
    "acceptance",
    "claim_limits",
    "authority",
    "required_inputs",
    "optional_inputs",
}
OPTIONAL_INPUT_FIELDS = {"ref", "read_when", "reason"}
TEXT_EXTENSIONS = {".md", ".yaml", ".yml", ".json"}
SEMANTIC_REVISION_FIELDS = {"acceptance", "authority", "forbidden"}
ARTIFACT_TOKEN = re.compile(r"\{([^{}]+)\}")
ENV_NAME = re.compile(r"^[A-Z_][A-Z0-9_]*$")


def issue(level: str, code: str, message: str, field: str | None = None) -> dict[str, str]:
    result = {"level": level, "code": code, "message": message}
    if field:
        result["field"] = field
    return result


def validate_acceptance_item(item: Any, index: int) -> list[dict[str, str]]:
    field = f"acceptance[{index}]"
    if not isinstance(item, dict) or not item.get("id"):
        return [issue("fail", "invalid_acceptance", "acceptance item needs id", field)]
    check_type = item.get("type", "command" if "run" in item else "inspect" if "inspect" in item else None)
    if check_type == "command":
        return [] if item.get("run") else [issue("fail", "invalid_acceptance", "command acceptance needs run", field)]
    if check_type == "inspect":
        return [] if item.get("inspect") else [issue("fail", "invalid_acceptance", "inspect acceptance needs inspect", field)]
    if check_type == "red_green":
        red = item.get("red")
        green = item.get("green")
        valid = (
            isinstance(red, dict)
            and red.get("expectedExit") == "nonzero"
            and isinstance(red.get("requiredFailurePatterns"), list)
            and bool(red["requiredFailurePatterns"])
            and isinstance(green, dict)
            and green.get("expectedExit") == 0
        )
        return [] if valid else [issue("fail", "invalid_red_green", "red_green needs nonzero red patterns and exit-0 green", field)]
    if check_type == "projection":
        valid = item.get("selectedPath") and isinstance(item.get("mustInclude"), list) and isinstance(item.get("mustExclude"), list)
        return [] if valid else [issue("fail", "invalid_projection", "projection needs selectedPath, mustInclude, and mustExclude", field)]
    if check_type == "state_transition":
        valid = isinstance(item.get("before"), dict) and item.get("action") and isinstance(item.get("after"), dict)
        return [] if valid else [issue("fail", "invalid_state_transition", "state_transition needs before, action, and after", field)]
    return [issue("fail", "invalid_acceptance_type", f"unsupported acceptance type: {check_type}", field)]


def validate(capsule_dir: Path) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    task_path = capsule_dir / "TASK.md"
    contract_path = capsule_dir / "contract.yaml"

    if not task_path.is_file():
        issues.append(issue("fail", "missing_task", "TASK.md is required", "TASK.md"))
    if not contract_path.is_file():
        issues.append(issue("fail", "missing_contract", "contract.yaml is required", "contract.yaml"))
        return result(issues)

    try:
        contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        issues.append(issue("fail", "invalid_yaml", str(exc), "contract.yaml"))
        return result(issues)

    if not isinstance(contract, dict):
        issues.append(issue("fail", "contract_not_mapping", "contract.yaml must be a mapping"))
        return result(issues)

    for field in sorted(REQUIRED_FIELDS - set(contract)):
        issues.append(issue("fail", "missing_field", f"Missing required field: {field}", field))

    if contract.get("status") not in {"draft", "approved"}:
        issues.append(issue("fail", "invalid_status", "status must be draft or approved", "status"))

    acceptance = contract.get("acceptance")
    if not isinstance(acceptance, list) or not acceptance:
        issues.append(issue("fail", "missing_acceptance", "acceptance must contain at least one check", "acceptance"))
    else:
        for index, item in enumerate(acceptance):
            issues.extend(validate_acceptance_item(item, index))

    if contract.get("execution_evidence", "legacy_external") not in {"legacy_external", "harness_v1"}:
        issues.append(issue("fail", "invalid_execution_evidence", "execution_evidence must be legacy_external or harness_v1", "execution_evidence"))
    if contract.get("change_audit", "legacy_manual") not in {"legacy_manual", "workspace_git_v1"}:
        issues.append(issue("fail", "invalid_change_audit", "change_audit must be legacy_manual or workspace_git_v1", "change_audit"))

    preconditions = contract.get("preconditions", [])
    if not isinstance(preconditions, list):
        issues.append(issue("fail", "invalid_precondition", "preconditions must be a list", "preconditions"))
    else:
        for index, item in enumerate(preconditions):
            valid = (
                isinstance(item, dict)
                and item.get("id")
                and item.get("type") == "json_equals"
                and isinstance(item.get("path"), str)
                and isinstance(item.get("expected"), dict)
            )
            if not valid:
                issues.append(issue("fail", "invalid_precondition", "precondition must be a json_equals check with id, path, and expected object", f"preconditions[{index}]"))

    artifacts = contract.get("artifacts", {})
    if not isinstance(artifacts, dict):
        issues.append(issue("fail", "invalid_artifacts", "artifacts must be a mapping", "artifacts"))
    else:
        for name, item in artifacts.items():
            field = f"artifacts.{name}"
            valid = (
                isinstance(item, dict)
                and isinstance(item.get("value"), str)
                and isinstance(item.get("env"), str)
                and ENV_NAME.fullmatch(item["env"])
                and item.get("kind", "path") in {"path", "value"}
            )
            if not valid:
                issues.append(issue("fail", "invalid_artifact", "artifact needs string value and uppercase env name", field))
                continue
            unsafe = sorted(set(ARTIFACT_TOKEN.findall(item["value"])) - {"baseline"})
            if unsafe:
                issues.append(issue("fail", "unsafe_artifact_token", f"unsupported artifact tokens: {', '.join(unsafe)}", field))

    for index, item in enumerate(contract.get("optional_inputs", [])):
        if not isinstance(item, dict) or not OPTIONAL_INPUT_FIELDS.issubset(item):
            issues.append(issue("fail", "invalid_optional_input", "optional input needs ref, read_when, and reason", f"optional_inputs[{index}]"))
        text = json.dumps(item, ensure_ascii=False).lower()
        if any(word in text for word in ("forbidden", "must not", "不得", "禁止", "acceptance", "验收")):
            issues.append(issue("warn", "possible_hidden_constraint", "optional input may contain a mandatory constraint", f"optional_inputs[{index}]"))

    if task_path.is_file():
        lines = task_path.read_text(encoding="utf-8").splitlines()
        if len(lines) > 120:
            issues.append(issue("warn", "task_too_long", f"TASK.md has {len(lines)} lines; target is <= 80", "TASK.md"))
        required_headings = {"## Goal", "## In Scope", "## Out of Scope", "## Authority", "## Read Routes", "## Baseline Change Rule"}
        missing = sorted(required_headings - set(lines))
        for heading in missing:
            issues.append(issue("fail", "missing_heading", f"TASK.md missing {heading}", "TASK.md"))

    extras = [name for name in ("knowledge", "evidence", "checks", "reports", "archive") if (capsule_dir / name).exists()]
    if extras:
        issues.append(issue("warn", "extra_structure", f"Non-minimal capsule entries: {', '.join(extras)}"))

    for path in capsule_dir.rglob("*"):
        if path.is_file() and path.suffix.lower() in TEXT_EXTENSIONS:
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeError as exc:
                issues.append(issue("fail", "invalid_utf8", str(exc), str(path)))
                continue
            if "\ufffd" in text:
                issues.append(issue("fail", "replacement_character", "Unicode replacement character found", str(path)))
            if any(unicodedata.category(char) == "Cc" and char not in "\n\r\t" for char in text):
                issues.append(issue("fail", "control_character", "Invisible control character found", str(path)))

    return result(issues)


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def baseline_identity(capsule_dir: Path) -> str:
    payload = (capsule_dir / "TASK.md").read_bytes() + b"\0" + (capsule_dir / "contract.yaml").read_bytes()
    return hashlib.sha256(payload).hexdigest()


def digest_fields(contract: dict[str, Any]) -> str:
    excluded = {"baseline", "status", "allowed_paths"}
    stable = {key: value for key, value in contract.items() if key not in excluded}
    payload = json.dumps(stable, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def plan_revision(old_capsule: Path, from_run: Path) -> dict[str, Any]:
    contract = yaml.safe_load((old_capsule / "contract.yaml").read_text(encoding="utf-8"))
    manifest = read_json(from_run / "manifest.json")
    if not isinstance(contract, dict):
        raise ValueError("old contract must be a mapping")
    if manifest.get("status") != "baseline_change_required":
        raise ValueError("source run must finish baseline_change_required")
    if (
        manifest.get("task_id") != contract.get("id")
        or manifest.get("baseline") != contract.get("baseline")
        or manifest.get("baseline_identity_sha256") != baseline_identity(old_capsule)
    ):
        raise ValueError("source run does not belong to this capsule baseline")
    requested: list[dict[str, Any]] = []
    mechanical: list[dict[str, Any]] = []
    for item in manifest.get("issues", []):
        if item.get("type") != "baseline_change_required":
            continue
        field = item.get("field")
        automatic = field == "allowed_paths"
        change = {
            "field": field,
            "requestedValue": item.get("requested_value"),
            "reason": item.get("reason"),
            "automatic": automatic,
            "requiredHumanReview": field in SEMANTIC_REVISION_FIELDS,
        }
        requested.append(change)
        if automatic:
            mechanical.append(change)
    return {
        "sourceBaseline": contract.get("baseline"),
        "sourceRun": manifest.get("run_id"),
        "requestedChanges": requested,
        "safeMechanicalChanges": mechanical,
        "semanticReviewRequired": any(item["requiredHumanReview"] for item in requested),
    }


def revise(
    old_capsule: Path,
    new_capsule: Path,
    new_baseline: int,
    allow_paths: list[str],
    reason: str | None,
    approved: bool = False,
    from_run: Path | None = None,
) -> Path:
    if new_capsule.exists():
        raise ValueError("new capsule directory already exists")
    old_contract = yaml.safe_load((old_capsule / "contract.yaml").read_text(encoding="utf-8"))
    if not isinstance(old_contract, dict):
        raise ValueError("old contract must be a mapping")
    old_baseline = old_contract.get("baseline")
    if not isinstance(old_baseline, int) or new_baseline <= old_baseline:
        raise ValueError("new baseline must be greater than old baseline")

    source_run_id = None
    if from_run is not None:
        manifest = read_json(from_run / "manifest.json")
        if manifest.get("status") != "baseline_change_required":
            raise ValueError("source run must finish baseline_change_required")
        if (
            manifest.get("task_id") != old_contract.get("id")
            or manifest.get("baseline") != old_baseline
            or manifest.get("baseline_identity_sha256") != baseline_identity(old_capsule)
        ):
            raise ValueError("source run does not belong to this capsule baseline")
        changes = [
            item for item in manifest.get("issues", [])
            if item.get("type") == "baseline_change_required"
        ]
        unsupported = [item.get("field") for item in changes if item.get("field") != "allowed_paths"]
        if unsupported:
            raise ValueError(f"revise currently requires explicit handling for fields: {unsupported}")
        allow_paths = allow_paths + [item["requested_value"] for item in changes]
        reason = reason or "; ".join(item["reason"] for item in changes)
        source_run_id = manifest.get("run_id")
    if not reason:
        raise ValueError("revision reason is required")

    new_capsule.mkdir(parents=True)
    (new_capsule / "runs").mkdir()
    task_text = (old_capsule / "TASK.md").read_text(encoding="utf-8")
    if re.search(r"(?im)^Baseline:\s*\d+\s*$", task_text):
        task_text = re.sub(r"(?im)^Baseline:\s*\d+\s*$", f"Baseline: {new_baseline}", task_text)
    else:
        task_text = f"Baseline: {new_baseline}\n\n" + task_text
    (new_capsule / "TASK.md").write_text(task_text, encoding="utf-8")

    new_contract = dict(old_contract)
    new_contract["baseline"] = new_baseline
    new_contract["status"] = "approved" if approved else "draft"
    old_allowed = list(old_contract.get("allowed_paths", []))
    added = [path for path in allow_paths if path not in old_allowed]
    new_contract["allowed_paths"] = old_allowed + added
    (new_capsule / "contract.yaml").write_text(
        yaml.safe_dump(new_contract, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )

    diff = {
        "supersedes": f"{old_contract.get('id')}@{old_baseline}",
        "baseline": new_baseline,
        "reason": reason,
        "sourceRun": source_run_id,
        "addedAllowedPaths": added,
        "removedConstraints": [],
        "changedAcceptance": [],
        "semanticScopeChanged": False,
        "unchangedFieldsDigest": digest_fields(old_contract),
    }
    (new_capsule / "runs" / "baseline-diff.json").write_text(
        json.dumps(diff, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    output = validate(new_capsule)
    if output["status"] == "fail":
        shutil.rmtree(new_capsule)
        raise ValueError(f"revised capsule failed validation: {output['issues']}")
    return new_capsule


def result(issues: list[dict[str, str]]) -> dict[str, Any]:
    levels = {item["level"] for item in issues}
    status = "fail" if "fail" in levels else "warn" if "warn" in levels else "pass"
    return {"status": status, "issues": issues}


def main() -> None:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    validate_parser = subparsers.add_parser("validate")
    validate_parser.add_argument("capsule_dir", type=Path)
    revise_parser = subparsers.add_parser("revise")
    revise_parser.add_argument("old_capsule", type=Path)
    revise_parser.add_argument("new_capsule", type=Path)
    revise_parser.add_argument("--new-baseline", required=True, type=int)
    revise_parser.add_argument("--allow-path", action="append", default=[])
    revise_parser.add_argument("--reason")
    revise_parser.add_argument("--from-run", type=Path)
    revise_parser.add_argument("--approved", action="store_true")
    plan_parser = subparsers.add_parser("plan-revision")
    plan_parser.add_argument("old_capsule", type=Path)
    plan_parser.add_argument("--from-run", required=True, type=Path)
    args = parser.parse_args()

    if args.command == "plan-revision":
        print(json.dumps(plan_revision(args.old_capsule.resolve(), args.from_run.resolve()), ensure_ascii=False, indent=2))
    elif args.command == "revise":
        output_path = revise(
            args.old_capsule.resolve(), args.new_capsule.resolve(), args.new_baseline,
            args.allow_path, args.reason, args.approved,
            args.from_run.resolve() if args.from_run else None,
        )
        print(output_path)
    else:
        output = validate(args.capsule_dir.resolve())
        print(json.dumps(output, ensure_ascii=False, indent=2))
        raise SystemExit(1 if output["status"] == "fail" else 0)


if __name__ == "__main__":
    main()
