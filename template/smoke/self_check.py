"""Session self-check: verify governance substrate health (fresh-install robust).

Runs at session start via the SessionStart hook (or manually, or via the one-
click installer). Reports drift as JSON under results/self-check/; NEVER blocks
session start (exit 0 always). Drift classification is data-driven via
smoke/known_drift.json: known-broken items are reported but not counted as new
drift.

Fresh-install notes: the check seeds its own throwaway runs in data/ to verify
the completion gate negative path and store usability, so it works on an empty
project (not just one with history).

Usage:  python smoke/self_check.py
"""

import json
import subprocess
import sys
import time
from pathlib import Path

PILOT = Path(__file__).resolve().parents[1]
DATA = PILOT / "data"
HOOKS = PILOT / "hooks"
KNOWN_FILE = PILOT / "smoke" / "known_drift.json"
OUT_DIR = PILOT / "results" / "self-check"


def _run_hook(script: Path, event: dict) -> int:
    return subprocess.run(
        [sys.executable, str(script)],
        input=json.dumps(event).encode("utf-8"),
        capture_output=True,
    ).returncode


def check_gate_matrix() -> tuple[bool, str]:
    allow = _run_hook(HOOKS / "check_path.py", {"tool_input": {"file_path": str(PILOT / "data/x.json")}})
    block = _run_hook(HOOKS / "check_path.py", {"tool_input": {"file_path": "C:/Windows/x.txt"}})
    # seed a throwaway incomplete run so the completion-gate negative path is
    # testable even on a fresh (empty data/) project.
    sys.path.insert(0, str(PILOT))
    from store import RunStore  # noqa: E402
    store = RunStore(DATA)
    try:
        store.start_run(session_id="self-check-incomplete")
    except Exception:
        pass  # already bound to a run — fine
    incomplete = _run_hook(HOOKS / "check_complete.py", {"session_id": "self-check-incomplete"})
    ok = allow == 0 and block == 2 and incomplete == 2
    return ok, f"check_path allow={allow}/block={block}, check_complete incomplete={incomplete}"


def check_hooks_config() -> tuple[bool, str]:
    s = json.loads((PILOT / ".claude/settings.json").read_text(encoding="utf-8"))
    h = s.get("hooks", {})
    want = {
        "PreToolUse": any(m.get("matcher") == "Edit|Write" for m in h.get("PreToolUse", [])),
        "PostToolUse": any(m.get("matcher") == "Bash" for m in h.get("PostToolUse", [])),
        "Stop": bool(h.get("Stop")),
        "SessionStart": bool(h.get("SessionStart")),
    }
    return all(want.values()), str(want)


def check_store() -> tuple[bool, str]:
    sys.path.insert(0, str(PILOT))
    from store import RunStore  # noqa: E402
    store = RunStore(DATA)  # inits index.json + runs/ on demand
    handle = store.start_run(session_id="self-check-store-probe")
    record = store.get_run(handle)
    return record.get("status") == "running", f"store usable (started {handle[:12]})"


def check_mcp_server() -> tuple[bool, str]:
    sys.path.insert(0, str(PILOT))
    import server  # noqa: F401  (loads store + mcp wiring; fails loudly if broken)
    return True, "server.py imports OK (store + mcp wiring load)"


def main() -> int:
    known: dict = {}
    if KNOWN_FILE.exists():
        known = json.loads(KNOWN_FILE.read_text(encoding="utf-8"))

    checks = [
        ("gate_matrix", check_gate_matrix()),
        ("hooks_config", check_hooks_config()),
        ("store_integrity", check_store()),
        ("mcp_server_import", check_mcp_server()),
    ]
    results = []
    for name, (ok, note) in checks:
        k = bool(known.get(name, {}).get("known_broken", False))
        results.append({"name": name, "ok": ok, "note": note, "known_broken": k})
    for name, meta in known.items():
        if name not in {r["name"] for r in results}:
            results.append({"name": name, "ok": False, "note": meta.get("note", ""), "known_broken": True})

    new_drift = [r["name"] for r in results if not r["ok"] and not r["known_broken"]]
    known_broken = [r["name"] for r in results if not r["ok"] and r["known_broken"]]
    summary = "DRIFT" if new_drift else ("OK-with-known-broken" if known_broken else "OK")

    report = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "checks": results,
        "new_drift": new_drift,
        "known_broken": known_broken,
        "summary": summary,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "latest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    for r in results:
        tag = "OK" if r["ok"] else ("KNOWN" if r["known_broken"] else "FAIL")
        print(f"[{tag:5}] {r['name']}: {r['note']}")
    print("summary:", summary)
    return 0  # self-check never blocks session start


if __name__ == "__main__":
    sys.exit(main())
