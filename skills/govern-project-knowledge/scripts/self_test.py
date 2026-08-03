#!/usr/bin/env python3
"""Fast deterministic self-test for the bundled governance scripts."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

from audit_knowledge import audit
from activate_project import activate
from initialize_project import initialize
from maintain_knowledge import git_changed, map_docs


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="knowledge-governance-test-") as temp:
        root = Path(temp)

        preview, preserved = initialize(root, apply=False)
        assert "ONBOARDING.md" in preview
        assert not preserved
        assert not (root / "ONBOARDING.md").exists()

        created, _ = initialize(root, apply=True)
        assert created == preview
        original = (root / "STATUS.md").read_text(encoding="utf-8")
        initialize(root, apply=True)
        assert (root / "STATUS.md").read_text(encoding="utf-8") == original

        status = root / "STATUS.md"
        status.write_text(
            status.read_text(encoding="utf-8")
            + "\n[broken](missing.md)\n<!-- kg:fact tests.total=10 -->\n",
            encoding="utf-8",
        )
        handoff = root / "_knowledge" / "CURRENT-HANDOFF.md"
        handoff.write_text(
            handoff.read_text(encoding="utf-8")
            + "\n<!-- kg:fact tests.total=11 -->\n",
            encoding="utf-8",
        )
        findings, summary = audit(root)
        codes = {finding.code for finding in findings}
        assert "LINK_BROKEN" in codes
        assert "FACT_CONFLICT" in codes
        assert summary["errors"] == 2

        plans = root / "docs" / "superpowers" / "plans"
        plans.mkdir(parents=True)
        active_plan = plans / "long-plan.md"
        active_plan.write_text(
            "# Long Plan\n\n" + "\n".join(f"- detail {i}" for i in range(205)),
            encoding="utf-8",
        )
        findings, summary = audit(root)
        codes = {finding.code for finding in findings}
        assert "ACTIVE_PLAN_TOO_LONG" in codes
        assert "ACTIVE_PLAN_STRUCTURE_MISSING" in codes
        assert summary["active_plans"] == 1

        active_plan.write_text(
            "---\nknowledge_status: archived\n---\n\n# Long Plan\n\n"
            + "\n".join(f"- detail {i}" for i in range(205)),
            encoding="utf-8",
        )
        findings, summary = audit(root)
        codes = {finding.code for finding in findings}
        assert "ACTIVE_PLAN_TOO_LONG" not in codes
        assert "ACTIVE_PLAN_STRUCTURE_MISSING" not in codes
        assert summary["active_plans"] == 0

        config = json.loads((root / ".knowledge-governance.json").read_text(encoding="utf-8"))
        mapped, unmapped = map_docs(["agentforge/core.py", "misc/tool.go"], config)
        assert mapped["agentforge/core.py"] == ["STATUS.md", "_knowledge/README.md"]
        assert unmapped == ["misc/tool.go"]

        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
        subprocess.run(["git", "add", "."], cwd=root, check=True)
        subprocess.run(["git", "commit", "-qm", "baseline"], cwd=root, check=True)
        (root / "untracked.txt").write_text("new", encoding="utf-8")
        (root / "STATUS.md").write_text(original + "\nchanged\n", encoding="utf-8")
        changed = git_changed(root, "HEAD")
        assert "STATUS.md" in changed
        assert "untracked.txt" in changed

    with tempfile.TemporaryDirectory(prefix="knowledge-philosophy-test-") as temp:
        root = Path(temp)
        preview, _ = initialize(root, apply=False, reflective=True)
        assert "PROJECT-PHILOSOPHY.md" in preview
        initialize(root, apply=True, reflective=True)
        config = json.loads((root / ".knowledge-governance.json").read_text(encoding="utf-8"))
        assert config["philosophy_mode"] == "reflective"
        findings, summary = audit(root)
        assert summary["errors"] == 0, findings

    with tempfile.TemporaryDirectory(prefix="knowledge-routing-test-") as temp:
        root = Path(temp)
        initialize(root, apply=True, reflective=True)
        activate(root, mode="pragmatic", apply=True)
        config_path = root / ".knowledge-governance.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config["philosophy_mode"] = "pragmatic"
        config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        agents = root / "AGENTS.md"
        agents.write_text("# Existing Agent Rules\n\nKeep this text.\n", encoding="utf-8")
        (root / "CLAUDE.md").unlink()

        preview = activate(root, mode="reflective", apply=False)
        assert preview["changed"] == [".knowledge-governance.json", "AGENTS.md", "CLAUDE.md"]
        assert "knowledge-governance:reflective:start" not in agents.read_text(encoding="utf-8")
        assert not (root / "CLAUDE.md").exists()

        activate(root, mode="reflective", apply=True)
        first_agents = agents.read_text(encoding="utf-8")
        first_claude = (root / "CLAUDE.md").read_text(encoding="utf-8")
        assert "# Existing Agent Rules" in first_agents
        assert first_agents.count("knowledge-governance:reflective:start") == 1
        assert first_claude.count("knowledge-governance:reflective:start") == 1

        second = activate(root, mode="reflective", apply=True)
        assert second["changed"] == []
        assert agents.read_text(encoding="utf-8") == first_agents
        assert (root / "CLAUDE.md").read_text(encoding="utf-8") == first_claude

        deactivate_preview = activate(root, mode="pragmatic", apply=False)
        assert set(deactivate_preview["changed"]) == {
            ".knowledge-governance.json", "AGENTS.md", "CLAUDE.md",
        }
        assert "knowledge-governance:reflective:start" in agents.read_text(encoding="utf-8")

        activate(root, mode="pragmatic", apply=True)
        assert agents.read_text(encoding="utf-8") == "# Existing Agent Rules\n\nKeep this text.\n"
        assert (root / "CLAUDE.md").read_text(encoding="utf-8") == ""
        config = json.loads((root / ".knowledge-governance.json").read_text(encoding="utf-8"))
        assert config["philosophy_mode"] == "pragmatic"

    print("OK: init, audit, maintenance, reflective routing, idempotency, and deactivation")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
