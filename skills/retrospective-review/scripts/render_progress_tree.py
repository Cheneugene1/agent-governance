#!/usr/bin/env python3
"""Validate a retrospective ledger and render the self-contained progress tree."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path

from validate_ledger import load_and_validate


PLACEHOLDER = "__LEDGER_JSON__"


def render(ledger_path: Path, template_path: Path, output_path: Path) -> None:
    ledger = load_and_validate(ledger_path)
    template = template_path.read_text(encoding="utf-8")
    if template.count(PLACEHOLDER) != 1:
        raise ValueError(
            f"{template_path}: expected exactly one {PLACEHOLDER} placeholder"
        )
    payload = json.dumps(ledger, ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("</", "<\\/")
    rendered = template.replace(PLACEHOLDER, payload)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{output_path.name}.",
        suffix=".tmp",
        dir=output_path.parent,
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(rendered)
        os.replace(temporary_name, output_path)
    except BaseException:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--template",
        type=Path,
        default=Path(__file__).resolve().parents[1]
        / "assets"
        / "progress-tree-template.html",
    )
    args = parser.parse_args()
    try:
        render(args.ledger, args.template, args.output)
    except (OSError, UnicodeError, ValueError) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
