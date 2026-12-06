# Judges' guide — criteria → evidence

Where each Track-1 criterion is demonstrated, and an honest statement of
what is proven versus what remains to be exercised with live credentials.

| Criterion | Evidence | Honest status |
|---|---|---|
| Working implementation & repeatability (25%) | `evidence/checkpoints/P0-preflight.md` — S1→S8 verified end-to-end in a fresh clone (9m55s); `runs/20261204-181743/` — 5 ideas → 2 packaged; `runs/p4b-resume-demo/` — `kill -9` mid-run → `--resume` with zero re-billed LLM calls | ✅ Proven on the replay backend (`PANINI_OFFLINE=1`), real Docker validation throughout. Live model generation is wired and preflight-checked but has not yet executed — see limitations. |
| Validity & validation evidence (25%) | `make validate` on `examples/golden/` — lint rc=0, **nop=0.0, oracle=1.0×3**; `verdicts.json` mutation `kill_rate 0.92–1.0`; `runs/fault-i-type-break/` — a patch passing all runtime tests but declaring `ZodCustomStringFormat<"gstinX">` scored 15/16 = **0.9375** | ✅ Strongest area — wrong-behavior detection is demonstrated, not asserted (fault matrix g–j caught bad patches, nop-passes, type lies, empty harvests). |
| Meaningful variation (20%) | `examples/golden/` spans 5 behavioral axes — string-format-checksum, numeric-money, error-reporting, object-collection, composition-union; `diversity.py` enforces distinct axes before build | ✅ Tasks differ in rules/behavior, not names. Pipeline-generated spread demonstrated at n=2; larger sweeps need a live run. |
| Original approach & engineering judgement (15%) | Information barrier between implementer and testgen (`BRIEF.md`, barrier check in `P0-preflight.md` §P5); novelty checked against upstream `main` not just the base commit (`docs/NOVELTY.md`); runtime+type-level grading; free-grep → haiku-judge → sonnet ordering; per-call budget projection | ✅ Deliberate, documented choices. Limitations are stated below and in `docs/RISKS.md` + `evidence/flake_quarantine.md`. |
| Practical impact & communication (15%) | Tasks are Harbor-native and un-gameable: nop=0 means empty solutions score nothing; mutation-validated tests can't be satisfied by stubs; 3-command jury path in README | ✅ High practical value for grading coding agents; communication is this repo + the submitted deck. |

## Stated limitations (not hidden)

1. **Live generation is the one unexecuted step.** Every stage, fault path,
   budget gate, and resume path is verified — via a deterministic replay
   backend built from golden-derived fixtures. The `anthropic-api` backend
   is implemented, fail-fast-checked, and budget-capped, but its first real
   run is pending credentials. Validation (`S6–S8`) is real Docker output
   regardless of backend.
2. **Generated breadth shown at n=2.** The funnel, gates, and packaging all
   generalize (identical output across re-runs); a larger generated corpus
   needs a live `--n 5/8` run per `docs/RUNBOOK-paid-run.md` (worst case
   $4.95 vs the $30 cap).
3. **Partial-reward check skips when a patch can't be halved cleanly** —
   recorded as `skipped` in the verdict, never silently dropped.
4. **Known oracle flake** — `to-json-schema` regressed once at 246ms vs a
   230ms threshold under docker load; quarantined in
   `evidence/flake_quarantine.md` and fixed by shipping `sandbox.sh` with
   the task (artifact_flake, not a task bug).

## Fastest jury paths

```bash
make setup                                     # ~90s
make validate                                  # real Docker validation, no key needed
PANINI_OFFLINE=1 PANINI_LLM_BACKEND=mock \
  .venv/bin/factory run --n 2 --out out/replay-demo   # full pipeline, ~10 min
cp .env.example .env                           # paste ANTHROPIC_API_KEY →
.venv/bin/factory run --n 1 --out tasks/       # live generation, ~15 min
```
