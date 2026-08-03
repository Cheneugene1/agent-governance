"""Verify store.append_receipt records provenance (evidence grading code landing).

Part of capsule store-provenance-v1. Run via run_manifest.py exec as the
`provenance-verified` acceptance. Uses a throwaway RunStore root; never
touches the real data/ store.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, r"<REPO>")
from store import RunStore  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        store = RunStore(Path(td))
        handle = store.start_run(session_id="provenance-check")
        r1, _ = store.append_receipt(
            run_handle=handle, tool="Bash", command="python -B -c 'print(1)'", exit_code=0,
            stdout_sha="3ec09ed0cf6db886a092470654d0b721a5e2c63d2d24945a67fa56eb5aae21e5",
        )
        r2, _ = store.append_receipt(
            run_handle=handle, tool="Bash", command="hook-cmd",
            exit_code=None, stdout_sha=None, stderr_sha=None, workdir=None,
            provenance="hook_observation",
        )
        if r1.get("provenance") != "external_receipt":
            print(f"FAIL: agent receipt provenance={r1.get('provenance')!r}", file=sys.stderr)
            return 1
        if r2.get("provenance") != "hook_observation":
            print(f"FAIL: hook receipt provenance={r2.get('provenance')!r}", file=sys.stderr)
            return 1
        if r2.get("exit_code") is not None:
            print("FAIL: hook receipt exit_code should stay None (observation, not pass)", file=sys.stderr)
            return 1
        if r1.get("exit_code") != 0 or r1.get("stdout_sha") is None:
            print("FAIL: verified receipt semantics regressed", file=sys.stderr)
            return 1
        print(f"provenance verified: external_receipt={r1['provenance']}, hook_observation={r2['provenance']}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
