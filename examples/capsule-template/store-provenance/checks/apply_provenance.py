"""Add provenance field to store receipts (evidence-grading spec code landing).

Part of capsule store-provenance-v1. Run via run_manifest.py exec (harness
receipt). Idempotent: exits 0 if already patched or after a successful patch.
"""

import sys
from pathlib import Path

STORE = Path(r"<REPO>\store.py")
HOOK = Path(r"<REPO>\hooks\record_receipt.py")


def _patch(text: str, old: str, new: str, label: str):
    if new in text:
        return text, False, None
    if old not in text:
        return None, False, f"{label}: pattern not found"
    return text.replace(old, new, 1), True, None


def main() -> int:
    errors = []
    store = STORE.read_text(encoding="utf-8")
    store, c1, err = _patch(
        store,
        '        stderr_sha: str | None = None,\n        workdir: str | None = None,\n    ) -> tuple[dict, int]:',
        '        stderr_sha: str | None = None,\n        workdir: str | None = None,\n        provenance: str = "external_receipt",\n    ) -> tuple[dict, int]:',
        "store.append_receipt signature",
    )
    if err:
        errors.append(err)
    if store is not None:
        store, c2, err = _patch(
            store,
            '            "stderr_sha": stderr_sha or None,\n            "workdir": workdir or None,\n        }',
            '            "stderr_sha": stderr_sha or None,\n            "workdir": workdir or None,\n            "provenance": provenance,\n        }',
            "store.receipt dict",
        )
        if err:
            errors.append(err)
    if store is not None and (c1 or c2):
        STORE.write_text(store, encoding="utf-8")

    hook = HOOK.read_text(encoding="utf-8")
    hook, c3, err = _patch(
        hook,
        '            exit_code=None,  # unverified at hook time\n            stdout_sha=None,\n            stderr_sha=None,\n            workdir=workdir,\n        )',
        '            exit_code=None,  # unverified at hook time\n            stdout_sha=None,\n            stderr_sha=None,\n            workdir=workdir,\n            provenance="hook_observation",\n        )',
        "record_receipt.append_receipt call",
    )
    if err:
        errors.append(err)
    if hook is not None and c3:
        HOOK.write_text(hook, encoding="utf-8")

    if errors:
        for e in errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 1
    print(f"patched: store(signature={c1}, receipt_dict={c2}) hook={c3}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
