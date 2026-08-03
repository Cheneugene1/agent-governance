import importlib.util
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml


SCRIPT_PATH = Path(__file__).parents[1] / "scripts" / "run_manifest.py"
SPEC = importlib.util.spec_from_file_location("run_manifest", SCRIPT_PATH)
assert SPEC and SPEC.loader
RUN_MANIFEST = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUN_MANIFEST)
finish_run = RUN_MANIFEST.finish_run
init_run = RUN_MANIFEST.init_run
record_changed_files = RUN_MANIFEST.record_changed_files
record_command = RUN_MANIFEST.record_command
record_issue = RUN_MANIFEST.record_issue
record_read = RUN_MANIFEST.record_read
decode_argv = RUN_MANIFEST.decode_argv
record_note = RUN_MANIFEST.record_note


def git(workspace: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=workspace, check=True, capture_output=True)


def make_git_workspace(tmp_path: Path) -> Path:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    git(workspace, "init", "-q")
    git(workspace, "config", "user.email", "capsule@example.test")
    git(workspace, "config", "user.name", "Capsule Test")
    (workspace / "allowed.txt").write_text("old\n", encoding="utf-8")
    (workspace / "preexisting.txt").write_text("base\n", encoding="utf-8")
    git(workspace, "add", ".")
    git(workspace, "commit", "-qm", "base")
    return workspace


def make_capsule(tmp_path: Path, status: str) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "TASK.md").write_text("# Task\n", encoding="utf-8")
    (tmp_path / "contract.yaml").write_text(
        yaml.safe_dump(
            {
                "id": "task",
                "baseline": 1,
                "status": status,
                "required_inputs": ["docs/required.md"],
                "acceptance": [
                    {"id": "focused", "run": "pytest focused"},
                    {"id": "protected", "run": "pytest protected", "protected": True},
                ],
                "allowed_paths": ["src/allowed.py"],
            }
        ),
        encoding="utf-8",
    )
    return tmp_path


def test_draft_baseline_cannot_finish_as_qualified_complete(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path, "draft")
    run_dir = init_run(capsule, "run-1", "agent")

    with pytest.raises(ValueError, match="draft baseline"):
        finish_run(run_dir, "qualified_complete")


def test_approved_baseline_can_finish_as_qualified_complete(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path, "approved")
    run_dir = init_run(capsule, "run-1", "agent")

    record_read(run_dir, "docs/required.md", "required")
    record_command(run_dir, "pytest focused", 0, acceptance_id="focused", workdir="repo")
    record_command(run_dir, "pytest protected", 0, acceptance_id="protected", workdir="repo")
    record_changed_files(run_dir, ["src/allowed.py"])
    finish_run(run_dir, "qualified_complete")


def test_baseline_change_issue_requires_matching_status(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path, "approved")
    run_dir = init_run(capsule, "run-1", "agent")
    record_issue(
        run_dir,
        "baseline_change_required",
        "allowed_paths",
        "tests/app.static.test.mjs",
        "stale assertion must change",
    )

    with pytest.raises(ValueError, match="baseline_change_required"):
        finish_run(run_dir, "partial")

    finish_run(run_dir, "baseline_change_required")


def test_qualified_complete_rejects_missing_contract_receipts(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path, "approved")
    run_dir = init_run(capsule, "run-1", "agent")
    record_read(run_dir, "docs/required.md", "required")
    record_command(run_dir, "pytest focused", 0, acceptance_id="focused")
    record_changed_files(run_dir, ["src/allowed.py"])

    with pytest.raises(ValueError, match="protected"):
        finish_run(run_dir, "qualified_complete")


def test_qualified_complete_rejects_failed_or_unexplained_command(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path, "approved")
    run_dir = init_run(capsule, "run-1", "agent")
    record_read(run_dir, "docs/required.md", "required")
    record_command(run_dir, "pytest focused", 1, acceptance_id="focused")
    record_command(run_dir, "pytest protected", 0, acceptance_id="protected")
    record_changed_files(run_dir, ["src/allowed.py"])

    with pytest.raises(ValueError, match="failed command"):
        finish_run(run_dir, "qualified_complete")


def test_command_receipt_records_workdir_and_argv(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path, "approved")
    run_dir = init_run(capsule, "run-1", "agent")

    record_command(
        run_dir,
        "pytest focused",
        0,
        acceptance_id="focused",
        workdir="F:/repo",
        argv=["python", "-m", "pytest", "focused"],
    )

    receipt = RUN_MANIFEST.load_manifest(run_dir)["commands"][0]
    assert receipt["workdir"] == "F:/repo"
    assert receipt["argv"] == ["python", "-m", "pytest", "focused"]


def test_finish_generates_report_from_manifest(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path, "approved")
    run_dir = init_run(capsule, "run-1", "agent")
    record_issue(run_dir, "baseline_change_required", "allowed_paths", "tests/new.py", "needed")

    finish_run(run_dir, "baseline_change_required")

    report = (run_dir / "report.md").read_text(encoding="utf-8")
    assert "baseline_change_required" in report
    assert "tests/new.py" in report
    assert "required input not read: docs/required.md" in report


def test_argv_json_preserves_dash_prefixed_arguments() -> None:
    assert decode_argv('["python", "-m", "pytest", "-q"]') == [
        "python",
        "-m",
        "pytest",
        "-q",
    ]


def test_exact_allowed_path_still_matches_itself() -> None:
    assert RUN_MANIFEST.path_is_allowed(r"C:\root\file.txt", [r"C:\root\file.txt"])
    assert RUN_MANIFEST.path_is_allowed("src/allowed.py", ["src/allowed.py"])


def test_windows_double_star_matches_descendants_and_junction_link_paths() -> None:
    allowed = [r"C:\root\runtime\**"]
    assert RUN_MANIFEST.path_is_allowed(r"C:\root\runtime\a.log", allowed)
    assert RUN_MANIFEST.path_is_allowed(r"C:\root\runtime\nested\b.log", allowed)
    # Junction is matched by local link path string only (no target resolution).
    assert RUN_MANIFEST.path_is_allowed(r"C:\root\runtime\printed-394", allowed)


def test_windows_double_star_rejects_sibling_parent_escape_and_other_drive() -> None:
    allowed = [r"C:\root\runtime\**"]
    assert not RUN_MANIFEST.path_is_allowed(r"C:\root\runtime-evil\a.log", allowed)
    assert not RUN_MANIFEST.path_is_allowed(r"C:\root\other\a.log", allowed)
    assert not RUN_MANIFEST.path_is_allowed(r"C:\root\runtime\..\outside\a.log", allowed)
    assert not RUN_MANIFEST.path_is_allowed(r"D:\root\runtime\a.log", allowed)


def test_windows_path_matching_is_case_insensitive() -> None:
    allowed = [r"C:\Root\Runtime\**"]
    assert RUN_MANIFEST.path_is_allowed(r"c:\root\runtime\A.LOG", allowed)
    assert RUN_MANIFEST.path_is_allowed(r"C:\ROOT\RUNTIME\nested\b.log", allowed)


def test_posix_double_star_matches_descendants_not_sibling_prefix() -> None:
    allowed = ["/tmp/root/runtime/**"]
    assert RUN_MANIFEST.path_is_allowed("/tmp/root/runtime/a.log", allowed)
    assert RUN_MANIFEST.path_is_allowed("/tmp/root/runtime/nested/b.log", allowed)
    assert not RUN_MANIFEST.path_is_allowed("/tmp/root/runtime-evil/x", allowed)


def test_unsupported_wildcards_are_fail_closed() -> None:
    # Do not silently widen permissions for non-** patterns.
    assert not RUN_MANIFEST.path_is_allowed(r"C:\root\runtime\a.log", [r"C:\root\runtime\*"])
    assert not RUN_MANIFEST.path_is_allowed(r"C:\root\runtime\a.log", [r"C:\root\runtime\?.log"])


def test_vsf4_v4_concrete_side_effect_paths_outside_is_zero() -> None:
    """Reproduce @4 write-scope paths under contract globs without rewriting the real run."""
    allowed = [
        r"F:\tools\catia-vsf4-integrated-demo-activation\runtime\**",
        r"F:\tools\catia-vsf4-integrated-demo-activation\logs\**",
        r"F:\tools\catia-vsf4-integrated-demo-activation\runtime-assets\**",
        r"F:\tools\baidu-ocr-experiment\task-capsules\vsf4-integrated-golden-path-v4\runs\**",
        r"F:\tools\catia-vsf4-integrated-demo-activation\pack\manifest.json",
    ]
    concrete = [
        r"F:\tools\catia-vsf4-integrated-demo-activation\runtime\vsf4-visual.log",
        r"F:\tools\catia-vsf4-integrated-demo-activation\logs\launcher.log",
        r"F:\tools\catia-vsf4-integrated-demo-activation\logs\vsd6-pilot-ac3295290d93\tree_events.jsonl",
        r"F:\tools\catia-vsf4-integrated-demo-activation\runtime-assets\RUNTIME-ASSETS-MANIFEST.json",
        r"F:\tools\catia-vsf4-integrated-demo-activation\runtime-assets\printed-394",
        r"F:\tools\catia-vsf4-integrated-demo-activation\runtime-assets\video-frames",
        r"F:\tools\baidu-ocr-experiment\task-capsules\vsf4-integrated-golden-path-v4\runs\cursor-vsf4-v4-20260721134000\manifest.json",
        r"F:\tools\baidu-ocr-experiment\task-capsules\vsf4-integrated-golden-path-v4\runs\cursor-vsf4-v4-20260721134000\runtime-side-effect-audit.json",
        r"F:\tools\catia-vsf4-integrated-demo-activation\pack\manifest.json",
    ]
    outside = RUN_MANIFEST.paths_outside_allowed(concrete, allowed)
    assert outside == []


def test_unauthorized_real_path_still_blocks_qualified_complete(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path, "approved")
    # Extend allowlist with a runtime glob; unauthorized sibling must still fail.
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["allowed_paths"] = [
        "src/allowed.py",
        r"C:\demo\runtime\**",
    ]
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")

    run_dir = init_run(capsule, "run-auth", "agent")
    record_read(run_dir, "docs/required.md", "required")
    record_command(run_dir, "pytest focused", 0, acceptance_id="focused")
    record_command(run_dir, "pytest protected", 0, acceptance_id="protected")
    record_changed_files(
        run_dir,
        [
            "src/allowed.py",
            r"C:\demo\runtime\a.log",
            r"C:\demo\runtime-evil\leak.log",
        ],
    )
    with pytest.raises(ValueError, match="outside allowed_paths"):
        finish_run(run_dir, "qualified_complete")


def test_empty_changed_file_audit_still_completes_when_other_receipts_ok(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path, "approved")
    run_dir = init_run(capsule, "run-empty", "agent")
    record_read(run_dir, "docs/required.md", "required")
    record_command(run_dir, "pytest focused", 0, acceptance_id="focused")
    record_command(run_dir, "pytest protected", 0, acceptance_id="protected")
    record_changed_files(run_dir, [])
    finish_run(run_dir, "qualified_complete")


def test_missing_changed_file_audit_still_blocks_qualified_complete(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path, "approved")
    run_dir = init_run(capsule, "run-missing", "agent")
    record_read(run_dir, "docs/required.md", "required")
    record_command(run_dir, "pytest focused", 0, acceptance_id="focused")
    record_command(run_dir, "pytest protected", 0, acceptance_id="protected")
    with pytest.raises(ValueError, match="changed-file audit missing"):
        finish_run(run_dir, "qualified_complete")
    data = RUN_MANIFEST.load_manifest(run_dir)
    assert "changed-file audit missing" in data["completion_gate_findings"]
    assert "changed-file audit missing" in (run_dir / "report.md").read_text(encoding="utf-8")


def test_non_completion_status_ignores_outside_paths(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path, "approved")
    run_dir = init_run(capsule, "run-partial", "agent")
    record_issue(run_dir, "execution_incomplete", "acceptance", "focused", "paused")
    record_changed_files(run_dir, [r"C:\not\allowed\file.txt"])
    finish_run(run_dir, "partial")


def test_paths_outside_allowed_rejects_traversal_and_sibling_prefix() -> None:
    allowed = [
        r"F:\tools\catia-vsf4-integrated-demo-activation\runtime\**",
        r"F:\tools\catia-vsf4-integrated-demo-activation\logs\**",
        r"F:\tools\catia-vsf4-integrated-demo-activation\runtime-assets\**",
        r"F:\tools\baidu-ocr-experiment\task-capsules\vsf4-integrated-golden-path-v4\runs\**",
    ]
    bad = [
        r"F:\tools\catia-vsf4-integrated-demo-activation\runtime-evil\a.log",
        r"F:\tools\catia-vsf4-integrated-demo-activation\runtime\..\secrets\x.txt",
        r"F:\tools\other\runtime\a.log",
    ]
    outside = RUN_MANIFEST.paths_outside_allowed(bad, allowed)
    assert set(outside) == set(bad)


def test_workspace_snapshot_separates_preexisting_dirty_from_run_changes(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    (workspace / "preexisting.txt").write_text("dirty-before\n", encoding="utf-8")
    capsule = make_capsule(tmp_path / "capsule", "approved")
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["allowed_paths"] = ["allowed.txt", "preexisting.txt"]
    contract["change_audit"] = "workspace_git_v1"
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")

    run_dir = init_run(capsule, "snapshot", "agent", workspace=workspace)
    (workspace / "allowed.txt").write_text("changed-during\n", encoding="utf-8")
    (workspace / "preexisting.txt").write_text("also-changed-during\n", encoding="utf-8")
    RUN_MANIFEST.finalize_change_audit(run_dir)

    audit = RUN_MANIFEST.load_manifest(run_dir)["change_audit"]
    assert audit["preexistingDirty"] == ["preexisting.txt"]
    assert audit["changedDuringRun"] == ["allowed.txt", "preexisting.txt"]
    assert audit["changeAuditIncomplete"] is False
    assert audit["allowedPathBaseline"]["allowed.txt"]["sha256"]


def test_manual_change_declaration_mismatch_blocks_completion(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    capsule = make_capsule(tmp_path / "capsule", "approved")
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["allowed_paths"] = ["allowed.txt"]
    contract["change_audit"] = "workspace_git_v1"
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    run_dir = init_run(capsule, "mismatch", "agent", workspace=workspace)
    (workspace / "allowed.txt").write_text("changed\n", encoding="utf-8")
    record_changed_files(run_dir, [])
    RUN_MANIFEST.finalize_change_audit(run_dir)

    data = RUN_MANIFEST.load_manifest(run_dir)
    assert data["change_audit"]["manualMismatch"] is True
    assert "manual changed-file declaration differs" in "; ".join(RUN_MANIFEST.completion_errors(data))


def test_exec_runs_command_and_captures_authoritative_receipt(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    capsule = make_capsule(tmp_path / "capsule", "approved")
    run_dir = init_run(capsule, "exec", "agent", workspace=workspace)

    exit_code = RUN_MANIFEST.execute_command(
        run_dir,
        acceptance_id="focused",
        workdir=workspace,
        argv=[sys.executable, "-c", "print('receipt-ok')"],
    )

    assert exit_code == 0
    receipt = RUN_MANIFEST.load_manifest(run_dir)["commands"][-1]
    assert receipt["provenance"] == "harness_exec"
    assert receipt["argv"][1:] == ["-c", "print('receipt-ok')"]
    assert receipt["started_at"] <= receipt["finished_at"]
    assert receipt["stdout_sha256"]
    assert (run_dir / receipt["stdout_ref"]).read_text(encoding="utf-8").strip() == "receipt-ok"


def test_harness_mode_rejects_post_hoc_external_receipt(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path, "approved")
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["execution_evidence"] = "harness_v1"
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    run_dir = init_run(capsule, "external", "agent")
    record_read(run_dir, "docs/required.md", "required")
    record_command(run_dir, "pytest focused", 0, acceptance_id="focused")
    record_command(run_dir, "pytest protected", 0, acceptance_id="protected")
    record_changed_files(run_dir, ["src/allowed.py"])

    errors = RUN_MANIFEST.completion_errors(RUN_MANIFEST.load_manifest(run_dir))
    assert any("authoritative harness receipt missing: focused" in item for item in errors)


def test_red_green_requires_order_patterns_green_and_state_change(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    capsule = make_capsule(tmp_path / "capsule", "approved")
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["execution_evidence"] = "harness_v1"
    contract["change_audit"] = "workspace_git_v1"
    contract["acceptance"] = [
        {
            "id": "tdd",
            "type": "red_green",
            "red": {"expectedExit": "nonzero", "requiredFailurePatterns": ["EXPECTED_DEFECT"]},
            "green": {"expectedExit": 0},
        }
    ]
    contract["required_inputs"] = []
    contract["allowed_paths"] = ["allowed.txt"]
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    run_dir = init_run(capsule, "tdd", "agent", workspace=workspace)
    RUN_MANIFEST.execute_command(
        run_dir, "tdd", workspace,
        [sys.executable, "-c", "import sys; print('EXPECTED_DEFECT'); sys.exit(1)"], phase="red",
    )
    (workspace / "allowed.txt").write_text("fixed\n", encoding="utf-8")
    RUN_MANIFEST.execute_command(
        run_dir, "tdd", workspace,
        [sys.executable, "-c", "print('green')"], phase="green",
    )
    RUN_MANIFEST.finalize_change_audit(run_dir)

    errors = RUN_MANIFEST.completion_errors(RUN_MANIFEST.load_manifest(run_dir))
    assert errors == []
    finish_run(run_dir, "qualified_complete")
    assert RUN_MANIFEST.load_manifest(run_dir)["status"] == "qualified_complete"


def test_observation_conflict_is_reported_and_blocks_completion(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path, "approved")
    run_dir = init_run(capsule, "conflict", "agent")
    record_command(run_dir, "node e2e.cjs", 1, acceptance_id="focused")
    RUN_MANIFEST.record_observation(run_dir, "focused", "pass", "aligned and green")

    data = RUN_MANIFEST.load_manifest(run_dir)
    assert data["evidence_conflicts"][0]["acceptance_id"] == "focused"
    RUN_MANIFEST.render_report(run_dir, data)
    report = (run_dir / "report.md").read_text(encoding="utf-8")
    assert "Evidence Conflicts" in report
    assert "receipt exit 1" in report


def test_noncompletion_finish_still_finalizes_change_audit(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    capsule = make_capsule(tmp_path / "capsule", "approved")
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["allowed_paths"] = ["allowed.txt"]
    contract["change_audit"] = "workspace_git_v1"
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    run_dir = init_run(capsule, "partial-audit", "agent", workspace=workspace)
    (workspace / "allowed.txt").write_text("partial-change\n", encoding="utf-8")
    record_issue(run_dir, "execution_incomplete", "acceptance", "focused", "paused")

    finish_run(run_dir, "partial")

    audit = RUN_MANIFEST.load_manifest(run_dir)["change_audit"]
    assert audit["changedDuringRun"] == ["allowed.txt"]
    assert audit["changeAuditIncomplete"] is False
    data = RUN_MANIFEST.load_manifest(run_dir)
    assert any("acceptance receipt missing: focused" in item for item in data["completion_gate_findings"])
    assert "Completion Gate Findings" in (run_dir / "report.md").read_text(encoding="utf-8")


def test_noncompletion_audit_records_outside_allowed_paths(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    capsule = make_capsule(tmp_path / "capsule", "approved")
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["allowed_paths"] = ["allowed.txt"]
    contract["change_audit"] = "workspace_git_v1"
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    run_dir = init_run(capsule, "outside-partial", "agent", workspace=workspace)
    (workspace / "preexisting.txt").write_text("unauthorized change\n", encoding="utf-8")
    record_issue(run_dir, "execution_incomplete", "acceptance", "focused", "paused")

    finish_run(run_dir, "partial")

    audit = RUN_MANIFEST.load_manifest(run_dir)["change_audit"]
    assert audit["outsideAllowedPaths"] == ["preexisting.txt"]


def test_exec_records_launch_failure_instead_of_losing_command(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    capsule = make_capsule(tmp_path / "capsule", "approved")
    run_dir = init_run(capsule, "launch-failure", "agent", workspace=workspace)

    exit_code = RUN_MANIFEST.execute_command(
        run_dir, "focused", workspace, ["definitely-not-a-real-capsule-command"]
    )

    receipt = RUN_MANIFEST.load_manifest(run_dir)["commands"][-1]
    assert exit_code == 127
    assert receipt["exit_code"] == 127
    assert "not-a-real-capsule-command" in (run_dir / receipt["stderr_ref"]).read_text(encoding="utf-8")


def test_projection_uses_harness_stdout_json_and_detects_pollution(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    capsule = make_capsule(tmp_path / "capsule", "approved")
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["execution_evidence"] = "harness_v1"
    contract["required_inputs"] = []
    contract["acceptance"] = [{
        "id": "projection",
        "type": "projection",
        "selectedPath": "create",
        "mustInclude": ["ev-create"],
        "mustExclude": ["ev-414"],
    }]
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    run_dir = init_run(capsule, "projection", "agent", workspace=workspace)
    RUN_MANIFEST.execute_command(
        run_dir, "projection", workspace,
        [sys.executable, "-c", "import json; print(json.dumps({'observed':['ev-create','ev-414']}))"],
    )
    record_changed_files(run_dir, [])

    errors = RUN_MANIFEST.completion_errors(RUN_MANIFEST.load_manifest(run_dir), run_dir)
    assert any("excluded values present" in item for item in errors)


def test_state_transition_uses_harness_stdout_json(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    capsule = make_capsule(tmp_path / "capsule", "approved")
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["execution_evidence"] = "harness_v1"
    contract["required_inputs"] = []
    contract["acceptance"] = [{
        "id": "singleton",
        "type": "state_transition",
        "before": {"windowCount": 1},
        "action": "click twice",
        "after": {"windowCount": 1, "focused": True},
    }]
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    payload = {
        "before": {"windowCount": 1},
        "action": "click twice",
        "after": {"windowCount": 1, "focused": True, "identity": "detail-1"},
    }
    run_dir = init_run(capsule, "transition", "agent", workspace=workspace)
    RUN_MANIFEST.execute_command(
        run_dir, "singleton", workspace,
        [sys.executable, "-c", f"import json; print(json.dumps({payload!r}))"],
    )
    record_changed_files(run_dir, [])

    errors = RUN_MANIFEST.completion_errors(RUN_MANIFEST.load_manifest(run_dir), run_dir)
    assert errors == []


def test_execution_context_note_is_supported(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path, "approved")
    run_dir = init_run(capsule, "context", "agent")
    record_note(run_dir, "execution_context", "pre-harness command failed")
    assert RUN_MANIFEST.load_manifest(run_dir)["notes"]["execution_context"] == [
        "pre-harness command failed"
    ]


def test_failed_receipt_can_be_explained_but_not_removed(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    capsule = make_capsule(tmp_path / "capsule", "approved")
    run_dir = init_run(capsule, "explain", "agent", workspace=workspace)
    RUN_MANIFEST.execute_command(
        run_dir, "focused", workspace,
        [sys.executable, "-c", "import sys; sys.exit(1)"],
    )
    failed_receipt = RUN_MANIFEST.load_manifest(run_dir)["commands"][-1]
    receipt_before = json.dumps(failed_receipt, sort_keys=True)
    RUN_MANIFEST.explain_command(
        run_dir, failed_receipt["receipt_id"], "failure reproduced stale assertion before rerun"
    )

    data = RUN_MANIFEST.load_manifest(run_dir)
    assert len(data["commands"]) == 1
    assert data["commands"][0]["exit_code"] == 1
    assert json.dumps(data["commands"][0], sort_keys=True) == receipt_before
    assert data["receipt_annotations"][0]["receipt_id"] == failed_receipt["receipt_id"]
    assert data["receipt_annotations"][0]["text"].startswith("failure reproduced")


def test_exec_fingerprint_uses_manifest_workspace_not_subdir_workdir(tmp_path: Path) -> None:
    """Receipt fingerprints must follow manifest workspace root even when exec workdir is a subdir."""
    workspace = make_git_workspace(tmp_path)
    subdir = workspace / "pkg"
    subdir.mkdir()
    (subdir / "product.py").write_text("broken\n", encoding="utf-8")
    git(workspace, "add", "pkg/product.py")
    git(workspace, "commit", "-qm", "add product")

    capsule = make_capsule(tmp_path / "capsule", "approved")
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["execution_evidence"] = "harness_v1"
    contract["change_audit"] = "workspace_git_v1"
    contract["required_inputs"] = []
    contract["allowed_paths"] = ["pkg/product.py"]
    contract["acceptance"] = [
        {
            "id": "tdd",
            "type": "red_green",
            "red": {"expectedExit": "nonzero", "requiredFailurePatterns": ["DUPLICATE_WINDOW"]},
            "green": {"expectedExit": 0},
        }
    ]
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    run_dir = init_run(capsule, "subdir-fp", "agent", workspace=workspace)

    RUN_MANIFEST.execute_command(
        run_dir,
        "tdd",
        subdir,  # intentional: command workdir is a subdirectory
        [sys.executable, "-c", "import sys; print('DUPLICATE_WINDOW'); sys.exit(1)"],
        phase="red",
    )
    (subdir / "product.py").write_text("fixed\n", encoding="utf-8")
    RUN_MANIFEST.execute_command(
        run_dir,
        "tdd",
        subdir,
        [sys.executable, "-c", "print('green')"],
        phase="green",
    )
    RUN_MANIFEST.finalize_change_audit(run_dir)

    data = RUN_MANIFEST.load_manifest(run_dir)
    red = data["commands"][0]
    green = data["commands"][1]
    assert red["workspace_state_after"] != green["workspace_state_before"]
    assert RUN_MANIFEST.completion_errors(data, run_dir) == []


def test_mtime_only_dirty_file_not_in_changed_during_run(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    capsule = make_capsule(tmp_path / "capsule", "approved")
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["allowed_paths"] = ["allowed.txt"]
    contract["change_audit"] = "workspace_git_v1"
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")

    (workspace / "allowed.txt").write_text("same-bytes\n", encoding="utf-8")
    run_dir = init_run(capsule, "mtime-only", "agent", workspace=workspace)

    target = workspace / "allowed.txt"
    original = target.read_bytes()
    # Flip mtime without changing content SHA.
    os.utime(target, ns=(target.stat().st_atime_ns + 10_000_000, target.stat().st_mtime_ns + 10_000_000))
    assert target.read_bytes() == original

    RUN_MANIFEST.finalize_change_audit(run_dir)
    audit = RUN_MANIFEST.load_manifest(run_dir)["change_audit"]
    assert "allowed.txt" not in (audit.get("changedDuringRun") or [])


def test_status_or_size_metadata_drift_without_sha_change_is_not_content_change(tmp_path: Path) -> None:
    before = {"status": " M", "exists": True, "sha256": "abc", "mtime_ns": 1, "size": 3}
    after = {"status": "M ", "exists": True, "sha256": "abc", "mtime_ns": 999, "size": 4}
    assert RUN_MANIFEST.file_content_changed(before, after) is False
    assert RUN_MANIFEST.file_content_changed(None, {"exists": True, "sha256": "abc"}) is True
    assert RUN_MANIFEST.file_content_changed({"exists": True, "sha256": "abc"}, None) is True
    assert RUN_MANIFEST.file_content_changed(
        {"exists": True, "sha256": "abc"},
        {"exists": True, "sha256": "def"},
    ) is True
    # Clean tracked delete: absent from dirty → dirty missing.
    assert RUN_MANIFEST.file_content_changed(None, {"exists": False, "sha256": None}) is True


def test_create_modify_delete_content_enter_changed_during_run(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    capsule = make_capsule(tmp_path / "capsule", "approved")
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["allowed_paths"] = ["allowed.txt", "created.txt", "deleted.txt"]
    contract["change_audit"] = "workspace_git_v1"
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")

    (workspace / "deleted.txt").write_text("gone-soon\n", encoding="utf-8")
    git(workspace, "add", "deleted.txt")
    git(workspace, "commit", "-qm", "track deleted")

    run_dir = init_run(capsule, "content-ops", "agent", workspace=workspace)
    (workspace / "allowed.txt").write_text("modified\n", encoding="utf-8")
    (workspace / "created.txt").write_text("new\n", encoding="utf-8")
    (workspace / "deleted.txt").unlink()

    RUN_MANIFEST.finalize_change_audit(run_dir)
    changed = set(RUN_MANIFEST.load_manifest(run_dir)["change_audit"]["changedDuringRun"])
    assert "allowed.txt" in changed
    assert "created.txt" in changed
    assert "deleted.txt" in changed


def test_outside_allowlist_content_change_still_captured(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    capsule = make_capsule(tmp_path / "capsule", "approved")
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["allowed_paths"] = ["allowed.txt"]
    contract["change_audit"] = "workspace_git_v1"
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")

    run_dir = init_run(capsule, "outside-content", "agent", workspace=workspace)
    (workspace / "preexisting.txt").write_text("unauthorized-content\n", encoding="utf-8")
    RUN_MANIFEST.finalize_change_audit(run_dir)

    audit = RUN_MANIFEST.load_manifest(run_dir)["change_audit"]
    assert "preexisting.txt" in audit["changedDuringRun"]
    assert audit["outsideAllowedPaths"] == ["preexisting.txt"]


def test_exec_without_manifest_workspace_does_not_forge_fingerprint(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path / "capsule", "approved")
    run_dir = init_run(capsule, "no-workspace", "agent", workspace=None)
    workdir = tmp_path / "cwd"
    workdir.mkdir()
    exit_code = RUN_MANIFEST.execute_command(
        run_dir,
        "focused",
        workdir,
        [sys.executable, "-c", "print('ok')"],
    )
    assert exit_code == 0
    receipt = RUN_MANIFEST.load_manifest(run_dir)["commands"][-1]
    # Explicit incomplete: never emit a lookalike empty-state SHA fingerprint.
    assert receipt["workspace_state_before"] is None
    assert receipt["workspace_state_after"] is None
    assert receipt["workspace_state_error"] == "workspace not supplied"


def test_incomplete_workspace_receipts_cannot_satisfy_red_green_gate(tmp_path: Path) -> None:
    """Two no-workspace receipts must not count as valid red/green workspace evidence."""
    capsule = make_capsule(tmp_path / "capsule", "approved")
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["execution_evidence"] = "harness_v1"
    contract["change_audit"] = "workspace_git_v1"
    contract["required_inputs"] = []
    contract["allowed_paths"] = ["allowed.txt"]
    contract["acceptance"] = [
        {
            "id": "tdd",
            "type": "red_green",
            "red": {"expectedExit": "nonzero", "requiredFailurePatterns": ["DUPLICATE_WINDOW"]},
            "green": {"expectedExit": 0},
        }
    ]
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    run_dir = init_run(capsule, "no-ws-rg", "agent", workspace=None)
    workdir = tmp_path / "cwd"
    workdir.mkdir()

    RUN_MANIFEST.execute_command(
        run_dir,
        "tdd",
        workdir,
        [sys.executable, "-c", "import sys; print('DUPLICATE_WINDOW'); sys.exit(1)"],
        phase="red",
    )
    RUN_MANIFEST.execute_command(
        run_dir,
        "tdd",
        workdir,
        [sys.executable, "-c", "print('green')"],
        phase="green",
    )
    data = RUN_MANIFEST.load_manifest(run_dir)
    red, green = data["commands"][0], data["commands"][1]
    assert red["workspace_state_error"] == "workspace not supplied"
    assert green["workspace_state_error"] == "workspace not supplied"
    errors = RUN_MANIFEST.completion_errors(data, run_dir)
    assert any("workspace fingerprint incomplete" in err for err in errors)
    assert any("tdd" in err for err in errors)


def test_with_workspace_receipt_still_emits_fingerprint_strings(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    capsule = make_capsule(tmp_path / "capsule", "approved")
    run_dir = init_run(capsule, "with-ws", "agent", workspace=workspace)
    exit_code = RUN_MANIFEST.execute_command(
        run_dir,
        "focused",
        workspace,
        [sys.executable, "-c", "print('ok')"],
    )
    assert exit_code == 0
    receipt = RUN_MANIFEST.load_manifest(run_dir)["commands"][-1]
    assert isinstance(receipt["workspace_state_before"], str)
    assert isinstance(receipt["workspace_state_after"], str)
    assert len(receipt["workspace_state_before"]) == 64
    assert len(receipt["workspace_state_after"]) == 64
    assert "workspace_state_error" not in receipt or receipt.get("workspace_state_error") in (None, "")


def test_init_records_harness_identity_and_receipts_reference_it(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    capsule = make_capsule(tmp_path / "capsule", "approved")
    run_dir = init_run(capsule, "identity", "agent", workspace=workspace)
    data = RUN_MANIFEST.load_manifest(run_dir)
    identity = data["harness_identity"]
    expected_sha = hashlib.sha256(SCRIPT_PATH.read_bytes()).hexdigest()
    assert identity["schema"] == "harness_v1"
    assert identity["run_manifest_sha256"] == expected_sha
    assert identity["python_version"] == sys.version
    assert identity["captured_at"]

    RUN_MANIFEST.execute_command(
        run_dir, "focused", workspace, [sys.executable, "-c", "print('ok')"]
    )
    receipt = RUN_MANIFEST.load_manifest(run_dir)["commands"][-1]
    assert receipt["harness_identity_sha256"] == expected_sha


def test_inspect_data_file_records_object_sha_without_source_path(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path / "capsule", "approved")
    run_dir = init_run(capsule, "inspect-file", "agent")
    payload_path = tmp_path / "payload with spaces.json"
    payload_path.write_text('{"selector":"pre_fix","count":1}', encoding="utf-8")

    RUN_MANIFEST.record_inspection_input(
        run_dir,
        acceptance_id="focused",
        result="pass",
        data_file=payload_path,
    )

    receipt = RUN_MANIFEST.load_manifest(run_dir)["inspections"][-1]
    assert receipt["data"] == {"selector": "pre_fix", "count": 1}
    assert receipt["data_input_mode"] == "file"
    assert receipt["data_sha256"] == hashlib.sha256(payload_path.read_bytes()).hexdigest()
    assert "payload with spaces" not in json.dumps(receipt)


def test_inspect_inputs_are_mutually_exclusive_and_require_json_object(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path / "capsule", "approved")
    run_dir = init_run(capsule, "inspect-invalid", "agent")
    payload_path = tmp_path / "payload.json"
    payload_path.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="exactly one"):
        RUN_MANIFEST.record_inspection_input(
            run_dir, "focused", "pass", data_json="{}", data_file=payload_path
        )
    with pytest.raises(ValueError, match="JSON object"):
        RUN_MANIFEST.record_inspection_input(run_dir, "focused", "pass", data_file=payload_path)


def test_precheck_is_read_only_and_failed_precondition_blocks_init(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    subject = workspace / "selector.subject.json"
    subject.write_text('{"selector":"post_fix","extra":1}', encoding="utf-8")
    capsule = make_capsule(tmp_path / "capsule", "approved")
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["preconditions"] = [{
        "id": "selector-start",
        "type": "json_equals",
        "path": "selector.subject.json",
        "expected": {"selector": "pre_fix"},
    }]
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    before = {p.relative_to(workspace).as_posix(): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}

    result = RUN_MANIFEST.precheck_capsule(capsule, workspace)

    after = {p.relative_to(workspace).as_posix(): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
    assert result["status"] == "fail"
    assert result["checks"][0]["id"] == "selector-start"
    assert before == after
    with pytest.raises(ValueError, match="precondition failed"):
        init_run(capsule, "must-not-start", "agent", workspace=workspace)
    assert not (capsule / "runs" / "must-not-start").exists()


def test_precheck_passes_on_expected_subset_without_modifying_subject(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    subject = workspace / "selector.subject.json"
    subject.write_text('{"selector":"pre_fix","extra":1}', encoding="utf-8")
    capsule = make_capsule(tmp_path / "capsule", "approved")
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["preconditions"] = [{
        "id": "selector-start",
        "type": "json_equals",
        "path": "selector.subject.json",
        "expected": {"selector": "pre_fix"},
    }]
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    original = subject.read_bytes()
    assert RUN_MANIFEST.precheck_capsule(capsule, workspace)["status"] == "pass"
    assert subject.read_bytes() == original
    run_dir = init_run(capsule, "starts", "agent", workspace=workspace)
    assert run_dir.is_dir()


def test_legacy_capsule_without_new_fields_keeps_legacy_modes(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path, "approved")
    run_dir = init_run(capsule, "legacy", "agent")
    data = RUN_MANIFEST.load_manifest(run_dir)
    assert data["contract_snapshot"]["execution_evidence"] == "legacy_external"
    assert data["contract_snapshot"]["change_audit"] == "legacy_manual"
    assert data["artifact_bindings"] == {}


def configure_artifacts(capsule: Path, workspace: Path, baseline: int = 1) -> None:
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["baseline"] = baseline
    result_pattern = str(workspace / f"results-v{baseline}" / "**")
    contract["allowed_paths"] = [result_pattern]
    contract["artifacts"] = {
        "results_root": {
            "value": str(workspace / "results-v{baseline}"),
            "env": "TASK_CAPSULE_RESULTS_ROOT",
        },
        "run_baseline": {"value": "{baseline}", "env": "TASK_CAPSULE_BASELINE", "kind": "value"},
    }
    contract_path.write_text(yaml.safe_dump(contract, sort_keys=False), encoding="utf-8")


def test_artifact_bindings_are_frozen_in_manifest_and_injected_into_exec(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = make_git_workspace(tmp_path)
    capsule = make_capsule(tmp_path / "capsule", "approved")
    configure_artifacts(capsule, workspace, baseline=9)
    monkeypatch.setenv("TASK_CAPSULE_RESULTS_ROOT", "C:/attacker-controlled")

    run_dir = init_run(capsule, "artifacts", "agent", workspace=workspace)
    data = RUN_MANIFEST.load_manifest(run_dir)
    expected_root = str(workspace / "results-v9")
    assert data["artifact_bindings"]["TASK_CAPSULE_RESULTS_ROOT"] == expected_root
    assert data["artifact_bindings"]["TASK_CAPSULE_BASELINE"] == "9"

    RUN_MANIFEST.execute_command(
        run_dir,
        "focused",
        workspace,
        [
            sys.executable,
            "-c",
            "import json,os; print(json.dumps({'root':os.environ['TASK_CAPSULE_RESULTS_ROOT'],'baseline':os.environ['TASK_CAPSULE_BASELINE']}))",
        ],
    )
    receipt = RUN_MANIFEST.load_manifest(run_dir)["commands"][-1]
    output = json.loads((run_dir / receipt["stdout_ref"]).read_text(encoding="utf-8"))
    assert output == {"root": expected_root, "baseline": "9"}
    assert receipt["injected_artifacts"] == {
        "TASK_CAPSULE_BASELINE": "9",
        "TASK_CAPSULE_RESULTS_ROOT": expected_root,
    }


def test_artifact_binding_rejects_unapproved_token_and_outside_path(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    capsule = make_capsule(tmp_path / "capsule", "approved")
    configure_artifacts(capsule, workspace, baseline=9)
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["artifacts"]["results_root"]["value"] = str(workspace / "results-{workspace}")
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    with pytest.raises(ValueError, match="unsupported artifact token"):
        init_run(capsule, "bad-token", "agent", workspace=workspace)

    contract["artifacts"]["results_root"]["value"] = str(tmp_path / "outside-v{baseline}")
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    with pytest.raises(ValueError, match="outside allowed_paths"):
        init_run(capsule, "outside-artifact", "agent", workspace=workspace)


def test_artifact_binding_requires_approved_baseline(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    capsule = make_capsule(tmp_path / "capsule", "draft")
    configure_artifacts(capsule, workspace, baseline=3)
    with pytest.raises(ValueError, match="approved baseline"):
        init_run(capsule, "draft-artifact", "agent", workspace=workspace)


def test_artifact_baseline_changes_without_harness_source_change(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    capsule9 = make_capsule(tmp_path / "capsule9", "approved")
    capsule10 = make_capsule(tmp_path / "capsule10", "approved")
    configure_artifacts(capsule9, workspace, baseline=9)
    configure_artifacts(capsule10, workspace, baseline=10)
    script_sha = hashlib.sha256(SCRIPT_PATH.read_bytes()).hexdigest()
    run9 = init_run(capsule9, "b9", "agent", workspace=workspace)
    run10 = init_run(capsule10, "b10", "agent", workspace=workspace)
    assert RUN_MANIFEST.load_manifest(run9)["artifact_bindings"]["TASK_CAPSULE_RESULTS_ROOT"].endswith("results-v9")
    assert RUN_MANIFEST.load_manifest(run10)["artifact_bindings"]["TASK_CAPSULE_RESULTS_ROOT"].endswith("results-v10")
    assert hashlib.sha256(SCRIPT_PATH.read_bytes()).hexdigest() == script_sha


def test_successful_wrong_command_cannot_satisfy_approved_acceptance(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path / "capsule", "approved")
    run_dir = init_run(capsule, "wrong-command", "agent")
    record_read(run_dir, "docs/required.md", "required")
    record_command(run_dir, "python -c pass", 0, acceptance_id="focused")
    record_command(run_dir, "pytest protected", 0, acceptance_id="protected")
    record_changed_files(run_dir, ["src/allowed.py"])
    with pytest.raises(ValueError, match="acceptance command mismatch"):
        finish_run(run_dir, "qualified_complete")


def test_tampered_harness_output_is_rejected(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    capsule = make_capsule(tmp_path / "capsule", "approved")
    run_dir = init_run(capsule, "tampered", "agent", workspace=workspace)
    RUN_MANIFEST.execute_command(
        run_dir, "focused", workspace,
        [sys.executable, "-c", "print('original')"],
    )
    receipt = RUN_MANIFEST.load_manifest(run_dir)["commands"][-1]
    (run_dir / receipt["stdout_ref"]).write_text("forged\n", encoding="utf-8")
    assert any("receipt output hash mismatch" in item for item in RUN_MANIFEST.completion_errors(
        RUN_MANIFEST.load_manifest(run_dir), run_dir
    ))


def test_relative_artifact_cannot_escape_workspace_allowlist(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    capsule = make_capsule(tmp_path / "capsule", "approved")
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["allowed_paths"] = [str(workspace / "results-v1" / "**")]
    contract["artifacts"] = {
        "results": {"value": "../outside-v{baseline}", "env": "TASK_CAPSULE_RESULTS"}
    }
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    with pytest.raises(ValueError, match="outside allowed_paths"):
        init_run(capsule, "relative-escape", "agent", workspace=workspace)


def test_separatorless_artifact_defaults_to_path_and_cannot_bypass_allowlist(tmp_path: Path) -> None:
    workspace = make_git_workspace(tmp_path)
    capsule = make_capsule(tmp_path / "capsule", "approved")
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["allowed_paths"] = [str(workspace / "results-v1" / "**")]
    contract["artifacts"] = {
        "outside": {"value": "outside-v{baseline}", "env": "TASK_OUT"}
    }
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    with pytest.raises(ValueError, match="outside allowed_paths"):
        init_run(capsule, "separatorless", "agent", workspace=workspace)
