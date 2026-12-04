# Manual Fixes Log

**Target: zero.** Every human intervention in pipeline output is recorded here
as evidence of exactly what was fixed, why, and where the logs live.

## Status at this snapshot

**No `factory run` output exists yet** — the machine has no LLM
credentials (`ANTHROPIC_API_KEY` / `claude` CLI absent), so LLM-backed
stages have never produced a task. The five shipped tasks
(`examples/golden/zod-*`) were hand-authored under the same contract the pipeline
enforces (spec → patch → feature tests → lint/nop/oracle → S7b
mutation), so there is no generated artefact that a human had to repair.

Corrections made during hand-authored bring-up are logged in
`failures/README.md` with before/after state in git history — they are
test-authoring bugs caught by the nop/oracle gate itself, not patches
applied after validation passed.

| Date | Task / artefact | What was fixed manually | Why the pipeline missed it | Evidence |
|------|-----------------|-------------------------|----------------------------|----------|
| —    | —               | —                       | —                          | —        |
