# Golden reference tasks (hand-built)

The five packages in this directory — `zod-gstin`, `zod-max-decimals`,
`zod-unique`, `zod-max-issues`, `zod-du-fallback` — are **hand-authored
reference tasks**, not pipeline output. They were built one-per-axis to
design and lock the task format the factory now templates from: the
`task.toml` schema, `environment/Dockerfile`, `instruction.md` structure,
`solution/solve.sh` + `solution.patch` convention, `tests/test.sh` +
`compute_reward.mjs` verifier, and the canonical `[zod]` /
`[zod:typecheck]` test-ID scheme.

`tasks/` is reserved for factory-generated output (`factory run --out
tasks/`). These golden tasks stay here as regression fixtures and as the
format contract every generated task must satisfy.

Validation evidence for all five lives in `evidence/` (checkpoint
reports V0–V11, mutation reports, reward edge cases) and
`reports/summary.md`.

## Provenance

- `zod-gstin` — the original golden task (milestone M1), hand-built first
  before any pipeline code existed.
- `zod-max-decimals`, `zod-unique`, `zod-max-issues`, `zod-du-fallback` —
  hand-authored on the remaining axes to exercise template coverage.
- Each task passes: `harbor lint` (with `shared-verifier` ignored,
  ADR-002), nop = 0.0, oracle = 1.0, S7b mutation testing.
