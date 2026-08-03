import importlib.util
import os
import subprocess
from pathlib import Path

import yaml


SCRIPT_PATH = Path(__file__).parents[1] / "scripts" / "run_manifest.py"
SPEC = importlib.util.spec_from_file_location("run_manifest_external_audit", SCRIPT_PATH)
assert SPEC and SPEC.loader
RUN_MANIFEST = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUN_MANIFEST)


def git(workspace: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=workspace, check=True, capture_output=True)


def make_workspace(tmp_path: Path) -> Path:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    git(workspace, "init", "-q")
    git(workspace, "config", "user.email", "tool-plane@example.test")
    git(workspace, "config", "user.name", "Tool Plane Test")
    (workspace / "tracked.txt").write_text("base\n", encoding="utf-8")
    git(workspace, "add", ".")
    git(workspace, "commit", "-qm", "base")
    return workspace


def make_capsule(tmp_path: Path, allowed_paths: list[str]) -> Path:
    capsule = tmp_path / "capsule"
    capsule.mkdir()
    (capsule / "runs").mkdir()
    (capsule / "TASK.md").write_text("# Task\n", encoding="utf-8")
    contract = {
        "id": "external-audit-test",
        "baseline": 1,
        "status": "approved",
        "execution_evidence": "harness_v1",
        "change_audit": "workspace_git_v1",
        "allowed_paths": allowed_paths,
        "required_inputs": [],
        "acceptance": [],
    }
    (capsule / "contract.yaml").write_text(
        yaml.safe_dump(contract, sort_keys=False), encoding="utf-8"
    )
    return capsule


def require_external_api() -> None:
    assert hasattr(
        RUN_MANIFEST, "snapshot_external_allowed_paths"
    ), "external-allowed-path-change-missing"


def finalize(run_dir: Path) -> dict:
    RUN_MANIFEST.finalize_change_audit(run_dir)
    return RUN_MANIFEST.load_manifest(run_dir)["change_audit"]


def test_external_create_modify_delete_are_separately_captured(tmp_path: Path) -> None:
    require_external_api()
    workspace = make_workspace(tmp_path)
    external = tmp_path / "external"
    external.mkdir()
    modified = external / "modified.txt"
    deleted = external / "deleted.txt"
    modified.write_text("before\n", encoding="utf-8")
    deleted.write_text("before\n", encoding="utf-8")
    capsule = make_capsule(tmp_path, [str(external / "**")])
    run = RUN_MANIFEST.init_run(capsule, "run", "test", workspace)

    modified.write_text("after\n", encoding="utf-8")
    deleted.unlink()
    created = external / "created.txt"
    created.write_text("after\n", encoding="utf-8")
    audit = finalize(run)

    expected = {str(path.resolve()) for path in (modified, deleted, created)}
    assert set(audit["externalAllowedChangedDuringRun"]) == expected
    assert audit["workspaceChangedDuringRun"] == []
    assert set(audit["changedDuringRun"]) == expected
    assert audit["outsideAllowedPaths"] == []
    assert audit["externalAuditIncomplete"] is False


def test_external_mtime_only_drift_is_ignored(tmp_path: Path) -> None:
    require_external_api()
    workspace = make_workspace(tmp_path)
    external = tmp_path / "external"
    external.mkdir()
    target = external / "mtime.txt"
    target.write_text("same\n", encoding="utf-8")
    capsule = make_capsule(tmp_path, [str(external / "**")])
    run = RUN_MANIFEST.init_run(capsule, "run", "test", workspace)

    stat = target.stat()
    os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))
    audit = finalize(run)

    assert audit["externalAllowedChangedDuringRun"] == []
    assert audit["changedDuringRun"] == []


def test_external_exact_missing_then_created_is_captured(tmp_path: Path) -> None:
    require_external_api()
    workspace = make_workspace(tmp_path)
    target = tmp_path / "external" / "created.txt"
    capsule = make_capsule(tmp_path, [str(target)])
    run = RUN_MANIFEST.init_run(capsule, "run", "test", workspace)

    target.parent.mkdir()
    target.write_text("new\n", encoding="utf-8")
    audit = finalize(run)

    assert audit["externalAllowedChangedDuringRun"] == [str(target.resolve())]
    assert audit["externalAuditIncomplete"] is False


def test_external_snapshot_error_fails_closed(tmp_path: Path, monkeypatch) -> None:
    require_external_api()
    workspace = make_workspace(tmp_path)
    external = tmp_path / "external"
    external.mkdir()
    target = external / "blocked.txt"
    target.write_text("before\n", encoding="utf-8")
    capsule = make_capsule(tmp_path, [str(external / "**")])
    run = RUN_MANIFEST.init_run(capsule, "run", "test", workspace)
    original = RUN_MANIFEST.file_state

    def fail_external(path: Path):
        if path.resolve() == target.resolve():
            raise PermissionError("synthetic unreadable external path")
        return original(path)

    monkeypatch.setattr(RUN_MANIFEST, "file_state", fail_external)
    audit = finalize(run)

    assert audit["externalAuditIncomplete"] is True
    assert audit["changeAuditIncomplete"] is True
    assert any("synthetic unreadable" in item for item in audit["externalAuditErrors"])


def test_workspace_outside_change_remains_blocking(tmp_path: Path) -> None:
    require_external_api()
    workspace = make_workspace(tmp_path)
    external = tmp_path / "external"
    external.mkdir()
    capsule = make_capsule(tmp_path, [str(external / "**")])
    run = RUN_MANIFEST.init_run(capsule, "run", "test", workspace)

    (workspace / "tracked.txt").write_text("changed\n", encoding="utf-8")
    audit = finalize(run)

    assert audit["workspaceChangedDuringRun"] == ["tracked.txt"]
    assert audit["externalAllowedChangedDuringRun"] == []
    assert audit["outsideAllowedPaths"] == ["tracked.txt"]


def test_external_pattern_inside_workspace_is_not_double_counted(tmp_path: Path) -> None:
    require_external_api()
    workspace = make_workspace(tmp_path)
    allowed = workspace / "allowed"
    allowed.mkdir()
    capsule = make_capsule(tmp_path, [str(allowed / "**")])
    run = RUN_MANIFEST.init_run(capsule, "run", "test", workspace)

    target = allowed / "created.txt"
    target.write_text("new\n", encoding="utf-8")
    audit = finalize(run)

    assert audit["workspaceChangedDuringRun"] == ["allowed/created.txt"]
    assert audit["externalAllowedChangedDuringRun"] == []
    assert audit["changedDuringRun"] == ["allowed/created.txt"]
