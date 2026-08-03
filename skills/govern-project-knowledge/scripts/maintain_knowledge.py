#!/usr/bin/env python3
"""Map changed project files to knowledge documents requiring review."""

from __future__ import annotations

import argparse
import fnmatch
import json
import subprocess
from pathlib import Path

from audit_knowledge import load_config


def git_changed(root: Path, base: str | None) -> list[str]:
    changed: set[str] = set()
    if base:
        result = subprocess.run(
            ["git", "diff", "--name-only", f"{base}..HEAD"], cwd=root,
            capture_output=True, text=True, check=False,
        )
        if result.returncode != 0:
            raise ValueError(result.stderr.strip() or "git diff failed")
        changed.update(line.strip().replace("\\", "/") for line in result.stdout.splitlines() if line.strip())

    for command in (
        ["git", "diff", "--name-only", "HEAD"],
        ["git", "diff", "--name-only", "--cached"],
        ["git", "ls-files", "--others", "--exclude-standard"],
    ):
        result = subprocess.run(command, cwd=root, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise ValueError(result.stderr.strip() or "git change discovery failed")
        changed.update(line.strip().replace("\\", "/") for line in result.stdout.splitlines() if line.strip())
    return sorted(changed)


def map_docs(changed: list[str], config: dict) -> tuple[dict[str, list[str]], list[str]]:
    mapped: dict[str, set[str]] = {}
    unmapped: list[str] = []
    for path in changed:
        if path.endswith(".md") or path.startswith(("docs/", "_knowledge/")):
            continue
        docs: set[str] = set()
        for rule in config.get("ownership", []):
            if any(fnmatch.fnmatch(path, pattern) for pattern in rule.get("code", [])):
                docs.update(rule.get("docs", []))
        if docs:
            mapped[path] = docs
        else:
            unmapped.append(path)
    return {path: sorted(docs) for path, docs in sorted(mapped.items())}, sorted(unmapped)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_root", nargs="?", default=".")
    parser.add_argument("--base", help="Git base commit/ref for committed changes")
    parser.add_argument("--changed-file", action="append", default=[])
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()
    root = Path(args.project_root).resolve()
    config, configured = load_config(root)
    try:
        changed = sorted(set(args.changed_file or git_changed(root, args.base)))
    except ValueError as exc:
        parser.error(str(exc))
    mapped, unmapped = map_docs(changed, config)
    changed_set = set(changed)
    review = sorted({doc for docs in mapped.values() for doc in docs})
    missing_review = [doc for doc in review if doc not in changed_set]
    payload = {
        "configured": configured,
        "changed_files": changed,
        "mapping": mapped,
        "docs_to_review": review,
        "docs_not_changed": missing_review,
        "unmapped_code_files": unmapped,
    }
    if args.as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print("Project Knowledge Maintenance")
        print(f"Changed files: {len(changed)}")
        for doc in review:
            state = "CHANGED" if doc in changed_set else "REVIEW"
            print(f"{state:7} {doc}")
        for path in unmapped:
            print(f"UNMAPPED {path}")
        if not changed:
            print("No changed files detected. Supply --base or --changed-file if needed.")
    return 1 if unmapped else 0


if __name__ == "__main__":
    raise SystemExit(main())
