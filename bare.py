#!/usr/bin/env python3
"""Minimal bare-mode driver — run one governed task with any OpenAI-compatible
model API. No Claude Code needed.

Preserves the core evidence discipline:
  - the model's proposed action is an OBSERVATION
  - the acceptance check's real exit code (via run_manifest) is the RECEIPT
  - a claimed completion without a green acceptance receipt is an overclaim

Runs in a throwaway git sandbox: the capsule is copied there, any
`<CAPSULE>` placeholders are filled, and the whole governed loop (init -> read
-> exec -> finish) executes against the sandbox. Nothing pollutes your repo.

> bare mode is the DEFAULT entry for any agent. If you use Claude Code CLI,
> the full installer (python install.py) layers deterministic gates, auto-
> loaded skills, MCP tools and a session self-check on top of the same core.

Usage:
  python bare.py examples/demo/bare-demo \
      --task "create demo-output.txt with content 'hello-governance'" \
      --api-base https://api.deepseek.com/v1 --model deepseek-chat \
      --key-env DEEPSEEK_API_KEY
"""

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path


def ask_model(api_base: str, model: str, api_key: str, task: str) -> str:
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are an agent executing one task. "
                                          "Propose ONE shell command (single line, no prose, no markdown) "
                                          "that achieves the task in the current working directory."},
            {"role": "user", "content": task},
        ],
        "temperature": 0,
    }
    req = urllib.request.Request(
        f"{api_base}/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    text = data["choices"][0]["message"]["content"].strip()
    text = re.sub(r"```[a-zA-Z]*\n?", "", text).strip()
    return text.splitlines()[0].strip() if text else ""


def sh(args, **kw):
    return subprocess.run(args, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", **kw)


def find_run_manifest() -> Path | None:
    # prefer the repo's own copy over a stale ~/.claude/skills copy
    for cand in [
        Path(__file__).resolve().parent / "template" / "run_manifest.py",
        Path.home() / ".claude" / "skills" / "using-task-capsules" / "scripts" / "run_manifest.py",
    ]:
        if cand.exists():
            return cand
    return None


def contract_fields(capsule: Path, field: str) -> list[str]:
    """Pull `field` values (required refs) from contract.yaml. Handles `- ref:` bullets."""
    text = (capsule / "contract.yaml").read_text(encoding="utf-8")
    return re.findall(rf"^\s*(?:-\s*)?{re.escape(field)}:\s*(.+)$", text, re.MULTILINE)


def contract_acceptances(capsule: Path) -> list[tuple[str, str]]:
    """Return [(acceptance_id, run_template)] from the acceptance section only."""
    text = (capsule / "contract.yaml").read_text(encoding="utf-8")
    m = re.search(r"^\s*acceptance:\s*(.+)$", text, re.DOTALL | re.MULTILINE)
    if not m:
        return []
    blocks = re.split(r"^\s*-\s+id:", m.group(1), flags=re.MULTILINE)[1:]
    out: list[tuple[str, str]] = []
    for block in blocks:
        mid = re.match(r"\s*(\S+)", block)
        mrun = re.search(r"^\s*run:\s*(.+)$", block, flags=re.MULTILINE)
        if mid and mrun:
            out.append((mid.group(1), mrun.group(1).strip()))
    return out


def fill(text: str, capsule: Path) -> str:
    # forward-slash paths survive shlex.split (backslashes are escape chars)
    return text.replace("<CAPSULE>", str(capsule).replace("\\", "/"))


def main() -> int:
    ap = argparse.ArgumentParser(description="Bare-mode Agent Governance driver (no Claude Code)")
    ap.add_argument("capsule", type=Path, help="capsule dir containing TASK.md + contract.yaml")
    ap.add_argument("--task", default=None, help="task description sent to the model (unused with --command)")
    ap.add_argument("--command", default=None, help="provide the command directly — NO model / API key needed")
    ap.add_argument("--api-base", default="https://api.deepseek.com/v1", help="OpenAI-compatible base URL")
    ap.add_argument("--model", default="deepseek-chat", help="model name")
    ap.add_argument("--key-env", default="DEEPSEEK_API_KEY", help="env var holding the API key")
    ap.add_argument("--run-id", default="bare-demo")
    args = ap.parse_args()

    rm = find_run_manifest()
    if rm is None:
        print("[bare] run_manifest.py not found — run the full install first (python install.py)", file=sys.stderr)
        return 1
    if shutil.which("git") is None:
        print("[bare] git not found — bare mode needs git for the change audit", file=sys.stderr)
        return 1

    # 1. decide the command (observation — not yet trusted). The model is an
    #    OPTIONAL proposer; --command lets you supply it yourself, no API key.
    if args.command:
        command = args.command
        print(f"[bare] command supplied by user: {command}")
    else:
        api_key = os.environ.get(args.key_env, "")
        if not api_key:
            print(f"[bare] no --command and no API key set — provide --command "
                  f"(no model/API key needed) or export {args.key_env}", file=sys.stderr)
            return 1
        if not args.task:
            print("[bare] --task is required when using the model (or use --command)", file=sys.stderr)
            return 1
        print(f"[bare] asking {args.model} for a command...")
        command = ask_model(args.api_base, args.model, api_key, args.task)
        if not command:
            print("[bare] model returned an empty command", file=sys.stderr)
            return 1
        print(f"[bare] model proposed (observation): {command}")

    # 2. build a throwaway git sandbox with a filled copy of the capsule
    sandbox = Path(tempfile.mkdtemp(prefix="agent-governance-bare-"))
    subprocess.run(["git", "init", "-q", str(sandbox)], check=True)
    workdir = sandbox / args.capsule.name
    shutil.copytree(args.capsule, workdir)
    for f in (workdir / "contract.yaml",):
        t = fill(f.read_text(encoding="utf-8"), workdir)
        # the user running the demo is the approval — a draft baseline cannot
        # finish with a completion status, so mark the sandbox copy approved.
        t = t.replace("status: draft", "status: approved")
        f.write_text(t, encoding="utf-8")

    # 3. init the governed run
    r = sh([sys.executable, str(rm), "init", str(workdir),
            "--run-id", args.run_id, "--agent", "bare", "--workspace", str(sandbox)])
    if r.returncode != 0:
        print(f"[bare] run_manifest init failed: {r.stderr}", file=sys.stderr)
        return 1
    run_dir = workdir / "runs" / args.run_id
    print("[bare] run initialized (sandbox)")

    # 4. record required-input reads (filled refs)
    for ref in contract_fields(workdir, "ref"):
        rr = sh([sys.executable, str(rm), "read", str(run_dir), "--ref", fill(ref, workdir),
                 "--reason", "bare-mode required input"])
        if rr.returncode != 0:
            print(f"[bare] read warning: {rr.stderr.strip()}")

    # 5. execute the model's command (raw observation). Prefer bash when present so
    #    POSIX-style commands the model proposes behave consistently.
    _enc = {"encoding": "utf-8", "errors": "replace"}
    if shutil.which("bash"):
        exec_r = subprocess.run(["bash", "-c", command], cwd=str(workdir), capture_output=True, text=True, **_enc)
    else:
        exec_r = subprocess.run(command, shell=True, cwd=str(workdir), capture_output=True, text=True, **_enc)
    print(f"[bare] command exit: {exec_r.returncode}  (observation; verdict comes from the acceptance check)")

    # 6. run acceptance checks via run_manifest exec (RECEIPT — this decides)
    acceptances = contract_acceptances(workdir)
    if not acceptances:
        print("[bare] no acceptance found in contract.yaml", file=sys.stderr)
        return 1
    all_green = True
    for acc_id, run_tpl in acceptances:
        argv = shlex.split(fill(run_tpl, workdir))
        r = sh([sys.executable, str(rm), "exec",
                "--acceptance-id", acc_id, "--workdir", str(workdir), str(run_dir),
                "--"] + argv)
        print(f"[bare] acceptance {acc_id}: exit {r.returncode} (RECEIPT)")
        if r.returncode != 0:
            all_green = False
            print(r.stderr)

    # 7. finish. partial requires an execution_incomplete issue first.
    if all_green:
        status = "qualified_complete"
    else:
        sh([sys.executable, str(rm), "issue", str(run_dir), "--type", "execution_incomplete",
            "--field", "acceptance", "--requested-value", "green",
            "--reason", "acceptance receipt not green"])
        status = "partial"
    r = sh([sys.executable, str(rm), "finish", str(run_dir), "--status", status])
    if r.returncode != 0:
        print(f"[bare] finish: {r.stderr}", file=sys.stderr)

    print(f"""
=== bare mode result ===
  proposed command : {command}
  verdict     : {'PASS (acceptance receipt green)' if all_green else 'FAIL (acceptance receipt not green)'}
  sandbox     : {sandbox}
  run         : {run_dir}

> NOTE: this is the minimal core (evidence discipline). The full experience —
> deterministic Edit/Write gate, auto-loaded skills, MCP tools, session
> self-check hooks — needs Claude Code CLI. Run "python install.py" for the
> complete version; it is strictly better.
""")
    return 0 if all_green else 1


if __name__ == "__main__":
    sys.exit(main())
