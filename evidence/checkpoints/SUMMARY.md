# Checkpoint Summary — V0–V11 (for external review)

- **Repo:** `github.com/peopleofproduct/panini-task-factory` (PRIVATE until Dec-6 flip)
- **HEAD at writing:** `2bc30bc` (local); remote `23e8ad2` — V6–V11 unpushed, judge-visible files identical
- **Generated:** 2026-12-04 (UTC)
- **Purpose:** consolidated findings from the V0–V11 verification checkpoints for a reviewing agent to assess state and propose next steps. Each entry links to the full evidence file.

## TL;DR

Panini Task Factory generates TypeScript feature tasks for evaluating coding AI against a pinned `colinhacks/zod` commit (v4.5.4, `e8e206fa`). **Five tasks are shipped and validated across every axis** — lint, nop=0.0, oracle=1.0, mutation kill 92–100%, reward edge cases, type-level cheats caught, clean-room repeatable with zero credentials. **Pipeline source (S1–S8) is complete and LLM-free stages are exercised for real; LLM-gated stages (ideate, spec, implement/testgen, novelty judge, harbor check) have never run — no credentials on this machine.** The five shipped tasks are hand-authored under the same contract the pipeline enforces, disclosed honestly in MANUAL_FIXES.md and TECHNICAL.md.

## Per-checkpoint verdicts

| ID | commit | subject | verdict |
|----|--------|---------|---------|
| V0 | `e0a3dcc` | env baseline | zod `e8e206fa`@v4.5.4, 378 files/5174 tests green, no type errors; env image digest-pinned `node:24`; harbor 0.25.0; ptp list = **5130** (Δ44 vs vitest's 5174 — open issue) |
| V1 | `c49aa9f` | golden task `zod-gstin` | canonical 10-file layout; patch 52 lines/30 ins/2 files; 16 ftp IDs; nop=0.0, oracle=1.0; feature test provably absent from env image (no leak); lint exit-1 on `shared-verifier` only (intentional, ADR-002) |
| V2 | `a43dbf7` | reward edge cases | regression→0.0 (16/16 ftp pass but 3 ptp fail → zeroed); partial→**0.875** (14/16, fractional, unclamped); crash→0.0 (ENOENT handled, never null); empty patch→0.0 (`git apply` errors but verifier still scores 0 — no false positive) |
| V3 | `3f661ad` | novelty gate | **found+fixed a real gate bug**: `_candidate_terms` grepped prose words anywhere in repo → false-rejected everything; fixed to coined-identifier terms + `packages/zod/src` scope. Result: iban & currencyCode REJECTED (real upstream presence), gstin/ifsc grep-clean → judge blocked on creds |
| V4 | `2098389` | independence barrier | implementer prompt = instruction.md only; test-writer prompt = instruction.md + 2 pristine style tests; **0/61 patch lines, 0 "solution" strings, 0 paths** in test-writer context; live reset proof (dirty checkout → wiped before prompt). Caveat: prompts rendered via capture stub — no real LLM logs exist |
| V5 | `23e8ad2` | full `factory run` | **blocked at LLM gate**: S1 profile clean (5130 ptp, 5 api files, ~1min), then `llm.check_available()` → `claude` not on PATH → exit 2. Funnel all-zeros past S1. Diversity = token Jaccard @ 0.75 (deterministic, no embeddings). S1 flake observed once (vitest transient → no retry in profile.py) |
| V6 | `d9b30f3` | validation matrix ×5 | all lint=clean* (shared-verifier ignored); all nop=0.0; oracle 1.0 ×3 **except max-issues oracle1=0.0** (flaky `to-json-schema` linear-time ptp — 26/26 ftp passed); mutation 12/12, 11/12, 11/12, 4/4, 12/12 (2 documented unreachable-guard survivors); partials skip correctly after **2 real validate.py fixes** (`@@`→`diff --git` split; check=True crash→skip); `harbor check` auth-blocked ×5 |
| V7 | `5398dce` | type-level verification | runtime-correct/type-wrong variant (`ZodCustomStringFormat<"gstinX">`) scores **0.9375 = 15/16** — the typecheck twin fails with literal tsc error `Expected literal string gstin, Actual literal string gstinX`; all 8 runtime entries pass |
| V8 | `013e8a1` | task quality | instruction.md leak audit clean (no test names/paths; only sibling-API anchors quoted); GSTIN spec = public GSTN mod-36 algorithm; unique spec = ECMA-262 SameValueZero + JSON-Schema uniqueItems. **Honest nuance:** unique has upstream precedent — dead v3 `.unique()` test comments + `fromJSONSchema`'s `canonicalKey` dedup (import-path only, NaN never-dedup vs our NaN≡NaN, no export emission). API still novel |
| V9 | `8580c0b` | clean-room repeatability | `docker:dind` + `python:3.12-slim` rig: clone→setup OK; `make factory` exit 2 @ 9m32s (LLM gate, expected); `make validate` needed **2 missing prereqs** (compose v2 + buildx plugins — README fixed); then 4/5 oracle=1.0, du-fallback oracle flaked (same to-json-schema ptp, ×2 occurrence) → 1.0 on retry. **Validation needs zero API keys — confirmed** |
| V10 | `a08d552` | docs/tone/hygiene | tone clean (zero competitive claims); all numeric claims → evidence mapped; **gitleaks 26 commits/13MB — no leaks**; LICENSE MIT + THIRD_PARTY_NOTICES; `.env.example` names-only; zod NOT vendored (0 `packages/zod/src` in git); 1 stale README line fixed |
| V11 | `2bc30bc` | release readiness | tag `submission-v1` + PUBLIC flip **pending Dec-6** (unauth=404 today); portal drafts ready (Brief 1020/1024, Stack 983/1024); demo video still user-owned placeholder |

## What is proven

- **Task format is sound** — 5/5 packages: lint clean (modulo intentional `shared-verifier`), canonical layout, no test leakage into env image
- **Reward model is sound** — strict gate verified: regression→0, partial→fractional, crash→0, empty→0, type-lie→0.9375; never null, never false-positive
- **Coverage is real** — mutation kill 92–100% per task; only survivors are provably unreachable guards
- **Type assertions gate independently** — typecheck layer catches type-level lies at single-assertion granularity
- **Independence barrier airtight** — test writer provably sees nothing of the solution
- **Clean-room repeatable** — fresh dind env, README-only, cred-free validation reproduces all gates (minus one flaky ptp)
- **Hygiene clean** — no secrets in 26-commit history, no vendored source, honest declarations

## What is NOT proven (the honest gaps)

1. **`factory run` end-to-end** — never executed past S1. S2–S8 LLM stages untested in production (implemented, reviewed, capture-stub-verified for prompt content only).
2. **Novelty LLM judge** — grep layer verified against 4 candidates; judge layer never fired (creds).
3. **`harbor check`** — LLM-quality rubric never ran (creds).
4. **LLM-authored tasks** — all 5 shipped tasks are hand-authored (disclosed). Pipeline-generated task evidence = zero.

## Open issues (consolidated, ranked)

| # | issue | impact | first seen |
|---|-------|--------|------------|
| 1 | **LLM credentials absent** — blocks S2–S8 + `harbor check` | regeneration evidence = 0 | V5 |
| 2 | **flaky ptp** `to-json-schema > registry…linear time` — failed 2× (host V6 + dind V9) under load → oracle spuriously 0 | judge on slow machine sees spurious failure; reward is conservative so no false-*pass* | V6 |
| 3 | **`harbor_runner.run` swallows stderr** — `nop=None` gives no hint; root cause buried in `runs/*/trial.log` | judge debugging friction (hit twice in V9) | V9 |
| 4 | **zod-max-issues `expectTypeOf`=0** — only runtime asserts; typecheck ids exist via project-level `typecheck.include` but no literal type assertions | spec §5 "both" deviated at assertion level | V6 |
| 5 | **ptp Δ44** — vitest counts 5174 tests vs 5130 profiled IDs | 44 unmonitored upstream tests per run | V0 |
| 6 | **`profile.py` no retry** on transient vitest non-zero exit | rare S1 flake kills a run | V5 |
| 7 | **novelty adjacency** — `zod-unique` concept has upstream precedent (dead comments + `fromJSONSchema` dedup) | novelty writeup must cite adjacency, not claim clean novelty | V8 |
| 8 | **demo video + tag + public flip** | submission-day items | V11 |

## Suggested next steps for the reviewing agent

**If creds arrive:** `claude` login or `ANTHROPIC_API_KEY` in `.env` → run `make factory` end-to-end (unblocks S2–S8 + `harbor check` + real LLM-task evidence + V3 judge verdicts for gstin/ifsc).

**Cred-free improvements available now:**
- Exclude timing-sensitive test IDs from `pass_to_pass` (issue 2) — one-line list filter in profile stage, removes the only observed flake
- Surface trial exceptions in `cmd_validate` output (issue 3) — small `harbor_runner` change, high judge-experience value
- Add ≥1 literal `expectTypeOf` to `max_issues.test.ts` (issue 4) — spec-compliance fix in the test file only
- Investigate the 44 unprofiled tests (issue 5) — likely describe-block nesting or compile-project entries
- ~~Retry-once in `profile.py` on non-zero suite exit (issue 6)~~ **done — post-review batch below**
- Update `evidence/novelty_rejections.md` + TECHNICAL to cite unique's upstream adjacency explicitly (issue 7)

## Post-review hardening (2026-12-04 — reviewer feedback Part 1)

Reviewer verdict: Track-1 blocker — S2–S8 never ran; all 5 tasks hand-authored.
Part-1 cred-free items done (this commit):

1. **Flake quarantine** — `profile.baseline_runs=3`; ptp = intersection of green
   IDs across runs; `quarantine.json` emitted. This run: 3×5130 green, 0 dropped.
   → `evidence/flake_quarantine.md`
2. **Δ44 gap** — root cause: 22 duplicated zod test titles × {runtime,typecheck}
   = 44 canonical-ID collisions (all 5174 assertions pass). Fixed with a
   conservative merge (any non-passed occurrence wins) in `profile.py` +
   `compute_reward.mjs`; tasks regenerated. IDs unchanged.
3. **expectTypeOf** — 2 literal assertions added to max-issues' type-level test;
   `make validate` re-run: nop=0.0, oracle=1.0.
4. **Null-reward surfacing** — `harbor_runner` now reports trial `exception_info`
   + harbor output tail; verified live (`nop=None` → "Docker daemon is not running").
5. **Suite retry** — non-zero/no-JSON suite run retries once with logging;
   fired for real on this profile run (baseline 1 attempt 1 → recovered).
6. **shared-verifier** — resolved better than the doc fallback: harbor 0.25
   reads `[metadata.harbor.lint]` from task.toml; `ignore=["shared-verifier"]`
   now travels inside each task → **bare `harbor lint` is clean, no flags**.
   Separate-mode evaluated: agent→verifier channel is declared artifacts only
   → would leak harness contract into instruction.md; rejected (ADR-002).
7. **Golden move** — 5 hand-authored tasks → `examples/golden/` + README;
   `tasks/` reserved for factory output (README inside).

Plus cred-free half of Part-2 item 8: `pipeline.token_budget` cap (3M default,
`LLMBudgetExceeded`) + per-stage token accounting into `runs/*/llm/usage.json`.

**`make validate` after all changes: 5/5 lint rc=0, nop=0.0, oracle=1.0.**

**Dec-6 checklist:** push all commits → `git tag submission-v1` → flip repo public → verify unauth 200 → paste video link (logged-out check) → submit portal fields (drafts ready in V11.md, 1020+983 chars).

## Key file references

- Full checkpoints: `evidence/checkpoints/V0.md` … `V11.md` (raw command output preserved per checkpoint)
- Validation matrix: `reports/summary.md`
- Pipeline fixes made during checkpoints (declared in each report): `factory/stages/validate.py` (partial-split + check=True), `factory/stages/novelty.py` (scoped terms), `.gitignore` (out/, jobs/), `README.md` (compose/buildx prereq, creds annotation, model pins)
- Mutation reports: `runs/20261204-100908/mutate-<task>/mutation-report.json`
- Reward edge cases: `evidence/checkpoints/V2.md`; type-lie: `V7.md`; clean-room: `V9.md`
