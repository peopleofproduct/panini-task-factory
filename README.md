
# Panini Task Factory

[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](pyproject.toml)
[![Harbor 0.25](https://img.shields.io/badge/harbor-0.25.x-1B2A4A.svg)](docs/TASK_SPEC.md)

> *Panini Task Factory automatically generates realistic, never-before-built TypeScript feature tasks for evaluating coding AI. Every task is graded on behaviour and types, and every task ships with its own proof of validity.*

![Panini Task Factory — Innodata AI Hackathon 2026, Track 1](deck-assets/social-preview.png)

![Demo highlights — preflight → replay funnel → live cost ledger → end card](deck-assets/demo-teaser.gif)

https://github.com/user-attachments/assets/c998d0aa-d5eb-4483-a12c-f44267f2a590

**▶ 2-minute narrated demo** (plays inline above; archived as
`docs/demo-narrated.mp4`) — the pipeline running for real: replay-backend
funnel → the live $1.11 cost ledger → the packaged `zod-issn` task.
Recorded with zero API spend.

🌐 **Deployed demo site:** <https://peopleofproduct.github.io/panini-task-factory/>
— or run the pipeline in a browser:
[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://github.com/codespaces/new/peopleofproduct/panini-task-factory)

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

## The story in pictures

![The story, told simply — an exam board for AI that writes code](deck-assets/slide0-story.png)

![Follow one exam — a single task's journey from idea to proven-fair package](deck-assets/slide8-exam-story.png)

![Information barrier — solution and test are written by agents that can't see each other](deck-assets/slide1-information-barrier.png)

![Provable novelty — checked against today's upstream, not just the frozen base](deck-assets/slide2-upstream-novelty.png)

![Five gates with receipts — a task isn't shipped until it survives them all](deck-assets/slide3-five-gates.png)

![Runtime + type grading — all runtime tests green, a type-only bug still fails](deck-assets/slide4-type-grading.png)

![Cost by architecture — rejection is free, only survivors pay](deck-assets/slide5-cost.png)

![Reproduces without us — clone, run, no key needed](deck-assets/slide6-reproduces.png)

## Status

**Live-run ready: the pipeline has produced a real task end-to-end on the
paid API.** Run [`20261207-024414`](runs/20261207-024414/)
(`--n 3 --no-llm-cache`, `anthropic-api` backend, **$1.11 total**):

| funnel step | count | what happened |
|---|---|---|
| proposed (haiku, 1 call) | 21 | $0.015 |
| novelty-rejected | 10 | free upstream-grep + haiku judge (~$0.02) |
| spec-gate rejected | 1 | real spec gaps found after 2 repair attempts |
| oracle-failed after repairs | 1 | reached 0.9 — correctly rejected |
| **packaged** | **1** | [`tasks/zod-issn`](tasks/zod-issn/) |

`zod-issn` verdict: **nop = 0.0 · oracle = 1.0 ×3 · partial = 0.0 ·
`harbor lint` rc=0 · mutation kill rate 83%**. Live runs also surfaced and
fixed six real pipeline bugs (repair calls now receive verifier failure
detail; ideate stops recycling rejected candidates; harvest surfaces build
logs). Full numbers: [`docs/JUDGES-GUIDE.md`](docs/JUDGES-GUIDE.md).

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
README) used to design the task format. `tasks/` holds factory-generated
output — the first live-produced package is
[`zod-issn`](tasks/zod-issn/) (string-format-checksum axis: nop=0.0,
oracle=1.0×3, partial=0.0, mutation kill rate 83%), generated end-to-end
by real `anthropic-api` calls in run
[`20261207-024414`](runs/20261207-024414/) for **$1.11 total**.

Pipeline source under `factory/` is complete (S1–S8) and **verified
end-to-end on both the offline replay backend and the live API** — replay:
5 candidates → 3 novelty-rejected → 2 packaged
(`evidence/checkpoints/P0-preflight.md`); live: 21 proposed → 10
novelty-rejected → 1 packaged. To run live generation yourself,
see [`.env.example`](.env.example) and [`docs/RUNBOOK-paid-run.md`](docs/RUNBOOK-paid-run.md).
See [`docs/PLAN.md`](docs/PLAN.md), [`docs/TECHNICAL.md`](docs/TECHNICAL.md).

## Reproduce

```bash
make setup                  # venv + pinned Python deps
.venv/bin/factory preflight # free GO/NO-GO environment check

make factory     # run the pipeline, emit tasks/ + evidence/
                 #   (needs LLM creds — .env.example; skip if only re-validating)
make validate    # re-validate task packages with harbor lint/check
                 #   (no API key needed — lint + nop + oracle only)
```

### Run the whole pipeline without credentials (offline replay)

The pipeline ships a replay backend that serves recorded LLM responses from
`fixtures/llm/` — every stage executes for real (fresh code checkout, real
Docker validation, real packaging); only the model replies are replayed.
This is how the pipeline was verified end-to-end before any paid run:

```bash
PANINI_OFFLINE=1 PANINI_LLM_BACKEND=mock \
  .venv/bin/factory run --n 2 --out out/replay-demo
```

~15 min on a warm Docker cache. Expect: 5 ideas proposed, 3 rejected by the
free upstream-grep layer, 2 candidates built, tested and packaged under
`out/replay-demo/` with `runs/<id>/verdicts.json` + `llm/usage.json` cost
accounting ($0 — replay never bills). To preview cost and inspect the exact
API payloads a paid run would send:

```bash
.venv/bin/factory estimate --n 8 --show-payload
```

Fault injection for the same harness: `PANINI_FAULT_<STAGE>=malformed|429|
timeout|bad_patch|nop_pass|type_break|import_throw` — see
[`evidence/checkpoints/P0-preflight.md`](evidence/checkpoints/P0-preflight.md)
for the full offline-verification report and
[`docs/RUNBOOK-paid-run.md`](docs/RUNBOOK-paid-run.md) for the paid-run plan.

### Try the live pipeline with your own key — 3 commands

```bash
cp .env.example .env          # paste your ANTHROPIC_API_KEY=sk-... on line 7
.venv/bin/factory preflight   # GO/NO-GO check — every row should say GO
.venv/bin/factory run --n 1 --out tasks/   # smoke: ~15 min, a few cents
```

`.env` is loaded automatically (env vars take precedence if both are set).
`--n 1` produces one fully-validated task package; `make factory` runs the
full `--n 5` pipeline (~$5, capped by `run_budget_usd` in
[`factory/config.yaml`](factory/config.yaml) — the run stops gracefully and
still reports if the cap is hit). Everything is resumable:
`factory run --resume <run-id>` continues a stopped run without re-billing
completed stages. Prefer the Claude Code CLI over an API key? `claude` on
PATH works too — set `models.backend: claude-cli` in `factory/config.yaml`.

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

The 2-minute narrated demo is embedded at the top of this page —
[open it here](https://github.com/user-attachments/assets/c998d0aa-d5eb-4483-a12c-f44267f2a590)
(archived as [`docs/demo-narrated.mp4`](docs/demo-narrated.mp4); recorded
with zero API spend — replay backend + real Docker + the live run's own
artifacts).

## Documentation

**Evaluating this submission?** [`docs/JUDGES-GUIDE.md`](docs/JUDGES-GUIDE.md)
maps each scoring criterion to its evidence and states limitations plainly.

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

AGPL-3.0 — see [LICENSE](LICENSE). © 2026 Panini Innovates© / People of
Product™. zod's MIT notice is reproduced in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and in each task's
`task.toml`, since reference patches modify zod source. zod itself is cloned
at runtime at the pinned commit and is never vendored here.
