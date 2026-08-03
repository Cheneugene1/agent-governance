#!/usr/bin/env python3
"""One-click installer for Agent Governance.

Copies the reference template into a target project, installs the 5 skills to
~/.claude/skills, wires hooks (writes .claude/settings.json with resolved
paths), registers the `governance` MCP server, and runs the session self-check
to verify the substrate is live.

Usage:
    python install.py                  # install into ./governed-project
    python install.py --target /path   # install into /path
    python install.py --no-skills      # skip skill installation
    python install.py --no-mcp         # skip MCP registration
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent


def log(msg: str) -> None:
    print(f"[install] {msg}")


def norm(p) -> str:
    """Forward-slash, no trailing slash — cross-platform safe."""
    return str(p).replace("\\", "/")


def main() -> int:
    ap = argparse.ArgumentParser(description="One-click Agent Governance installer")
    ap.add_argument("--target", default=str(Path.cwd() / "governed-project"),
                    help="target project dir (default ./governed-project)")
    ap.add_argument("--no-skills", action="store_true", help="skip installing skills")
    ap.add_argument("--no-mcp", action="store_true", help="skip MCP registration")
    args = ap.parse_args()

    target = Path(args.target)
    py = sys.executable  # the python running this installer
    log(f"python: {py}")

    # 1. copy template -> target
    target.mkdir(parents=True, exist_ok=True)
    shutil.copytree(REPO / "template", target, dirs_exist_ok=True)
    log(f"template copied -> {target}")

    # 2. fill placeholders
    settings_tpl = target / ".claude" / "settings.json.template"
    if settings_tpl.exists():
        settings = settings_tpl.read_text(encoding="utf-8")
        settings = settings.replace("{{PYTHON}}", norm(py)).replace("{{REPO}}", norm(target))
        (target / ".claude" / "settings.json").write_text(settings, encoding="utf-8")
        settings_tpl.unlink()
        log("wrote .claude/settings.json (hooks wired)")

    allowed = target / "allowed_paths.txt"
    if allowed.exists():
        text = allowed.read_text(encoding="utf-8")
        text = text.replace("{{REPO}}", norm(target)).replace(
            "{{TEMP_SMOKE}}", norm(Path(tempfile.gettempdir()) / "cc-smoke"))
        allowed.write_text(text, encoding="utf-8")
        log("wrote allowed_paths.txt (write roots resolved)")

    # 3. install skills -> ~/.claude/skills
    if not args.no_skills:
        skills_dst = Path.home() / ".claude" / "skills"
        skills_dst.mkdir(parents=True, exist_ok=True)
        for skill in sorted((REPO / "skills").iterdir()):
            if not skill.is_dir():
                continue
            dst = skills_dst / skill.name
            shutil.copytree(skill, dst, dirs_exist_ok=True)
            log(f"skill installed -> {dst}")

    # 4. register MCP
    if not args.no_mcp:
        r = subprocess.run(["claude", "mcp", "add", "governance", "--",
                            str(py), str(target / "server.py")],
                           capture_output=True, text=True)
        if r.returncode == 0:
            log("governance MCP registered")
        else:
            log(f"WARN: MCP registration failed: {r.stderr.strip()}")
            log(f"  manual: claude mcp add governance -- {py} {target / 'server.py'}")

    # 5. self-check
    log("running session self-check...")
    r = subprocess.run([str(py), str(target / "smoke" / "self_check.py")],
                       capture_output=True, text=True)
    print(r.stdout or "")
    if r.stderr:
        print(r.stderr)
    log(f"self-check exit code: {r.returncode} (0 = substrate healthy)")

    # 6. next steps
    print(f"""
=== Agent Governance installed ===
  project : {target}
  skills  : {Path.home() / '.claude' / 'skills'} (5 skills)
  hooks   : {target / '.claude' / 'settings.json'}
  MCP     : governance
  self-check: {'OK' if r.returncode == 0 else 'SEE OUTPUT ABOVE'}

next steps:
  1. cd {target}
  2. claude   # start a session with cwd = project (hooks + MCP + skills active)
  3. read CONSTITUTION.md, then try a demo capsule (examples/demo/)
""")
    return 0


if __name__ == "__main__":
    sys.exit(main())
