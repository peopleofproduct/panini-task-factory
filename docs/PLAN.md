# Plan & Approach

This document is the working plan for building Panini Task Factory. It
distils the requirements in [`BRIEF.md`](BRIEF.md) into an ordered,
executable approach. Where the brief is prescriptive, this doc adds *how* we
intend to execute it and *why*.

## 1. What we are building

An automated pipeline that produces **Harbor-format feature-development task
packages** for `colinhacks/zod` at pinned commit
`e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653` (tag `v4.5.4`). Each package is a
realistic "write this feature" assignment with:

- an instruction sheet (`instruction.md`) — the only file the evaluated agent sees;
- a reference solution (`solution/solution.patch`, source only, no tests);
- grading tests written *independently* from the spec;
- proof of fairness: nop = 0.0, oracle = 1.0 ×3, partial-solution check,
  mutation kill-rate ≥ threshold.

Target output: **≥5 substantively different tasks**, one per variation axis,
plus reserve candidates and a `failures/` archive.

## 2. Guiding principles (from brief §9, made concrete)

Every principle below must be implemented *and* visible in output *and*
explained in docs. Evidence lives in `evidence/` and `reports/`.

| # | Principle | Implementation hook |
|---|-----------|---------------------|
| 1 | Dual verification (runtime + types) | Feature test files always include `expect()` and `expectTypeOf()`; report counts type assertions per task |
| 2 | Provable novelty | S3 gate diffs every candidate against zod `main`; rejections logged to `evidence/novelty_rejections.md` |
| 3 | Independent test authorship | S6b prompt contains spec + test-style examples only — enforced by code, logged per run |
| 4 | Fairness proven per task | S7 matrix: nop, oracle×3, partial, mutation — rendered as a table in `reports/summary.md` |
| 5 | Substantive variation | S4 assigns one axis per task + pairwise similarity cap |
| 6 | Real-world realism | Axes seeded with maintainer-style requests (GSTIN/IFSC/UPI, money semantics, etc.) |
| 7 | Honest reproducibility | Pinned commit/image/deps; `failures/` kept; `MANUAL_FIXES.md` (target: zero) |
| 8 | Extensible design (stated, not built) | All repo-specific logic isolated in a single adapter module; documented in TECHNICAL.md |

## 3. Pipeline stages (S1–S8)

```
S1 profile ──► S2 ideate ──► S3 novelty ──► S4 diversity ──► S5 spec
                                                              │
                                    ┌─────────────────────────┤
                                    ▼                         ▼
                              S6a implement              S6b testgen
                              (sees spec+repo)           (sees spec ONLY)
                                    └──────────┬──────────────┘
                                               ▼
                          S7 validate (nop/oracle×3/partial/repair≤3)
                          S7b mutation testing
                                               ▼
                                    S8 package & report
```

Stage-by-stage intent:

- **S1 Profile** — ground truth. Clone, checkout, assert HEAD == base_commit,
  install, build, run full suite with JSON reporter → `pass_to_pass` list.
  Extract public API surface for ideation grounding.
- **S2 Ideate** — LLM proposes ~15 candidates, each with axis, title,
  behaviour rules, public API signature, examples, edge cases.
- **S3 Novelty** — three-layer check: grep upstream `main` for identifiers,
  scan upstream changelog/releases, LLM judge over the `v4.5.4..main` diff for
  touched files. Every rejection logged with reason. `z.iban()` is the
  regression test for this gate.
- **S4 Diversity** — ≤1 task per axis; pairwise spec similarity under
  threshold; prefer distinct files touched. Top 5 kept, extras → `reserve/`.
- **S5 Spec** — write `instruction.md`: context, exact API + types, behaviour
  rules, error messages/issue codes, examples, non-goals. No test names, no
  implementation hints beyond the public contract.
- **S6a/S6b** — independent authorship. Implementer sees spec + repo →
  `solution.patch`. Test-writer sees spec + existing test style → feature
  tests. Information barrier enforced in code and logged.
- **S7 Validate** — per candidate: `harbor lint` → nop must be 0.0 → oracle
  ×3 must be 1.0 → partial-patch check → repair loop ≤3 rounds feeding logs
  back to the responsible agent. Persistent failure → `failures/` with logs.
- **S7b Mutation** — mutate lines added by `solution.patch` (flip comparators,
  swap boolean ops, off-by-one, drop check, early return); rebuild; run feature
  tests only; report kill rate; target ≥80%, <60% bounces back to testgen.
- **S8 Package** — final task folders + `harbor check`; `reports/summary.md`
  with per-task matrix and aggregate funnel metrics (proposed → rejected per
  gate → accepted, time, tokens).

## 4. Key technical decisions (summary — details in DECISIONS.md)

1. **Base = zod v4.5.4, not latest.** v4.6.x switched to the "Nub" package
   manager; `pnpm install --frozen-lockfile` fails at v4.6.7. v4.5.4 is the
   newest tag where the documented pnpm workflow works. Novelty is still
   checked against `main`, so tasks stay genuinely new.
2. **Shared verifier mode.** Harbor's default `environment_mode = "separate"`
   would hide agent changes from tests. We set `"shared"` and omit
   `tests/Dockerfile`.
3. **Feature tests live only in `tests/`** — never baked into the agent image
   (Harbor `agent-image-test-leak` rule).
4. **Reward = gated fraction.** Any failed pass-to-pass ⇒ 0.0; otherwise
   fail-to-pass pass rate. Crash/missing results ⇒ 0.0, never null.
5. **Python 3.12 factory, Harbor does the running.** The factory orchestrates;
   Harbor + Docker execute and grade.

## 5. Repo layout

```
panini-task-factory/
├── factory/            # Python pipeline (cli.py, config.yaml, stages/, llm/, templates/)
├── tasks/              # ≥5 validated Harbor packages
├── reserve/            # extra validated tasks
├── failures/           # rejected candidates + logs
├── evidence/           # harbor logs, lint/check output, mutation reports, novelty rejections
├── reports/            # summary.json + summary.md
├── docs/               # this documentation set
├── templates/          # Dockerfile, test.sh, compute_reward, task.toml, instruction skeleton
├── runs/               # gitignored scratch: per-run logs & stage JSON
├── Makefile            # setup / factory / validate
└── THIRD_PARTY_NOTICES.md
```

## 6. Milestones (detail in TIMELINE.md)

| Milestone | Scope | Target |
|-----------|-------|--------|
| M1 | One hand-built golden task passing lint + nop 0.0 + oracle 1.0 | night of Dec 3–4 |
| M2 | S1, S5, S6, S7 automated end-to-end for one idea | Dec 4 |
| M3 | S2, S3, S4 + repair loop; ≥8 candidates → best 5 | Dec 4–5 |
| M4 | Mutation testing, harbor check, reports, failure capture | Dec 5 |
| M5 | Docs, README clean-room test, demo video | Dec 5–6 |

Hard deadline: portal closes Sat 6 Dec 2026, 11:55 PM IST. Internal freeze:
**3 PM IST Dec 6** — after that, docs and video only.

## 7. Working agreement

- Commit in small stages as each piece lands — never one giant dump.
- Every stage writes structured JSON logs under `runs/<run-id>/` and promotes
  durable artefacts to `evidence/` / `reports/`.
- Anything hand-fixed is recorded in `MANUAL_FIXES.md`. Target: zero.
- No secrets in the repo; API keys via env vars only (`.env` gitignored).
