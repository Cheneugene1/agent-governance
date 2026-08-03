"""Acceptance check for bare-demo: demo-output.txt content == hello-governance.

Part of capsule bare-demo-hello. Run via run_manifest.py exec. Exit 0 only when
the file exists in the capsule dir and its trimmed content is exactly
`hello-governance`.
"""

import sys
from pathlib import Path

TARGET = Path(__file__).resolve().parents[1] / "demo-output.txt"


def main() -> int:
    if not TARGET.exists():
        print(f"demo-output.txt missing: {TARGET}", file=sys.stderr)
        return 1
    content = TARGET.read_text(encoding="utf-8").strip()
    if content != "hello-governance":
        print(f"content mismatch: {content!r} != 'hello-governance'", file=sys.stderr)
        return 1
    print("OK: demo-output.txt content == hello-governance")
    return 0


if __name__ == "__main__":
    sys.exit(main())
