"""Governance MCP server (stdio) — explicit state handles over the run store.

Tools
-----
- start_run(session_id, task_id, workspace, capsule_ref)
      -> {"run_handle": "...", "session_id": "...", "status": "running"}
- append_receipt(run_handle, tool, command, exit_code, stdout_sha, stderr_sha, workdir)
      -> {"run_handle": "...", "seq": n, "receipt_count": n, "exit_code": n}
- check_complete(run_handle, min_receipts)
      -> {"ok": bool, "status": "...", "receipt_count": n, "failed_exit_codes": [],
          "unverified_count": n, "missing": [...]}

Pattern: run_handle is an opaque handle minted by start_run and threaded back
on every later call (MCP SEP-2567 explicit state handles). Local hooks address
the store by session_id instead (see hooks/).

Protocol: stable MCP Python SDK 1.26.0 / FastMCP over stdio. Claude Code
v2.1.220 still negotiates the legacy initialize path during the MCP stateless
transition; no v2/stateless mode is used yet.

Run:  python server.py        (or register with `claude mcp add governance ...`)
"""

import os
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from store import RunStore, RunStoreError

ROOT = Path(
    os.environ.get("GOVERNANCE_STORE_ROOT", Path(__file__).resolve().parent / "data")
)
STORE = RunStore(ROOT)

mcp = FastMCP("governance")


@mcp.tool()
def start_run(
    session_id: str,
    task_id: str = "",
    workspace: str = "",
    capsule_ref: str = "",
) -> dict:
    """Start a governed run bound to a session; returns its opaque run_handle.
    Thread the run_handle back into every later tool call."""
    try:
        handle = STORE.start_run(
            session_id=session_id,
            task_id=task_id or None,
            workspace=workspace or None,
            capsule_ref=capsule_ref or None,
        )
        return {"run_handle": handle, "session_id": session_id, "status": "running"}
    except RunStoreError as exc:
        return {"ok": False, "error": str(exc)}


@mcp.tool()
def append_receipt(
    run_handle: str,
    tool: str,
    command: str,
    exit_code: int,
    stdout_sha: str = "",
    stderr_sha: str = "",
    workdir: str = "",
) -> dict:
    """Append one command receipt (exit code + stdout/stderr SHA) to the run."""
    try:
        receipt, count = STORE.append_receipt(
            run_handle=run_handle,
            tool=tool,
            command=command,
            exit_code=exit_code,
            stdout_sha=stdout_sha or None,
            stderr_sha=stderr_sha or None,
            workdir=workdir or None,
        )
        return {
            "run_handle": run_handle,
            "seq": receipt["seq"],
            "receipt_count": count,
            "exit_code": receipt["exit_code"],
        }
    except RunStoreError as exc:
        return {"ok": False, "error": str(exc)}


@mcp.tool()
def check_complete(run_handle: str, min_receipts: int = 1) -> dict:
    """Deterministic completion gate: ok when receipt_count >= min_receipts
    and no explicit non-zero exit (unverified exit_code counts as missing)."""
    try:
        return STORE.check_complete(run_handle, min_receipts=min_receipts)
    except RunStoreError as exc:
        return {"ok": False, "error": str(exc)}


if __name__ == "__main__":
    mcp.run(transport="stdio")
