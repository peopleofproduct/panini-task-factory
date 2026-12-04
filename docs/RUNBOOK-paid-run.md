# RUNBOOK — first paid factory run

Two-stage plan: a $5 smoke (n=2) with a hard stop for human review, then the
$30 full run (n=8) reusing the smoke's caches and pipeline state. All budget
caps are hard gates enforced *before* every LLM call (worst-case projection),
so no call can push spend past a cap.

Prereq: `ANTHROPIC_API_KEY` in the environment (Devin secret — never commit)
or a logged-in `claude` CLI on PATH. `PANINI_OFFLINE` must NOT be set.

```bash
unset PANINI_OFFLINE            # critical: the offline guard blocks real calls
```

## Stage 1 — smoke run, n=2, cap $5

```bash
# 1. free GO/NO-GO — every row must be GO except key (which must say present)
.venv/bin/factory preflight

# 2. dry-cost projection — sanity: per-candidate worst <= cap, prompts <100k
.venv/bin/factory estimate --n 2 --show-payload

# 3. the paid smoke — budgets overridden on the CLI config copy
sed 's/run_budget_usd: 10.0/run_budget_usd: 5.0/' factory/config.yaml > /tmp/cfg-smoke.yaml
.venv/bin/factory run --n 2 --out tasks/ --config /tmp/cfg-smoke.yaml
```

The run **stops automatically after packaging** — `factory run` always exits
after the funnel report; there is no auto-continue. Human review gate:

- read `runs/<id>/factory.log` — every `[cost]` line, the funnel
- `runs/<id>/llm/usage.json` — per-stage/per-candidate tokens + dollars
- `runs/<id>/verdicts.json` — pass/fail + failure_reason per candidate
- `tasks/<id>/instruction.md` — read one by eye before approving Stage 2

## Stage 2 — full run, n=8, cap $30, resume-from-smoke

```bash
sed 's/run_budget_usd: 10.0/run_budget_usd: 30.0/' factory/config.yaml > /tmp/cfg-full.yaml
.venv/bin/factory run --n 8 --out tasks/ --config /tmp/cfg-full.yaml
```

Resume-from-smoke is built in: if Stage 1's run dir is kept and Stage 2 is
invoked with `--resume <smoke-run-id>`, every completed stage is skipped —
S1 profile, ideate, novelty and any finished candidates cost $0. If a fresh
run is preferred, the response cache (`runs/_llm-cache/`) still makes every
identical request free; only genuinely new prompts bill.

## Post-run validation (free — no LLM calls)

```bash
make validate                                   # lint + nop + oracle on tasks/
# harbor check (Haiku) on accepted tasks only — requires creds, ~$0.01/task
for t in tasks/*/task.toml; do .venv/bin/harbor check "$(dirname "$t")"; done
```

## Abort / rollback

- **Abort**: Ctrl-C once. `pipeline_state.json` + `runs/<id>/llm/usage.json`
  are written after every stage; resume with `factory run --resume <id>` —
  completed stages are not re-billed.
- **Hard stop**: `docker ps -q --filter name=panini | xargs -r docker rm -f`
  kills any in-flight trials; the state file remains resumable.
- **Rollback output**: `tasks/` is generated output — `git status` shows it
  untracked; delete the task dir to un-ship. Generated tasks are never
  committed to a release branch without `make validate` green.
- **Never** hand-edit a generated task — fix the generator and re-run
  (cache makes the re-run cheap; --no-llm-cache forces regeneration).

## Reading usage.json

`runs/<id>/llm/usage.json` → `total.cost_usd` is the run spend; `stages.<s>`
and `candidates.<id>` break down tokens + dollars; `cache_hits` and
`failed_attempts` count free replays and retried transports. The funnel line
`total LLM cost` comes from this file — it is the authoritative bill.

## Demo video — record DURING Stage 2

One run pays once: start the screen capture before `factory run --n 8` and
capture S2→S8 live (ideate list, novelty rejections, cost lines, mutation
kill rates, the funnel). The factory.log tail is the narration track; no
second run is needed for footage.
