#!/usr/bin/env python3
"""Preview or non-destructively initialize project knowledge files."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from activate_project import activate


ASSET_MAP = {
    "ONBOARDING.md": "ONBOARDING.md",
    "STATUS.md": "STATUS.md",
    "ROADMAP.md": "ROADMAP.md",
    "_knowledge/CURRENT-HANDOFF.md": "CURRENT-HANDOFF.md",
    "_knowledge/README.md": "knowledge-index.md",
    ".knowledge-governance.json": "knowledge-governance.json",
}

REFLECTIVE_ASSET_MAP = {
    "PROJECT-PHILOSOPHY.md": "PROJECT-PHILOSOPHY.md",
    "docs/philosophy/README.md": "philosophy-README.md",
    "docs/philosophy/candidates.md": "philosophy-candidates.md",
    "docs/philosophy/history.md": "philosophy-history.md",
}


def initialize(
    root: Path, apply: bool = False, reflective: bool = False,
) -> tuple[list[str], list[str]]:
    root = root.resolve()
    assets = Path(__file__).resolve().parent.parent / "assets"
    created: list[str] = []
    preserved: list[str] = []
    asset_map = dict(ASSET_MAP)
    if reflective:
        asset_map.update(REFLECTIVE_ASSET_MAP)
    for relative, asset_name in asset_map.items():
        destination = root / relative
        if destination.exists():
            preserved.append(relative)
            continue
        created.append(relative)
        if apply:
            destination.parent.mkdir(parents=True, exist_ok=True)
            if relative == ".knowledge-governance.json" and reflective:
                content = (assets / asset_name).read_text(encoding="utf-8")
                content = content.replace(
                    '"philosophy_mode": "pragmatic"',
                    '"philosophy_mode": "reflective"',
                )
                destination.write_text(content, encoding="utf-8")
            else:
                shutil.copyfile(assets / asset_name, destination)
    if apply and reflective:
        activate(root, mode="reflective", apply=True)
    return created, preserved


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_root", nargs="?", default=".")
    parser.add_argument("--apply", action="store_true", help="Create missing files")
    parser.add_argument("--reflective", action="store_true", help="Include optional philosophy layer")
    args = parser.parse_args()
    root = Path(args.project_root)
    if not root.exists() or not root.is_dir():
        parser.error(f"project root is not a directory: {root}")

    routing_existed = {
        relative: (root / relative).exists() for relative in ("AGENTS.md", "CLAUDE.md")
    }
    created, preserved = initialize(root, args.apply, args.reflective)
    mode = "APPLY" if args.apply else "PREVIEW"
    print(f"Project Knowledge Init [{mode}]")
    for relative in created:
        print(f"CREATE {relative}")
    for relative in preserved:
        print(f"KEEP   {relative}")
    if args.reflective:
        for relative in ("AGENTS.md", "CLAUDE.md"):
            action = "UPDATE" if routing_existed[relative] else "CREATE"
            print(f"{action:6} {relative} reflective routing block")
    if not args.apply and created:
        print("No files changed. Obtain approval, then rerun with --apply.")
    if args.apply:
        print(f"Created {len(created)}; preserved {len(preserved)} existing files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
