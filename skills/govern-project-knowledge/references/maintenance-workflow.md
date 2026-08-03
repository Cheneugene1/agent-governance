# Maintenance Workflow

## Before Editing

1. Run `maintain_knowledge.py` with the task's base commit.
2. Separate authoritative docs from plans and archives.
3. List the exact claims made stale by the code change.
4. Present a minimal edit proposal and obtain approval.

## During Editing

- Update affected authority, then replace duplicates with links.
- Preserve project terminology.
- Split entry documents that exceed the configured line limit.
- Do not rewrite unrelated prose.
- Keep current state in `STATUS.md` or `CURRENT-HANDOFF.md`.
- Keep stable constraints in domain or decision documents.

## After Editing

1. Run the knowledge audit.
2. Run project tests that substantiate changed claims.
3. Check the diff for unrelated document churn.
4. Report which claims were verified and which remain unknown.
5. Do not mark the work complete while blocking audit findings remain.
