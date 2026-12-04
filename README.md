# Panini Task Factory

> *Panini Task Factory automatically generates realistic, never-before-built TypeScript feature tasks for evaluating coding AI. Every task is graded on behaviour and types, and every task ships with its own proof of validity.*

AI labs need realistic "exams" to measure whether coding AI can build software —
not just fix bugs. Each exam is a feature-development assignment with a correct
reference answer and an automatic grader. Writing these by hand is slow,
expensive, and hand-made tasks leak into training data.

Panini Task Factory writes these exams **automatically**. Pointed at a pinned
commit of [`colinhacks/zod`](https://github.com/colinhacks/zod), it runs a
multi-stage pipeline that studies the codebase, invents new features, proves
they don't exist upstream, writes a spec, builds a reference solution with one
agent and grading tests with an independent second agent, and proves fairness
on every task before packaging it in Harbor format.

The name comes from **Pāṇini**, whose grammar is a compact system of rules
that generates valid language. Our factory reads a codebase's rules and
generates valid tasks.

## What it does

1. **Study** — clones the target repo at a pinned commit, installs, builds, and
   runs the full test suite to establish a regression baseline.
2. **Invent** — an LLM proposes realistic new-feature candidates grounded in
   the public API surface, each tagged with a variation axis.
3. **Prove novelty** — rejects any candidate that already exists upstream in
   the target repo's `main` branch (checked against the upstream diff, not just
   the pinned base).
4. **Ensure diversity** — enforces one task per variation axis and caps
   pairwise spec similarity.
5. **Specify** — writes a developer-style instruction sheet (the only file the
   evaluated agent ever sees).
6. **Build independently** — one agent writes the reference solution patch;
   a *separate* agent writes the grading tests from the spec alone, never
   seeing the solution.
7. **Prove fairness & package** — every task must pass: untouched code scores
   0.0, reference solution scores 1.0 three times in a row, broken solutions
   are caught, and mutation testing of the solution's added lines meets a kill
   threshold. Passing tasks ship as Harbor v0.25.x packages with a full
   evidence trail.

## Status

**Five validated golden tasks — one per variation axis** — all pass
`harbor lint`, nop = 0.0, oracle = 1.0, and S7b mutation testing on
harbor 0.25.0. Full matrix and evidence:
[`reports/summary.md`](reports/summary.md), [`evidence/`](evidence/).

| task | axis | nop | oracle | mutation |
|------|------|-----|--------|----------|
| [`zod-gstin`](examples/golden/zod-gstin/) | string-format-checksum | 0.0 | 1.0 | 100% |
| [`zod-max-decimals`](examples/golden/zod-max-decimals/) | numeric-money | 0.0 | 1.0 | 92% |
| [`zod-unique`](examples/golden/zod-unique/) | object-collection | 0.0 | 1.0 | 92% |
| [`zod-max-issues`](examples/golden/zod-max-issues/) | error-reporting | 0.0 | 1.0 | 100% |
| [`zod-du-fallback`](examples/golden/zod-du-fallback/) | composition-union | 0.0 | 1.0 | 100% |

These are **hand-built reference tasks** in `examples/golden/` (see its
README) used to design the task format. `tasks/` is reserved for
factory-generated output.

Pipeline source under `factory/` is complete (S1–S8). LLM-backed stages
(S2/S5/S6) need `ANTHROPIC_API_KEY` or `claude` CLI — see
[`.env.example`](.env.example); LLM-free stages are exercised on every
committed task. See [`docs/PLAN.md`](docs/PLAN.md),
[`docs/TECHNICAL.md`](docs/TECHNICAL.md).

## Reproduce

```bash
make setup       # venv + pinned Python deps
make factory     # run the pipeline, emit tasks/ + evidence/
                 #   (needs LLM creds — .env.example; skip if only re-validating)
make validate    # re-validate task packages with harbor lint/check
                 #   (no API key needed — lint + nop + oracle only)
```

## Prerequisites

- Docker (running) with the **Compose v2** and **Buildx ≥0.17** CLI
  plugins — Docker Desktop and current `docker-ce` bundles ship both;
  a bare `docker-cli` install does not (harbor shells out to
  `docker compose` and `docker compose build`)
- Python 3.12
- `harbor==0.25.*` (`pip install "harbor==0.25.*"`)
- Node 24 / pnpm 10.12.1 — used inside task Docker images, not required on the
  host for the factory itself
- LLM API credentials via environment variables — see [`.env.example`](.env.example)

## Outputs

- `tasks/` — factory-generated Harbor task packages (≥5 target)
- `examples/golden/` — hand-built reference tasks the format was designed from
- `reserve/` — extra validated tasks beyond the top 5
- `failures/` — rejected candidates with logs (kept as evidence)
- `evidence/` — Harbor nop/oracle logs, lint/check output, mutation reports
- `reports/` — `summary.json` / `summary.md` with the validation matrix

## Validation matrix

See [`reports/summary.md`](reports/summary.md) — per-task axis, patch
surface, nop/oracle rewards, mutation kill rate, lint result, and the
nop=0.0 test-design rules learned during bring-up
([`failures/README.md`](failures/README.md)).

## Demo video

*(Link added at submission.)*

## Documentation

- [`docs/BRIEF.md`](docs/BRIEF.md) — original build brief (requirements & fixed facts)
- [`docs/PLAN.md`](docs/PLAN.md) — plan and approach
- [`docs/TIMELINE.md`](docs/TIMELINE.md) — milestone schedule
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — pipeline architecture
- [`docs/TASK_SPEC.md`](docs/TASK_SPEC.md) — Harbor task package specification
- [`docs/DECISIONS.md`](docs/DECISIONS.md) — architecture decision records
- [`docs/RISKS.md`](docs/RISKS.md) — risk register

## Models and tools

- **Devin** — used for implementation of this repository.
- **Claude / Claude Code** — declared LLM backend for ideation,
  implementation, test-generation, novelty judging (pinned to
  `claude-sonnet-4-5` in `factory/config.yaml`; not exercised at this
  snapshot — no credentials configured).
- **Harbor 0.25.x** — task packaging and validation runner.
- **vitest + tsc typecheck** — zod's own test runner, used for runtime *and*
  type-level (`expectTypeOf`) verification.

## Licence

MIT — see [LICENSE](LICENSE). zod's MIT notice is reproduced in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and in each task's
`task.toml`, since reference patches modify zod source. zod itself is cloned
at runtime at the pinned commit and is never vendored here.
