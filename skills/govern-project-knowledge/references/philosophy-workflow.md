# Philosophy Workflow

## Purpose

Project philosophy gives repeated engineering choices a coherent bias. It is not a substitute for requirements, evidence, tests, or locked decisions.

## Authority

Use this order when principles conflict:

1. Explicit user adjudication
2. Safety constraints and locked decisions
3. Code and test facts
4. Current project philosophy
5. Implementation preference

## Two Layers

- `PROJECT-PHILOSOPHY.md`: concise current principles, at most 120 lines by default.
- `docs/philosophy/`: discussion summaries, candidates, counterexamples, revisions, and retired principles.

Do not place raw transcripts in the current philosophy. Preserve them as source material or archive them.

## Promotion

1. Observe a qualifying friction signal.
2. Ask whether to pause for reflection.
3. Explore the tension without editing implementation.
4. Propose one to three candidates.
5. For each candidate, state:
   - principle;
   - why it matters;
   - where it applies;
   - what it does not mean;
   - counterexample or failure mode;
   - source discussion.
6. Promote only candidates explicitly approved by the user.
7. Record the change in `docs/philosophy/history.md`.

## Review

When evidence conflicts with a current principle, keep following the principle while raising a review. Show the evidence and ask the user to retain, revise, or retire it. Never silently update philosophy to fit the latest implementation.

## Context Loading

Read the fingerprint at onboarding. Load the full philosophy only when decisions depend on project values or when reflection signals appear. Mechanical edits should not pay the full context cost.
