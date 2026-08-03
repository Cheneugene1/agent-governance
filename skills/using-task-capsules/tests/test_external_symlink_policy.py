import importlib.util
from pathlib import Path

import pytest


SCRIPT_PATH = Path(__file__).parents[1] / "scripts" / "run_manifest.py"
SPEC = importlib.util.spec_from_file_location("run_manifest_symlink_policy", SCRIPT_PATH)
assert SPEC and SPEC.loader
RUN_MANIFEST = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUN_MANIFEST)


def mark_symlink(monkeypatch: pytest.MonkeyPatch, link: Path) -> None:
    original_is_symlink = Path.is_symlink
    marked = link.absolute()

    def synthetic_is_symlink(path: Path) -> bool:
        return path.absolute() == marked or original_is_symlink(path)

    monkeypatch.setattr(Path, "is_symlink", synthetic_is_symlink)

    original_file_state = RUN_MANIFEST.file_state

    def reject_target_read(path: Path):
        if path.absolute() == marked:
            raise AssertionError("symlink target was read before rejection")
        return original_file_state(path)

    monkeypatch.setattr(RUN_MANIFEST, "file_state", reject_target_read)


def assert_rejected(snapshot: dict, link: Path) -> None:
    assert snapshot["complete"] is False, "external-symlink-policy-missing"
    assert any(
        str(link.absolute()) in error and "symlink" in error.lower()
        for error in snapshot["errors"]
    ), "external-symlink-policy-missing"


def test_exact_file_symlink_is_rejected_before_target_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    link = tmp_path / "allowed-link.txt"
    link.write_text("synthetic-link\n", encoding="utf-8")
    mark_symlink(monkeypatch, link)

    snapshot = RUN_MANIFEST.snapshot_external_allowed_paths(None, [str(link)])

    assert_rejected(snapshot, link)
    assert snapshot["files"] == {}


def test_double_star_root_symlink_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    link = tmp_path / "allowed-root"
    link.mkdir()
    (link / "secret.txt").write_text("must-not-be-read\n", encoding="utf-8")
    mark_symlink(monkeypatch, link)

    snapshot = RUN_MANIFEST.snapshot_external_allowed_paths(None, [str(link / "**")])

    assert_rejected(snapshot, link)
    assert snapshot["files"] == {}


def test_file_symlink_inside_allowed_tree_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    link = allowed / "linked.txt"
    link.write_text("synthetic-link\n", encoding="utf-8")
    mark_symlink(monkeypatch, link)

    snapshot = RUN_MANIFEST.snapshot_external_allowed_paths(None, [str(allowed / "**")])

    assert_rejected(snapshot, link)
    assert str(link.absolute()) not in snapshot["files"]


def test_directory_symlink_inside_allowed_tree_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    link = allowed / "linked-dir"
    link.mkdir()
    (link / "secret.txt").write_text("must-not-be-read\n", encoding="utf-8")
    mark_symlink(monkeypatch, link)

    snapshot = RUN_MANIFEST.snapshot_external_allowed_paths(None, [str(allowed / "**")])

    assert_rejected(snapshot, link)
    assert str((link / "secret.txt").absolute()) not in snapshot["files"]
