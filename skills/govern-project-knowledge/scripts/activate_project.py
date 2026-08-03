#!/usr/bin/env python3
"""Preview, activate, or deactivate reflective project routing."""

from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
from pathlib import Path


START = "<!-- knowledge-governance:reflective:start -->"
END = "<!-- knowledge-governance:reflective:end -->"
BLOCK_RE = re.compile(
    r"(?:\r?\n)?" + re.escape(START) + r".*?" + re.escape(END) + r"(?:\r?\n)?",
    re.DOTALL,
)
ENTRY_FILES = ("AGENTS.md", "CLAUDE.md")


def read_exact(path: Path) -> str:
    if not path.exists():
        return ""
    with path.open("r", encoding="utf-8", newline="") as handle:
        return handle.read()


def write_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp_name = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def newline_for(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def remove_block(text: str) -> str:
    return BLOCK_RE.sub("", text)


def add_block(text: str, block_template: str) -> str:
    base = remove_block(text)
    newline = newline_for(base)
    block = block_template.replace("\n", newline).rstrip("\r\n")
    prefix = "" if not base else newline
    return base + prefix + block + newline


def desired_config(root: Path, mode: str) -> tuple[str, str]:
    config_path = root / ".knowledge-governance.json"
    if not config_path.exists():
        raise ValueError(
            "Missing .knowledge-governance.json; initialize project knowledge first."
        )
    original = read_exact(config_path)
    try:
        config = json.loads(original)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid .knowledge-governance.json: {exc}") from exc
    config["philosophy_mode"] = mode
    desired = json.dumps(config, ensure_ascii=False, indent=2) + "\n"
    return original, desired


def activate(root: Path, mode: str, apply: bool = False) -> dict:
    root = root.resolve()
    if mode not in {"reflective", "pragmatic"}:
        raise ValueError("mode must be reflective or pragmatic")
    if mode == "reflective" and apply and not (root / "PROJECT-PHILOSOPHY.md").is_file():
        raise ValueError(
            "Missing PROJECT-PHILOSOPHY.md; run initialize_project.py --reflective first."
        )

    assets = Path(__file__).resolve().parent.parent / "assets"
    block_template = (assets / "reflective-routing-block.md").read_text(encoding="utf-8")
    changes: dict[Path, str] = {}

    config_path = root / ".knowledge-governance.json"
    original_config, target_config = desired_config(root, mode)
    if original_config != target_config:
        changes[config_path] = target_config

    for relative in ENTRY_FILES:
        path = root / relative
        original = read_exact(path)
        desired = add_block(original, block_template) if mode == "reflective" else remove_block(original)
        if desired != original:
            changes[path] = desired

    if apply:
        for path, content in changes.items():
            write_atomic(path, content)

    ordered = [
        relative for relative in (".knowledge-governance.json", *ENTRY_FILES)
        if root / relative in changes
    ]
    return {
        "mode": mode,
        "apply": apply,
        "changed": ordered,
        "unchanged": [
            relative for relative in (".knowledge-governance.json", *ENTRY_FILES)
            if relative not in ordered
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_root", nargs="?", default=".")
    parser.add_argument("mode", choices=("reflective", "pragmatic"))
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()
    try:
        result = activate(Path(args.project_root), args.mode, args.apply)
    except ValueError as exc:
        parser.error(str(exc))
    if args.as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        action = "APPLY" if args.apply else "PREVIEW"
        print(f"Reflective Project Routing [{action}] mode={args.mode}")
        for relative in result["changed"]:
            print(f"CHANGE {relative}")
        for relative in result["unchanged"]:
            print(f"KEEP   {relative}")
        if not args.apply and result["changed"]:
            print("No files changed. Obtain approval, then rerun with --apply.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
