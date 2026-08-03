"""Governance pilot run store.

Implements the MCP SEP-2567 "explicit state handles" pattern:

    start_run()        -> run_handle   (opaque handle the agent threads back)
    append_receipt(run_handle, ...)
    check_complete(run_handle)

State lives on disk under <root>/runs/<run_handle>.json, indexed by
session_id in <root>/index.json. The store is the single source of truth
shared by the MCP server (agent-facing, opaque handles) and the local hook
scripts (harness-facing, address state by session_id).

This is a proto store for the pilot. Its record shape is a deliberately
small subset of the run_manifest.py manifest schema (run_id/status/receipts
with exit_code + stdout/stderr SHA); integration with run_manifest.py as the
authoritative store is the next phase, not this file.
"""

import hashlib
import json
import os
import time
from pathlib import Path


def _now_local() -> str:
    """Local ISO-ish timestamp. Deliberately local (no tz) for the pilot."""
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class RunStoreError(Exception):
    pass


class RunStore:
    """Session-keyed run store with opaque run_handles.

    Index maps session_id -> run_handle so that local hooks (which only see
    the current event's session_id) can resolve the run, while the agent
    threads the opaque run_handle through tool arguments across turns.
    """

    def __init__(self, root: str | os.PathLike):
        self.root = Path(root)
        self.runs_dir = self.root / "runs"
        self.index_path = self.root / "index.json"
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        if not self.index_path.exists():
            self._write_index({})

    # ---- index (session_id -> run_handle) ----
    def _read_index(self) -> dict:
        try:
            return json.loads(self.index_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def _write_index(self, index: dict) -> None:
        tmp = self.index_path.with_suffix(".index.tmp")
        tmp.write_text(
            json.dumps(index, ensure_ascii=True, sort_keys=True, indent=2),
            encoding="utf-8",
        )
        os.replace(tmp, self.index_path)

    # ---- run records ----
    def _run_path(self, run_handle: str) -> Path:
        if not run_handle or run_handle.startswith("."):
            raise RunStoreError(f"invalid run_handle: {run_handle!r}")
        if "/" in run_handle or "\\" in run_handle:
            raise RunStoreError(f"invalid run_handle (path chars): {run_handle!r}")
        return self.runs_dir / f"{run_handle}.json"

    def _read_run(self, run_handle: str) -> dict:
        path = self._run_path(run_handle)
        if not path.exists():
            raise RunStoreError(f"unknown run_handle: {run_handle}")
        return json.loads(path.read_text(encoding="utf-8"))

    def _write_run(self, record: dict) -> None:
        path = self._run_path(record["run_handle"])
        tmp = path.with_suffix(".run.tmp")
        tmp.write_text(
            json.dumps(record, ensure_ascii=True, sort_keys=True, indent=2),
            encoding="utf-8",
        )
        os.replace(tmp, path)

    # ---- public API ----
    def start_run(
        self,
        session_id: str,
        task_id: str | None = None,
        workspace: str | None = None,
        capsule_ref: str | None = None,
    ) -> str:
        """Open a run bound to session_id; return an opaque run_handle."""
        if not session_id:
            raise RunStoreError("session_id is required")
        handle = "run_" + _sha256_bytes(
            f"{session_id}|{time.time_ns()}".encode("utf-8")
        )[:12]
        record = {
            "run_handle": handle,
            "session_id": session_id,
            "task_id": task_id or None,
            "workspace": workspace or None,
            "capsule_ref": capsule_ref or None,
            "status": "running",
            "started_at": _now_local(),
            "finished_at": None,
            "receipts": [],
        }
        self._write_run(record)
        index = self._read_index()
        index[session_id] = handle  # hooks address the store by session_id
        self._write_index(index)
        return handle

    def append_receipt(
        self,
        run_handle: str,
        tool: str,
        command: str,
        exit_code: int | None,
        stdout_sha: str | None = None,
        stderr_sha: str | None = None,
        workdir: str | None = None,
        provenance: str = "external_receipt",
    ) -> tuple[dict, int]:
        """Append one command receipt. Returns (receipt, new_count).

        exit_code may be None when recorded by a hook that cannot observe the
        code (unknown is not proof of pass — the authoritative harness_exec
        receipts with real exit codes come from run_manifest.py in the next
        phase).
        """
        record = self._read_run(run_handle)
        if record["status"] != "running":
            raise RunStoreError(
                f"run {run_handle} is {record['status']}, not running"
            )
        receipt = {
            "seq": len(record["receipts"]) + 1,
            "ts": _now_local(),
            "tool": tool,
            "command": command,
            "exit_code": exit_code,
            "stdout_sha": stdout_sha or None,
            "stderr_sha": stderr_sha or None,
            "workdir": workdir or None,
            "provenance": provenance,
        }
        record["receipts"].append(receipt)
        self._write_run(record)
        return receipt, len(record["receipts"])

    def resolve_run_by_session(self, session_id: str) -> str | None:
        """Resolve the run bound to a session (used by local hooks)."""
        return self._read_index().get(session_id)

    def get_run(self, run_handle: str) -> dict:
        return self._read_run(run_handle)

    def check_complete(self, run_handle: str, min_receipts: int = 1) -> dict:
        """Deterministic completion gate.

        ok == receipt_count >= min_receipts AND no explicit non-zero exit.
        A receipt with exit_code=None is counted but marked unverified; it is
        neither proof of pass nor a failure.
        """
        record = self._read_run(run_handle)
        receipts = record["receipts"]
        # Authority semantics: only a verified exit_code==0 receipt counts toward
        # completion. Unverified hook observations (exit_code=None) are reported
        # but never block — they are not proof of pass and not proof of failure.
        failed = [r for r in receipts if r["exit_code"] not in (None, 0)]
        verified_ok = [r for r in receipts if r["exit_code"] == 0]
        unverified = [r for r in receipts if r["exit_code"] is None]
        missing: list[str] = []
        if len(verified_ok) < min_receipts:
            missing.append(
                f"verified-ok receipts < min ({len(verified_ok)} < {min_receipts})"
            )
        if failed:
            missing.append(f"{len(failed)} non-zero exit receipt(s)")
        ok = not missing
        return {
            "ok": ok,
            "run_handle": run_handle,
            "session_id": record["session_id"],
            "status": "complete" if ok else "incomplete",
            "receipt_count": len(receipts),
            "verified_ok_count": len(verified_ok),
            "unverified_count": len(unverified),
            "failed_exit_codes": [r["exit_code"] for r in failed],
            "missing": missing,
        }
