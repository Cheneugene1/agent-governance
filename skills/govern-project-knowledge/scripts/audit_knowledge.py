#!/usr/bin/env python3
"""Read-only mechanical audit for progressive project knowledge."""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path


DEFAULT_CONFIG = {
    "schema_version": 1,
    "max_lines": 200,
    "required_files": [
        "ONBOARDING.md",
        "STATUS.md",
        "ROADMAP.md",
        "_knowledge/CURRENT-HANDOFF.md",
        "_knowledge/README.md",
    ],
    "managed_globs": [
        "ONBOARDING.md",
        "STATUS.md",
        "ROADMAP.md",
        "_knowledge/*.md",
    ],
    "active_plan_globs": [
        "docs/superpowers/plans/*.md",
        "docs/plans/*.md",
    ],
    "active_plan_max_lines": 200,
    "exclude_globs": ["docs/archive/**", "docs/plans/**"],
    "ownership": [],
}

ALLOWED_STATUSES = {"current", "draft", "superseded", "archived"}
REQUIRED_METADATA = {
    "knowledge_status",
    "owner",
    "last_verified_commit",
    "source_of_truth",
}
LINK_RE = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")
FACT_RE = re.compile(r"<!--\s*kg:fact\s+([A-Za-z0-9_.-]+)=(.*?)\s*-->")
BOUNDARY_HEADING_RE = re.compile(r"^#{1,3}\s+.*\bBoundary\b", re.MULTILINE)
GATE_HEADING_RE = re.compile(r"^#{1,3}\s+.*\bGate\b", re.MULTILINE)


@dataclass(frozen=True)
class Finding:
    severity: str
    code: str
    path: str
    message: str


def normalize(path: Path) -> str:
    return path.as_posix().lstrip("./")


def load_config(root: Path) -> tuple[dict, bool]:
    config_path = root / ".knowledge-governance.json"
    if not config_path.exists():
        return dict(DEFAULT_CONFIG), False
    try:
        loaded = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid {config_path.name}: {exc}") from exc
    config = dict(DEFAULT_CONFIG)
    config.update(loaded)
    return config, True


def matches_any(path: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatch(path, pattern) for pattern in patterns)


def managed_files(root: Path, config: dict) -> list[Path]:
    found: set[Path] = set()
    excludes = config.get("exclude_globs", [])
    for pattern in config.get("managed_globs", []):
        for path in root.glob(pattern):
            if path.is_file():
                relative = normalize(path.relative_to(root))
                if not matches_any(relative, excludes):
                    found.add(path)
    return sorted(found, key=lambda p: normalize(p.relative_to(root)))


def active_plan_files(root: Path, config: dict) -> list[Path]:
    found: set[Path] = set()
    for pattern in config.get("active_plan_globs", []):
        for path in root.glob(pattern):
            if path.is_file():
                found.add(path)
    return sorted(found, key=lambda p: normalize(p.relative_to(root)))


def parse_frontmatter(text: str) -> dict[str, str] | None:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    result: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return result
        if ":" in line:
            key, value = line.split(":", 1)
            result[key.strip()] = value.strip().strip('"').strip("'")
    return None


def is_inactive_plan(text: str) -> bool:
    metadata = parse_frontmatter(text) or {}
    status = metadata.get("knowledge_status", "").lower()
    if status in {"archived", "superseded"}:
        return True
    for line in text.splitlines()[:20]:
        normalized = line.strip().lower()
        if normalized.startswith("> status:") or normalized.startswith("status:"):
            if any(token in normalized for token in ("archived", "superseded", "completed", "accepted")):
                return True
    return False


def git_commit_exists(root: Path, commit: str) -> bool:
    if commit in {"", "unknown"}:
        return True
    result = subprocess.run(
        ["git", "cat-file", "-e", f"{commit}^{{commit}}"],
        cwd=root,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return result.returncode == 0


def local_link_target(path: Path, target: str) -> Path | None:
    target = target.strip().strip("<>")
    if not target or target.startswith(("#", "http://", "https://", "mailto:")):
        return None
    clean = target.split("#", 1)[0].replace("%20", " ")
    if not clean:
        return None
    return (path.parent / clean).resolve()


def audit(root: Path) -> tuple[list[Finding], dict]:
    root = root.resolve()
    config, configured = load_config(root)
    findings: list[Finding] = []
    if not configured:
        findings.append(Finding(
            "WARN", "CONFIG_MISSING", ".knowledge-governance.json",
            "No project config; using conservative defaults.",
        ))

    for relative in config.get("required_files", []):
        if not (root / relative).is_file():
            findings.append(Finding(
                "ERROR", "REQUIRED_MISSING", relative,
                "Required progressive-disclosure entry point is missing.",
            ))

    if config.get("philosophy_mode") == "reflective":
        for relative in (
            "PROJECT-PHILOSOPHY.md",
            "docs/philosophy/README.md",
            "docs/philosophy/candidates.md",
            "docs/philosophy/history.md",
        ):
            if not (root / relative).is_file():
                findings.append(Finding(
                    "ERROR", "PHILOSOPHY_FILE_MISSING", relative,
                    "Reflective mode requires this philosophy file.",
                ))
        philosophy = root / "PROJECT-PHILOSOPHY.md"
        if philosophy.is_file():
            text = philosophy.read_text(encoding="utf-8")
            physical_lines = text.count("\n") + (1 if text else 0)
            if physical_lines > 120:
                findings.append(Finding(
                    "WARN", "PHILOSOPHY_TOO_LONG", "PROJECT-PHILOSOPHY.md",
                    f"{physical_lines} lines exceeds the reflective default 120.",
                ))
            if "## Philosophy Fingerprint" not in text:
                findings.append(Finding(
                    "ERROR", "PHILOSOPHY_FINGERPRINT_MISSING", "PROJECT-PHILOSOPHY.md",
                    "Reflective mode requires a short Philosophy Fingerprint.",
                ))
        for relative in config.get(
            "reflective_routing_files", ["AGENTS.md", "CLAUDE.md"]
        ):
            routing_path = root / relative
            if not routing_path.is_file():
                findings.append(Finding(
                    "ERROR", "REFLECTIVE_ROUTING_MISSING", relative,
                    "Reflective mode requires a managed routing block in this entry file.",
                ))
                continue
            routing_text = routing_path.read_text(encoding="utf-8")
            if "<!-- knowledge-governance:reflective:start -->" not in routing_text:
                findings.append(Finding(
                    "ERROR", "REFLECTIVE_ROUTING_MISSING", relative,
                    "Entry file exists but has no managed reflective routing block.",
                ))

    facts: dict[str, list[tuple[str, str]]] = {}
    files = managed_files(root, config)
    max_lines = int(config.get("max_lines", 200))
    active_plans = active_plan_files(root, config)
    active_plan_max_lines = int(config.get("active_plan_max_lines", 200))

    for path in files:
        relative = normalize(path.relative_to(root))
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            findings.append(Finding("ERROR", "READ_FAILED", relative, str(exc)))
            continue

        # Count physical file lines only. str.splitlines() also treats several
        # Unicode separators as line breaks and overcounts some CJK documents.
        line_count = text.count("\n") + (1 if text else 0)
        if line_count > max_lines:
            findings.append(Finding(
                "WARN", "TOO_LONG", relative,
                f"{line_count} lines exceeds configured limit {max_lines}; split or exempt it.",
            ))

        metadata = parse_frontmatter(text)
        if metadata is None:
            findings.append(Finding(
                "WARN", "METADATA_MISSING", relative,
                "Managed Markdown has no governance frontmatter.",
            ))
        else:
            missing = sorted(REQUIRED_METADATA - metadata.keys())
            if missing:
                findings.append(Finding(
                    "WARN", "METADATA_INCOMPLETE", relative,
                    "Missing fields: " + ", ".join(missing),
                ))
            status = metadata.get("knowledge_status")
            if status and status not in ALLOWED_STATUSES:
                findings.append(Finding(
                    "ERROR", "STATUS_INVALID", relative,
                    f"knowledge_status '{status}' is not allowed.",
                ))
            commit = metadata.get("last_verified_commit", "unknown")
            if not git_commit_exists(root, commit):
                findings.append(Finding(
                    "ERROR", "VERIFY_COMMIT_INVALID", relative,
                    f"last_verified_commit '{commit}' is not a valid commit.",
                ))

        for raw_target in LINK_RE.findall(text):
            target = local_link_target(path, raw_target)
            if target is not None and not target.exists():
                findings.append(Finding(
                    "ERROR", "LINK_BROKEN", relative,
                    f"Local link target does not exist: {raw_target}",
                ))

        for key, value in FACT_RE.findall(text):
            facts.setdefault(key, []).append((relative, value.strip()))

    active_plan_count = 0
    for path in active_plans:
        relative = normalize(path.relative_to(root))
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            findings.append(Finding("ERROR", "READ_FAILED", relative, str(exc)))
            continue
        if is_inactive_plan(text):
            continue

        active_plan_count += 1
        line_count = text.count("\n") + (1 if text else 0)
        if line_count > active_plan_max_lines:
            findings.append(Finding(
                "WARN", "ACTIVE_PLAN_TOO_LONG", relative,
                f"{line_count} lines exceeds active plan limit {active_plan_max_lines}; split into boundary, gate cards, and notes.",
            ))
        if not BOUNDARY_HEADING_RE.search(text) or not GATE_HEADING_RE.search(text):
            findings.append(Finding(
                "WARN", "ACTIVE_PLAN_STRUCTURE_MISSING", relative,
                "Active plan should use a Boundary plus small Gate cards.",
            ))

    for key, occurrences in sorted(facts.items()):
        values = {value for _, value in occurrences}
        if len(values) > 1:
            evidence = "; ".join(f"{path}={value}" for path, value in occurrences)
            findings.append(Finding(
                "ERROR", "FACT_CONFLICT", "*", f"{key}: {evidence}",
            ))

    findings.sort(key=lambda f: ({"ERROR": 0, "WARN": 1, "INFO": 2}[f.severity], f.path, f.code))
    summary = {
        "project_root": str(root),
        "configured": configured,
        "managed_files": len(files),
        "active_plans": active_plan_count,
        "errors": sum(f.severity == "ERROR" for f in findings),
        "warnings": sum(f.severity == "WARN" for f in findings),
        "facts": len(facts),
    }
    return findings, summary


def render_text(findings: list[Finding], summary: dict) -> str:
    lines = [
        "Project Knowledge Audit",
        f"Root: {summary['project_root']}",
        f"Managed: {summary['managed_files']} files | Active plans: {summary['active_plans']} | Errors: {summary['errors']} | Warnings: {summary['warnings']}",
    ]
    if not findings:
        lines.append("OK: no mechanical findings. Semantic verification is still required.")
    else:
        lines.append("")
        for finding in findings:
            lines.append(f"[{finding.severity}] {finding.code} {finding.path}: {finding.message}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_root", nargs="?", default=".")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as blocking")
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()

    try:
        findings, summary = audit(Path(args.project_root))
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.as_json:
        print(json.dumps({
            "summary": summary,
            "findings": [asdict(finding) for finding in findings],
        }, ensure_ascii=False, indent=2))
    else:
        print(render_text(findings, summary))

    if summary["errors"] or (args.strict and summary["warnings"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
