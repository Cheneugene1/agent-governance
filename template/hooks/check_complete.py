"""Stop completion gate.

Reads the Claude Code hook event JSON from stdin. If the current session has a
bound run and it is not complete (receipt_count below the minimum or any
explicit non-zero exit / unverified receipt), prints a reason to stderr and
exits 2, which forces Claude to keep working (Stop hook blocking). Exits 0
when the run is complete or when no run is bound (so ordinary sessions are
never blocked).

Minimum receipts is read from GOV_HOOK_MIN_RECEIPTS (default 1).
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from store import RunStore, RunStoreError  # noqa: E402

PILOT_ROOT = Path(__file__).resolve().parents[1]
STORE = RunStore(PILOT_ROOT / "data")


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except Exception:
        return 0

    session_id = event.get("session_id")
    if not session_id:
        return 0

    handle = STORE.resolve_run_by_session(session_id)
    if not handle:
        return 0  # no governed run in this session; never block ordinary work

    min_receipts = int(os.environ.get("GOV_HOOK_MIN_RECEIPTS", "1") or 1)
    try:
        result = STORE.check_complete(handle, min_receipts=min_receipts)
    except RunStoreError:
        return 0

    if result["ok"]:
        return 0

    print(
        f"check_complete: run {handle} incomplete - {result['missing']}",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
