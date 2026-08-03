"""PreToolUse path gate.

Reads the Claude Code hook event JSON from stdin. If the tool being gated is
an Edit/Write and its .tool_input.file_path resolves outside every root in
allowed_paths.txt, this script prints a reason to stderr and exits 2, which
Claude Code treats as a BLOCKING error (the edit never happens). Exit 0 allows.

This is the deterministic boundary: it does not depend on the model deciding
to follow a rule. See the pilot README for the exit-code contract.
"""

import json
import sys
from pathlib import Path

PILOT_ROOT = Path(__file__).resolve().parents[1]
ALLOWED_FILE = PILOT_ROOT / "allowed_paths.txt"


def _norm(path: str) -> str:
    """Case-folded, forward-slash, no trailing slash — for Windows-safe compare."""
    return path.replace("\\", "/").rstrip("/").lower()


def load_allowed() -> list[str]:
    if not ALLOWED_FILE.exists():
        # Fail-closed default: nothing allowed outside the pilot directory itself.
        return [_norm(str(PILOT_ROOT))]
    roots: list[str] = []
    for line in ALLOWED_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            roots.append(_norm(line))
    return roots


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except Exception as exc:
        # Malformed event is not a reason to block tool use.
        print(f"check_path: bad event json: {exc}", file=sys.stderr)
        return 0

    file_path = (event.get("tool_input") or {}).get("file_path") or ""
    if not file_path:
        return 0  # nothing to gate

    norm = _norm(file_path)
    for root in load_allowed():
        if norm == root or norm.startswith(root + "/"):
            return 0  # inside an allowed root

    print(
        f"check_path: BLOCK path outside allowed roots: {file_path}",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
