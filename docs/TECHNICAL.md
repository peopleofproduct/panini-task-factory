# TECHNICAL.md — Panini Task Factory

Technical explanation required by the hackathon brief: architecture,
design decisions, assumptions, reused components, models and tools
declared, variation strategy, and limitations.

## Architecture

```
factory/
├── cli.py            # run | profile | validate | report
├── config.yaml       # model pins, axes, thresholds, paths
├── adapters/zod.py   # RepoAdapter: workdir, build/test cmds, ID canonicalization
├── llm/client.py     # claude -p (headless) or Anthropic API; logs every call
├── stages/
│   ├── ideate.py     # S2: ~15 candidates w/ axis, signature, edge cases
│   ├── novelty.py    # S3: reject anything present in upstream main
│   ├── diversity.py  # S4: ≤1 task/axis + spec-similarity cap
│   ├── spec.py       # S5: instruction.md authoring
│   ├── implement.py  # S6a: reference patch (separate context from tests)
│   ├── testgen.py    # S6b: feature tests (does NOT see the patch)
│   ├── validate.py   # S7: lint + nop/oracle/partial matrix + repair loop
│   ├── mutate.py     # S7b: mutation testing on added lines
│   └── package.py    # S8: assemble tasks/, reserve/, failures/
└── harbor_runner.py  # harbor 0.25.x invocation + result parsing
tasks/<id>/           # task.toml, environment/Dockerfile, instruction.md,
                      # solution/{solve.sh,solution.patch},
                      # tests/{test.sh,compute_reward.mjs,
                      #        fail_to_pass.json,pass_to_pass.json,feature/}
```

Pipeline: `S1 profile → S2 ideate → S3 novelty → S4 diversity →
(S5 spec, S6a patch, S6b tests, S7 validate, S7b mutate) × candidate →
S8 package`. S6a and S6b run in **separate LLM contexts** — the test
writer never sees the reference implementation, which prevents
solution-shaped tests (the information barrier from ARCHITECTURE.md).

## Key decisions

- **Pin zod v4.5.4, not `main`.** Upstream main moved to the "Nub"
  toolchain (`nub run build`, `nub exec vitest`) — evaluation images and
  agents would inherit churn. v4.5.4 is stable, `pnpm`-based, and tagged.
- **Shared verifier environment.** The verifier copies feature tests into
  the agent-modified source tree and re-runs the suite — required to
  observe the agent's edits. `harbor lint` flags `shared-verifier`; we
  run lint with that single rule ignored (see `lint_ignore_rules` in
  config.yaml). Everything else is clean.
- **Vitest dual-entry canonicalization.** `--project zod` yields a
  runtime entry `[zod] <file> > <test>` and a typecheck entry
  `[zod:typecheck] <file> > <test>` per file. `fail_to_pass` /
  `pass_to_pass` store canonical IDs — the typecheck half lets a task
  assert on `z.infer` types, not just runtime behaviour.
- **Reward = strict gate.** `compute_reward.mjs`: reward is 0.0 if *any*
  pass_to_pass test fails, else the fraction of fail_to_pass tests that
  pass. Nop must be 0.0, oracle 1.0.
- **Mutation testing as the coverage gate (S7b).** Comparator-flip,
  drop-statement, off-by-one, and bool-literal mutants applied to added
  patch lines; each mutant is evaluated by the task's own feature tests.
  Target ≥0.80, floor 0.60. Two documented survivors across five tasks —
  both unreachable defensive guards, both analysed in the evidence
  reports.
- **Golden-task-first.** `examples/golden/zod-gstin` was built and
  validated by hand before any pipeline code ran — every template,
  test-ID scheme, and reward contract in the factory is derived from it.
  The five hand-authored golden tasks live in `examples/golden/`; `tasks/`
  is reserved for factory output.
- **node:24 pinned by digest** (`sha256:cc20f…`), zod cloned at the
  pinned commit inside the env image — no network at verify time.

## Variation strategy (one task per axis)

| axis | task | skills exercised |
|------|------|------------------|
| string-format-checksum | `z.gstin()` — mod-36 checksum | regexes, `_stringFormat` validator fn, `invalid_format` issues, JSON Schema `format` |
| numeric-money | `.maxDecimals(n)` | new `$ZodCheck` subclass, issue params, bag→JSON-Schema wiring, float-precision edge cases |
| object-collection | `.unique()` | deep-equality helper in `util`, `custom` issue params, `uniqueItems` emission |
| error-reporting | `{ maxIssues }` | `ParseContext` extension, all four error-assembly sites, derived surfaces (`message`, `treeifyError`) |
| composition-union | `{ fallback }` on DU | conditional generic widening of `output`/`input`/`optin`/`optout`, overload + impl signature split, dispatch order vs `unionFallback`, `oneOf` branch |

Diversity enforced by S4 (axis uniqueness + pairwise spec-similarity
cap 0.75). Pairwise: no two patches touch the same code path; issue
shapes differ (`invalid_format`/`too_big`/`custom`/capped-list/`oneOf`
branch).

## Models and tools declared

- **Devin (this agent)** — orchestration, task hand-authoring for the
  five validated samples, debugging, evidence generation.
- **Claude / Claude Code** — declared as the LLM backend for pipeline
  stages S2/S5/S6 (`factory/llm/client.py` supports `claude -p` headless
  and the Anthropic Messages API; model pins in `factory/config.yaml`).
  At this snapshot the machine has **no LLM credentials configured**, so
  the five shipped tasks were authored by hand on distinct axes using the
  same spec/validate/mutation contract the pipeline enforces; `factory
  run` end-to-end is exercised once a key is provided (see Limitations).
- Tools: Docker (colima), `harbor 0.25.0`, `pnpm`/`zshy`/`biome` inside
  the image, `vitest` (runtime + typecheck projects), Python 3.12 venv.

## Limitations

1. **No clean-room `factory run` yet** — LLM stages (S2, S5, S6a, S6b)
   need `ANTHROPIC_API_KEY` or `claude` CLI; neither is on this machine.
   LLM-free stages (S1 profile, S7 validate, S7b mutate, packaging) are
   exercised for real against all five tasks.
2. **Mutation mutators are lexical** — comparator-flip/drop/off-by-one
   over added lines, not a full AST mutator; equivalent mutants can
   survive (documented per task).
3. **`pass_to_pass` is a point-in-time snapshot** of the pinned base —
   a task that legitimately changes an existing test's expectation would
   need list surgery; none of the five do.
4. **Spec similarity is LLM-judged** in the pipeline; for the hand-built
   set, axis separation is argued in the variation table above.
5. Five validated tasks cover five of six declared axes; the sixth
   (json-schema-output) is partially exercised inside every task via
   `format`/`multipleOf`/`uniqueItems`/`oneOf` assertions but has no
   dedicated task.
