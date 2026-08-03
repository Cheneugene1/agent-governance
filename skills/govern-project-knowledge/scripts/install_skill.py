#!/usr/bin/env python3
"""Install the canonical skill into Codex and Claude Code user skill folders."""

from __future__ import annotations

import argparse
import shutil
import tempfile
from datetime import datetime
from pathlib import Path


def copy_skill(source: Path, destination: Path, force: bool) -> str:
    if destination.exists() and not force:
        return "EXISTS (use --force to synchronize)"
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        stamp = datetime.now().strftime("%Y%m%d%H%M%S")
        backup_dir = destination.parent.parent / "skill-backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup = backup_dir / (destination.name + f"-{stamp}")
        shutil.move(str(destination), str(backup))
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp_dir:
        staged = Path(temp_dir) / destination.name
        shutil.copytree(
            source, staged,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"),
        )
        shutil.move(str(staged), str(destination))
    return "INSTALLED"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="Back up and replace installed copies")
    parser.add_argument("--codex-home", type=Path, default=Path.home() / ".codex")
    parser.add_argument("--claude-home", type=Path, default=Path.home() / ".claude")
    args = parser.parse_args()
    source = Path(__file__).resolve().parent.parent
    destinations = [
        args.codex_home / "skills" / source.name,
        args.claude_home / "skills" / source.name,
    ]
    for destination in destinations:
        result = copy_skill(source, destination, args.force)
        print(f"{result:10} {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
