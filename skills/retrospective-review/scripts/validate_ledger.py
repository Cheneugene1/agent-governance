#!/usr/bin/env python3
"""Validate a retrospective decision ledger using only the standard library."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


LEVELS = {"模范", "合格", "侥幸", "失误", "unknown"}
ACTORS = {"user", "agent", "adversarial"}
OUTCOMES = {"validated", "partial", "refuted", "unknown"}
REVIEW_STATUSES = {"blind_reviewed", "self_pending_blind"}
DIMENSIONS = {f"D{index}" for index in range(1, 6)}

TOP_LEVEL_FIELDS = {
    "version",
    "generated_at",
    "project",
    "stage_axis",
    "decisions",
    "scoreboards",
    "divergence_signals",
    "unknown_zones",
}
DECISION_FIELDS = {
    "id",
    "date",
    "stage",
    "title",
    "conflict",
    "options",
    "chosen",
    "rationale_at_time",
    "actor",
    "related_skill",
    "evidence_at_time",
    "outcome",
    "outcome_evidence",
    "ratings",
    "decisive_dimension",
    "decisive_reason",
    "overall",
    "counter_evidence",
    "divergence",
    "review_status",
    "blind_review_diff",
}


def _require_fields(value: dict[str, Any], required: set[str], label: str) -> list[str]:
    missing = sorted(required - set(value))
    return [f"{label}: missing field {field}" for field in missing]


def _validate_scoreboard(board: Any, label: str) -> list[str]:
    if not isinstance(board, dict):
        return [f"{label}: expected object"]
    errors = []
    for level in LEVELS:
        count = board.get(level)
        if not isinstance(count, int) or count < 0:
            errors.append(f"{label}.{level}: expected non-negative integer")
    return errors


def validate_ledger(data: Any) -> list[str]:
    if not isinstance(data, dict):
        return ["ledger: expected top-level object"]

    errors = _require_fields(data, TOP_LEVEL_FIELDS, "ledger")
    stages = data.get("stage_axis")
    if not isinstance(stages, list) or not stages or not all(
        isinstance(item, str) and item for item in stages
    ):
        errors.append("ledger.stage_axis: expected non-empty string array")
        stages = []

    decisions = data.get("decisions")
    if not isinstance(decisions, list):
        errors.append("ledger.decisions: expected array")
        decisions = []

    seen_ids: set[str] = set()
    for index, decision in enumerate(decisions):
        label = f"decisions[{index}]"
        if not isinstance(decision, dict):
            errors.append(f"{label}: expected object")
            continue
        errors.extend(_require_fields(decision, DECISION_FIELDS, label))

        decision_id = decision.get("id")
        if not isinstance(decision_id, str) or not decision_id:
            errors.append(f"{label}.id: expected non-empty string")
        elif decision_id in seen_ids:
            errors.append(f"{label}.id: duplicate {decision_id}")
        else:
            seen_ids.add(decision_id)

        if decision.get("stage") not in stages:
            errors.append(f"{label}.stage: must belong to stage_axis")
        if decision.get("actor") not in ACTORS:
            errors.append(f"{label}.actor: invalid value")
        if decision.get("outcome") not in OUTCOMES:
            errors.append(f"{label}.outcome: invalid value")
        if decision.get("overall") not in LEVELS:
            errors.append(f"{label}.overall: invalid value")
        if decision.get("decisive_dimension") not in DIMENSIONS:
            errors.append(f"{label}.decisive_dimension: invalid value")

        for field in ("options", "evidence_at_time", "outcome_evidence"):
            value = decision.get(field)
            if not isinstance(value, list) or not value:
                errors.append(f"{label}.{field}: expected non-empty array")

        ratings = decision.get("ratings")
        if not isinstance(ratings, dict) or set(ratings) != DIMENSIONS:
            errors.append(f"{label}.ratings: expected exactly D1-D5")
        else:
            for dimension, rating in ratings.items():
                rating_label = f"{label}.ratings.{dimension}"
                if not isinstance(rating, dict):
                    errors.append(f"{rating_label}: expected object")
                    continue
                level = rating.get("level")
                evidence = rating.get("evidence")
                if level not in LEVELS:
                    errors.append(f"{rating_label}.level: invalid value")
                if not isinstance(evidence, list):
                    errors.append(f"{rating_label}.evidence: expected array")
                elif level != "unknown" and not evidence:
                    errors.append(
                        f"{rating_label}.evidence: required for non-unknown level"
                    )

        status = decision.get("review_status")
        diff = decision.get("blind_review_diff")
        if status not in REVIEW_STATUSES:
            errors.append(f"{label}.review_status: invalid value")
        elif status == "blind_reviewed" and (
            not isinstance(diff, str) or not diff.strip()
        ):
            errors.append(
                f"{label}.blind_review_diff: non-empty text required after blind_reviewed"
            )
        elif status == "self_pending_blind" and diff is not None:
            errors.append(
                f"{label}.blind_review_diff: must be null while self_pending_blind"
            )

    scoreboards = data.get("scoreboards")
    if not isinstance(scoreboards, dict):
        errors.append("ledger.scoreboards: expected object")
    else:
        for actor in ACTORS:
            errors.extend(
                _validate_scoreboard(scoreboards.get(actor), f"scoreboards.{actor}")
            )
        skills = scoreboards.get("skills")
        if not isinstance(skills, dict):
            errors.append("scoreboards.skills: expected object")
        else:
            for skill, board in skills.items():
                errors.extend(_validate_scoreboard(board, f"scoreboards.skills.{skill}"))

    for field in ("divergence_signals", "unknown_zones"):
        value = data.get(field)
        if not isinstance(value, list):
            errors.append(f"ledger.{field}: expected array")

    return errors


def load_and_validate(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"{path}: invalid UTF-8 JSON: {error}") from error
    errors = validate_ledger(data)
    if errors:
        raise ValueError("\n".join(errors))
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    args = parser.parse_args()
    try:
        data = load_and_validate(args.ledger)
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 1
    print(
        json.dumps(
            {"status": "pass", "decision_count": len(data["decisions"])},
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
