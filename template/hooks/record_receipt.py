"""PostToolUse receipt hook.

Reads the Claude Code hook event JSON from stdin and appends a receipt to the
run currently bound to the event's session_id (resolved through the store
index). This is a harness-facing observation: a PostToolUse hook cannot see
the command's real exit code, so exit_code is recorded as None (unverified) —
never as a pass. Authoritative exit-code receipts come from run_manifest.py's
harness_exec in the next phase.

Always exits 0: a receipt hook must never block the session.
"""

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from store import RunStore, RunStoreError  # noqa: E402

PILOT_ROOT = Path(__file__).resolve().parents[1]
STORE = RunStore(PILOT_ROOT / "data")


def _sha(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8", errors="replace")).hexdigest()


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except Exception as exc:
        print(f"record_receipt: bad event json: {exc}", file=sys.stderr)
        return 0

    session_id = event.get("session_id")
    if not session_id:
        return 0  # nothing to bind a receipt to

    handle = STORE.resolve_run_by_session(session_id)
    if not handle:
        print(
            f"record_receipt: no run bound to session {session_id}; skipping",
            file=sys.stderr,
        )
        return 0

    tool_input = event.get("tool_input") or {}
    command = tool_input.get("command") or ""
    workdir = tool_input.get("cwd") or event.get("cwd") or ""

    try:
        receipt, count = STORE.append_receipt(
            run_handle=handle,
            tool="Bash",
            command=command,
            exit_code=None,  # unverified at hook time
            stdout_sha=None,
            stderr_sha=None,
            workdir=workdir,
            provenance="hook_observation",
        )
    except RunStoreError as exc:
        print(f"record_receipt: {exc}", file=sys.stderr)
        return 0

    print(
        f"receipt appended seq={receipt['seq']} count={count} "
        f"cmd_sha={_sha(command)[:12]}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
