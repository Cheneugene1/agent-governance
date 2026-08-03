import importlib.util
from pathlib import Path

import yaml
import json
import pytest


SCRIPT_PATH = Path(__file__).parents[1] / "scripts" / "capsule_tool.py"
SPEC = importlib.util.spec_from_file_location("capsule_tool", SCRIPT_PATH)
assert SPEC and SPEC.loader
CAPSULE_TOOL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CAPSULE_TOOL)


def make_capsule(path: Path) -> Path:
    path.mkdir()
    (path / "runs").mkdir()
    (path / "TASK.md").write_text(
        "# Task\n\nBaseline: 2\n\n## Goal\nFix it\n\n## In Scope\nA\n\n"
        "## Out of Scope\nB\n\n## Authority\nUser\n\n## Read Routes\nNone\n\n"
        "## Baseline Change Rule\nRevise\n",
        encoding="utf-8",
    )
    (path / "contract.yaml").write_text(
        yaml.safe_dump(
            {
                "id": "task",
                "baseline": 2,
                "status": "approved",
                "objective": "fix it",
                "allowed_paths": ["src/a.py"],
                "forbidden": ["no network"],
                "acceptance": [{"id": "check", "run": "pytest"}],
                "claim_limits": {"may_claim": [], "must_not_claim": []},
                "authority": ["user"],
                "required_inputs": [],
                "optional_inputs": [],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    return path


def test_revise_creates_new_immutable_baseline_and_semantic_diff(tmp_path: Path) -> None:
    old = make_capsule(tmp_path / "baseline-2")
    new = tmp_path / "baseline-3"

    CAPSULE_TOOL.revise(
        old,
        new,
        new_baseline=3,
        allow_paths=["tests/app.static.test.mjs"],
        reason="update stale script-order assertion",
    )

    old_contract = yaml.safe_load((old / "contract.yaml").read_text(encoding="utf-8"))
    new_contract = yaml.safe_load((new / "contract.yaml").read_text(encoding="utf-8"))
    diff = CAPSULE_TOOL.read_json(new / "runs" / "baseline-diff.json")
    assert old_contract["allowed_paths"] == ["src/a.py"]
    assert new_contract["baseline"] == 3
    assert new_contract["allowed_paths"] == ["src/a.py", "tests/app.static.test.mjs"]
    assert diff["supersedes"] == "task@2"
    assert diff["addedAllowedPaths"] == ["tests/app.static.test.mjs"]
    assert diff["removedConstraints"] == []
    assert diff["changedAcceptance"] == []
    assert diff["semanticScopeChanged"] is False


def test_validate_rejects_replacement_character_and_control_characters(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path / "capsule")
    task = capsule / "TASK.md"
    task.write_text(task.read_text(encoding="utf-8") + "bad: \ufffd\x01\n", encoding="utf-8")

    output = CAPSULE_TOOL.validate(capsule)

    codes = {item["code"] for item in output["issues"]}
    assert "replacement_character" in codes
    assert "control_character" in codes
    assert output["status"] == "fail"


def test_revise_can_consume_allowed_path_issue_from_run(tmp_path: Path) -> None:
    old = make_capsule(tmp_path / "baseline-2")
    run = old / "runs" / "run-2"
    run.mkdir()
    (run / "manifest.json").write_text(
        json.dumps(
                {
                    "run_id": "run-2",
                    "task_id": "task",
                    "baseline": 2,
                    "status": "baseline_change_required",
                    "baseline_identity_sha256": CAPSULE_TOOL.baseline_identity(old),
                "issues": [
                    {
                        "type": "baseline_change_required",
                        "field": "allowed_paths",
                        "requested_value": "tests/app.static.test.mjs",
                        "reason": "update stale assertion",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    new = tmp_path / "baseline-3"
    CAPSULE_TOOL.revise(old, new, new_baseline=3, allow_paths=[], reason=None, from_run=run)

    contract = yaml.safe_load((new / "contract.yaml").read_text(encoding="utf-8"))
    diff = CAPSULE_TOOL.read_json(new / "runs" / "baseline-diff.json")
    assert "tests/app.static.test.mjs" in contract["allowed_paths"]
    assert diff["sourceRun"] == "run-2"
    assert diff["reason"] == "update stale assertion"


def test_validate_accepts_typed_red_green_projection_and_state_transition(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path / "typed")
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["execution_evidence"] = "harness_v1"
    contract["change_audit"] = "workspace_git_v1"
    contract["acceptance"] = [
        {
            "id": "tdd",
            "type": "red_green",
            "red": {"expectedExit": "nonzero", "requiredFailurePatterns": ["wrong path"]},
            "green": {"expectedExit": 0},
        },
        {
            "id": "isolation",
            "type": "projection",
            "selectedPath": "create",
            "mustInclude": ["ev-create"],
            "mustExclude": ["ev-414", "concept-only"],
        },
        {
            "id": "singleton",
            "type": "state_transition",
            "before": {"windowCount": 1},
            "action": "click view evidence twice",
            "after": {"windowCount": 1, "focused": True},
        },
    ]

    contract_path.write_text(yaml.safe_dump(contract, sort_keys=False), encoding="utf-8")
    output = CAPSULE_TOOL.validate(capsule)
    assert output["status"] == "pass"


def test_validate_rejects_malformed_red_green_contract(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path / "bad-red-green")
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["acceptance"] = [{"id": "fake-red", "type": "red_green", "green": {"expectedExit": 0}}]
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")

    output = CAPSULE_TOOL.validate(capsule)
    assert output["status"] == "fail"
    assert any(item["code"] == "invalid_red_green" for item in output["issues"])


def test_plan_revision_is_read_only_and_separates_mechanical_from_semantic(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path / "baseline-2")
    run = capsule / "runs" / "change-run"
    run.mkdir()
    manifest = {
        "run_id": "change-run",
        "task_id": "task",
        "baseline": 2,
        "status": "baseline_change_required",
        "baseline_identity_sha256": CAPSULE_TOOL.baseline_identity(capsule),
        "issues": [
            {
                "type": "baseline_change_required",
                "field": "allowed_paths",
                "requested_value": "tests/new.py",
                "reason": "test must change",
            },
            {
                "type": "baseline_change_required",
                "field": "acceptance",
                "requested_value": "add singleton transition",
                "reason": "completion semantics changed",
            },
        ],
    }
    (run / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    before = {p.relative_to(capsule).as_posix(): p.read_bytes() for p in capsule.rglob("*") if p.is_file()}

    plan = CAPSULE_TOOL.plan_revision(capsule, run)

    after = {p.relative_to(capsule).as_posix(): p.read_bytes() for p in capsule.rglob("*") if p.is_file()}
    assert before == after
    assert plan["sourceBaseline"] == 2
    assert plan["safeMechanicalChanges"][0]["field"] == "allowed_paths"
    semantic = next(item for item in plan["requestedChanges"] if item["field"] == "acceptance")
    assert semantic["automatic"] is False
    assert semantic["requiredHumanReview"] is True
    assert plan["semanticReviewRequired"] is True


def test_validate_typed_preconditions_and_artifact_bindings(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path / "enhanced")
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["baseline"] = 4
    contract["allowed_paths"] = [r"F:\results\task-v4\**"]
    contract["preconditions"] = [{
        "id": "selector-start",
        "type": "json_equals",
        "path": r"F:\fixtures\selector.json",
        "expected": {"selector": "pre_fix"},
    }]
    contract["artifacts"] = {
        "results_root": {
            "value": r"F:\results\task-v{baseline}",
            "env": "TASK_CAPSULE_RESULTS_ROOT",
        },
        "run_baseline": {"value": "{baseline}", "env": "TASK_CAPSULE_BASELINE", "kind": "value"},
    }
    contract_path.write_text(yaml.safe_dump(contract, sort_keys=False), encoding="utf-8")
    assert CAPSULE_TOOL.validate(capsule)["status"] == "pass"


def test_validate_rejects_unsafe_artifact_token_and_bad_precondition(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path / "unsafe")
    contract_path = capsule / "contract.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract["artifacts"] = {
        "results_root": {"value": r"F:\results\{workspace}", "env": "TASK_CAPSULE_RESULTS_ROOT"}
    }
    contract["preconditions"] = [{"id": "bad", "type": "auto_fix", "path": "x.json"}]
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    output = CAPSULE_TOOL.validate(capsule)
    codes = {item["code"] for item in output["issues"]}
    assert "unsafe_artifact_token" in codes
    assert "invalid_precondition" in codes


def test_revision_plan_rejects_run_from_another_capsule(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path / "capsule")
    run = capsule / "runs" / "foreign"
    run.mkdir()
    (run / "manifest.json").write_text(json.dumps({
        "run_id": "foreign",
        "task_id": "other-task",
        "baseline": 2,
        "status": "baseline_change_required",
        "issues": [],
    }), encoding="utf-8")
    with pytest.raises(ValueError, match="does not belong"):
        CAPSULE_TOOL.plan_revision(capsule, run)


def test_revision_plan_rejects_same_id_and_baseline_with_different_content(tmp_path: Path) -> None:
    capsule = make_capsule(tmp_path / "capsule")
    other = make_capsule(tmp_path / "other")
    (other / "TASK.md").write_text((other / "TASK.md").read_text(encoding="utf-8") + "\nDifferent fact.\n", encoding="utf-8")
    run = capsule / "runs" / "collision"
    run.mkdir()
    (run / "manifest.json").write_text(json.dumps({
        "run_id": "collision",
        "task_id": "task",
        "baseline": 2,
        "baseline_identity_sha256": CAPSULE_TOOL.baseline_identity(other),
        "status": "baseline_change_required",
        "issues": [],
    }), encoding="utf-8")
    with pytest.raises(ValueError, match="does not belong"):
        CAPSULE_TOOL.plan_revision(capsule, run)
