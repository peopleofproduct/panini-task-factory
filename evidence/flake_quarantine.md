# Flake quarantine + the Δ44 test-ID gap

**Date:** 2026-12-04 · **Stage:** S1 profile (`pipeline.baseline_runs = 3`) ·
**Run:** `runs/20261204-145858/profile/`

Two related findings from reviewer follow-up 1.1/1.2. Both fixes live inside
`profile.py` + `compute_reward.mjs` — not manual edits to task lists.

## 1. The Δ44 gap — 5174 assertions vs 5130 canonical IDs

**Root cause: canonicalization collisions, not skipped tests.** The vitest
JSON for the pinned suite reports `numTotalTests = 5174` and **all 5174
assertions passed** — zero skipped, zero pending. The profiler's canonical
ID is `file > describe-path > title`, and **22 test titles are duplicated
inside the same file+describe path**, each appearing in both the `[zod]`
runtime and `[zod:typecheck]` variants → 44 duplicate entries collapse onto
existing IDs. `5174 - 5130 = 44`.

Full list of the colliding IDs (occurrence count in parentheses):

| canonical ID | n |
|---|---|
| `[zod] src/v3/tests/record.test.ts > string record parse - fail` | 3 |
| `[zod:typecheck] src/v3/tests/record.test.ts > string record parse - fail` | 3 |
| `[zod] src/v4/classic/tests/standard-schema.test.ts > length checks` | 4 |
| `[zod:typecheck] src/v4/classic/tests/standard-schema.test.ts > length checks` | 4 |
| ~18 further IDs | 2 each |

(Enumerated by grouping `results.json` on the canonical ID; duplicates are
upstream zod test titles — e.g. the same title under sibling `test()` calls
— so they cannot be distinguished without an occurrence index.)

### Fix: conservative merge, same ID scheme

Renaming IDs with occurrence suffixes would change the canonical scheme on
every consumer (`fail_to_pass.json`, `pass_to_pass.json`, all committed
evidence). Instead the collision semantics are made *safe*:

- `factory/stages/profile.py::_effective_status` — an ID counts as
  `"passed"` only when **every** recorded occurrence passed.
- `factory/templates/tests/compute_reward.mjs` — `statusById` now applies
  the same merge (previously last-write-wins, which could mask a failing
  duplicate).

Consequence: a duplicated-title test that fails can only ever *lower* a
reward, never be hidden by a passing sibling. All 5 task packages were
regenerated with the fixed verifier (identical md5 across packages).

## 2. Flake quarantine — implemented in the profile stage

`pipeline.baseline_runs: 3` in `factory/config.yaml`. S1 now runs the full
suite `n` times inside the env image and emits `pass_to_pass` as the
**intersection of green IDs across runs** (`quarantine.json` records
per-run stats + dropped IDs). A suite run that exits non-zero / emits no
JSON is **retried once** with a log line (the V5 transient flake fired
again on baseline 1 attempt 1 of this run — the retry recovered it, see
`test-stdout-run1-1.txt` vs `-2.txt`).

### Result of this run

| run | unique IDs | green |
|-----|-----------|-------|
| 1 | 5130 | 5130 |
| 2 | 5130 | 5130 |
| 3 | 5130 | 5130 |

**Quarantined this run: 0 IDs** — `pass_to_pass.json` remains 5130 IDs.

### Status of the known flaky ptp

`[zod] src/v4/classic/tests/to-json-schema.test.ts > a registry of records
with numeric keys converts in linear time` zeroed oracle runs in V6 and V9
(both under heavy load — the clean-room dind and a busy host). It was green
in all 3 baselines here, so it stays; the quarantine mechanism will drop it
automatically on any profile run where it fails. This is the intended
trade-off: the gate stays strict (any ptp failure → 0), and profiling-time
quarantine is the sanctioned channel for removing unstable IDs.

## Artifacts

- `runs/20261204-145858/profile/quarantine.json` — per-run stats + dropped IDs
- `runs/20261204-145858/profile/run-{1,2,3}.json` — raw vitest JSON per run
- `runs/20261204-145858/profile/test-stdout-run1-{1,2}.txt` — the retry in action
