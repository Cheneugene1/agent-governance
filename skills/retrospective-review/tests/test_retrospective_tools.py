import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = SKILL_ROOT / "scripts" / "validate_ledger.py"
RENDERER = SKILL_ROOT / "scripts" / "render_progress_tree.py"
TEMPLATE = SKILL_ROOT / "assets" / "progress-tree-template.html"


def sample_ledger():
    ratings = {
        dimension: {"level": "合格", "evidence": [f"{dimension}-receipt"]}
        for dimension in ("D1", "D2", "D3", "D4", "D5")
    }
    return {
        "version": "1",
        "generated_at": "2026-07-26T12:00:00+08:00",
        "project": "<PROJECT>",
        "stage_axis": ["recovery"],
        "decisions": [
            {
                "id": "D-20260726-01",
                "date": "2026-07-26",
                "stage": "recovery",
                "title": "Choose exact recovery evidence",
                "conflict": "exact bytes versus reconstruction",
                "options": ["exact bytes", "reconstruct"],
                "chosen": "exact bytes",
                "rationale_at_time": "receipt existed",
                "actor": "agent",
                "related_skill": "using-task-capsules",
                "evidence_at_time": ["run-A/cmd-001"],
                "outcome": "validated",
                "outcome_evidence": ["commit abc123"],
                "ratings": ratings,
                "decisive_dimension": "D3",
                "decisive_reason": "recovery risk dominated",
                "overall": "合格",
                "counter_evidence": "bounded search cannot prove global absence",
                "divergence": None,
                "review_status": "blind_reviewed",
                "blind_review_diff": "self-review 合格 -> blind review 合格",
            }
        ],
        "scoreboards": {
            "user": {"模范": 0, "合格": 0, "侥幸": 0, "失误": 0, "unknown": 0},
            "agent": {"模范": 0, "合格": 1, "侥幸": 0, "失误": 0, "unknown": 0},
            "adversarial": {"模范": 0, "合格": 0, "侥幸": 0, "失误": 0, "unknown": 0},
            "skills": {
                "using-task-capsules": {
                    "模范": 0,
                    "合格": 1,
                    "侥幸": 0,
                    "失误": 0,
                    "unknown": 0,
                }
            },
        },
        "divergence_signals": [],
        "unknown_zones": [],
    }


class RetrospectiveToolTests(unittest.TestCase):
    def run_validator(self, payload):
        with tempfile.TemporaryDirectory() as temp:
            ledger_path = Path(temp) / "ledger.json"
            ledger_path.write_text(
                json.dumps(payload, ensure_ascii=False), encoding="utf-8"
            )
            return subprocess.run(
                [sys.executable, str(VALIDATOR), str(ledger_path)],
                text=True,
                capture_output=True,
                encoding="utf-8",
            )

    def test_validator_accepts_utf8_and_windows_paths(self):
        result = self.run_validator(sample_ledger())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"status": "pass"', result.stdout)

    def test_validator_rejects_invalid_blind_review_transition(self):
        payload = sample_ledger()
        payload["decisions"][0]["blind_review_diff"] = None
        result = self.run_validator(payload)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("blind_review_diff", result.stderr)

    def test_validator_rejects_empty_blind_review_diff(self):
        payload = sample_ledger()
        payload["decisions"][0]["blind_review_diff"] = ""
        result = self.run_validator(payload)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("blind_review_diff", result.stderr)

    def test_renderer_produces_self_contained_html(self):
        with tempfile.TemporaryDirectory() as temp:
            ledger_path = Path(temp) / "ledger.json"
            output_path = Path(temp) / "progress-tree.html"
            ledger_path.write_text(
                json.dumps(sample_ledger(), ensure_ascii=False), encoding="utf-8"
            )
            result = subprocess.run(
                [
                    sys.executable,
                    str(RENDERER),
                    str(ledger_path),
                    str(output_path),
                    "--template",
                    str(TEMPLATE),
                ],
                text=True,
                capture_output=True,
                encoding="utf-8",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            rendered = output_path.read_text(encoding="utf-8")
            self.assertNotIn("__LEDGER_JSON__", rendered)
            self.assertIn("D-20260726-01", rendered)
            self.assertIn("C:\\\\code\\\\<PROJECT>", rendered)

    def test_skill_documents_codex_blind_review_adapter(self):
        text = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Codex 真盲评编排", text)
        self.assertIn("`spawn_agent`", text)
        self.assertIn("`wait_agent`", text)

    def test_scoring_rubric_uses_valid_sibling_link(self):
        text = (
            SKILL_ROOT / "references" / "scoring-rubric.md"
        ).read_text(encoding="utf-8")
        self.assertIn("[blinding-lexicon.md](blinding-lexicon.md)", text)
        self.assertNotIn(
            "[references/blinding-lexicon.md](references/blinding-lexicon.md)",
            text,
        )


if __name__ == "__main__":
    unittest.main()
