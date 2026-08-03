import importlib.util
from pathlib import Path


SCRIPT_PATH = Path(__file__).parents[1] / "scripts" / "run_manifest.py"
SPEC = importlib.util.spec_from_file_location("run_manifest_finalizer", SCRIPT_PATH)
assert SPEC and SPEC.loader
RUN_MANIFEST = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUN_MANIFEST)

print("finalizer-byte-phase-selection-missing")


def receipt(receipt_id: str, phase: str, started: str, finished: str, exit_code: int) -> dict:
    return {
        "receipt_id": receipt_id,
        "acceptance_id": "focused",
        "provenance": "harness_exec",
        "phase": phase,
        "started_at": started,
        "finished_at": finished,
        "exit_code": exit_code,
        "workspace_state_before": f"before-{receipt_id}",
        "workspace_state_after": f"after-{receipt_id}",
    }


def test_receipt_output_decodes_invalid_utf8_without_changing_raw_bytes(tmp_path: Path) -> None:
    raw = b"environment failure: \xbf\r\n"
    output = tmp_path / "red.stdout.txt"
    output.write_bytes(raw)
    item = {"receipt_id": "cmd-001", "stdout_ref": output.name}

    decoded = RUN_MANIFEST.receipt_output(tmp_path, item)

    assert "environment failure" in decoded, "finalizer-byte-phase-selection-missing"
    assert "\ufffd" in decoded, "finalizer-byte-phase-selection-missing"
    assert output.read_bytes() == raw


def test_selects_latest_green_and_latest_preceding_red() -> None:
    receipts = [
        receipt("cmd-001", "red", "01", "02", 1),
        receipt("cmd-002", "red", "03", "04", 1),
        receipt("cmd-003", "green", "05", "06", 0),
        receipt("cmd-004", "green", "07", "08", 0),
    ]

    red, green = RUN_MANIFEST.select_red_green_receipts(receipts)

    assert red["receipt_id"] == "cmd-002", "finalizer-byte-phase-selection-missing"
    assert green["receipt_id"] == "cmd-004", "finalizer-byte-phase-selection-missing"


def test_red_after_latest_green_is_not_selected() -> None:
    receipts = [
        receipt("cmd-001", "green", "01", "02", 0),
        receipt("cmd-002", "red", "03", "04", 1),
    ]

    red, green = RUN_MANIFEST.select_red_green_receipts(receipts)

    assert red is None, "finalizer-byte-phase-selection-missing"
    assert green["receipt_id"] == "cmd-001"


def test_explained_receipt_remains_in_history() -> None:
    receipts = [
        {
            **receipt("cmd-001", "red", "01", "02", 1),
            "explanation": "environment-only failure",
        },
        receipt("cmd-002", "red", "03", "04", 1),
        receipt("cmd-003", "green", "05", "06", 0),
    ]

    red, green = RUN_MANIFEST.select_red_green_receipts(receipts)

    assert len(receipts) == 3
    assert receipts[0]["receipt_id"] == "cmd-001"
    assert red["receipt_id"] == "cmd-002", "finalizer-byte-phase-selection-missing"
    assert green["receipt_id"] == "cmd-003"
