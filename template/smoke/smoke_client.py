"""Smoke test: drive the governance MCP server over stdio with the official
MCP Python client SDK.

Proves the explicit-state-handle chain end to end:
    start_run(session) -> run_handle
    append_receipt(run_handle, ...) x2
    check_complete(run_handle) -> ok

Also verifies that a bad run_handle is rejected (explicit handles are not
guessable) and that the tools surface via tools/list.

Usage:  python smoke/smoke_client.py
"""

import asyncio
import hashlib
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

PY = r"python"
SERVER = str(Path(__file__).resolve().parents[1] / "server.py")


def _tool_text(result) -> str:
    """Extract the tool's text payload from a CallToolResult."""
    if not result.content:
        return ""
    return "".join(getattr(item, "text", "") or "" for item in result.content)


def _payload(result) -> dict:
    text = _tool_text(result)
    try:
        return json.loads(text)
    except Exception as exc:
        raise RuntimeError(f"tool returned non-JSON text: {text!r} ({exc})")


async def main() -> int:
    params = StdioServerParameters(
        command=PY,
        args=[SERVER],
        env={**os.environ, "PYTHONUTF8": "1"},
    )
    failures = []

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            listed = await session.list_tools()
            names = sorted(t.name for t in listed.tools)
            print(f"tools/list -> {names}")
            if names != ["append_receipt", "check_complete", "start_run"]:
                failures.append(f"tool list mismatch: {names}")

            # 1. start_run mints an opaque handle
            r = _payload(
                await session.call_tool(
                    "start_run",
                    {"session_id": "smoke-session-1", "task_id": "pilot-smoke",
                     "workspace": str(Path.cwd())},
                )
            )
            handle = r.get("run_handle", "")
            print(f"start_run -> {r}")
            if not handle.startswith("run_"):
                failures.append(f"start_run did not mint run_ handle: {r}")

            # 2. two receipts, threaded by run_handle
            for i, cmd in enumerate(["python -B -c 'print(1)'", "python -B -c 'print(2)'"], 1):
                r = _payload(
                    await session.call_tool(
                        "append_receipt",
                        {"run_handle": handle, "tool": "Bash", "command": cmd,
                         "exit_code": 0,
                         "stdout_sha": hashlib.sha256(cmd.encode()).hexdigest()},
                    )
                )
                print(f"append_receipt[{i}] -> {r}")
                if r.get("receipt_count") != i:
                    failures.append(f"receipt_count {r} != {i}")

            # 3. completion gate
            r = _payload(await session.call_tool("check_complete", {"run_handle": handle}))
            print(f"check_complete -> {r}")
            if r.get("ok") is not True:
                failures.append(f"check_complete not ok: {r}")

            # 4. unknown handle must be rejected (no guessing)
            r = _payload(
                await session.call_tool("check_complete", {"run_handle": "run_ffffffffffff"})
            )
            print(f"unknown handle -> {r}")
            if r.get("ok") is not False or "unknown run_handle" not in str(r.get("error", "")):
                failures.append(f"unknown handle not rejected: {r}")

            # 5. incomplete run (zero receipts, min 1) must gate to incomplete
            r = _payload(
                await session.call_tool(
                    "start_run", {"session_id": "smoke-session-incomplete"}
                )
            )
            h2 = r.get("run_handle", "")
            r = _payload(await session.call_tool("check_complete", {"run_handle": h2}))
            print(f"incomplete check -> {r}")
            if r.get("ok") is not False:
                failures.append(f"incomplete run not gated: {r}")

    if failures:
        print("\nSMOKE FAILED:")
        for f in failures:
            print("  -", f)
        return 1
    print("\nSMOKE PASS: handles chain + rejection + gate all verified")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
