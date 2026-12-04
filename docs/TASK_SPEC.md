# Task Package Specification

Every generated task is a **Harbor v0.25.x** package with the layout below.
This spec is the contract both the golden task (M1) and the factory templates
implement. It is derived from `harbor task init --no-package` output plus the
corrections recorded in [`DECISIONS.md`](DECISIONS.md).

## 1. Layout

```
tasks/<task-id>/
├── instruction.md          # ONLY file the evaluated agent sees.
│                           # Full spec, no test code, no hints about test names.
├── task.toml               # schema_version = "1.4"
├── environment/
│   └── Dockerfile          # node:24 pinned by digest; clone zod;
│                           # checkout base_commit; pnpm i --frozen-lockfile; pnpm build
├── solution/
│   ├── solve.sh            # cd /app && git apply /solution/solution.patch && pnpm build
│   └── solution.patch      # reference implementation (source only, NO tests)
└── tests/
    ├── test.sh             # copies feature tests into repo, runs vitest JSON reporter,
    │                       # computes reward, writes /logs/verifier/reward.txt
    ├── compute_reward.py   # reward logic (section 4)
    ├── fail_to_pass.json   # list of new feature test IDs
    ├── pass_to_pass.json   # existing regression test IDs (full zod suite at base)
    └── feature/<name>.test.ts
```

## 2. task.toml

```toml
schema_version = "1.4"

[metadata]
repo = "colinhacks/zod"
repo_url = "https://github.com/colinhacks/zod"
base_commit = "e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653"
base_tag = "v4.5.4"
license = "MIT"
task_type = "feature"
variation_axis = "<one of the axes in BRIEF.md §6>"
generator = "panini-task-factory <version>"

[verifier]
timeout_sec = 900.0
environment_mode = "shared"

[agent]
timeout_sec = 1800.0

[environment]
build_timeout_sec = 1200.0
```

Validate against `harbor task schema` / `harbor lint`. If a field name differs
in 0.25.0, follow the schema and keep custom fields under `[metadata]`.

## 3. Environment Dockerfile requirements

- Base image `node:24` pinned **by digest** (never a moving tag).
- `git clone` zod, `git checkout <base_commit>`.
- Corepack-enabled `pnpm@10.12.1`; `pnpm install --frozen-lockfile`; `pnpm build`.
- Working directory `/app`.
- **Must NOT contain** feature tests or anything from `tests/` — Harbor's
  `agent-image-test-leak` rule.
- All test-time dependencies (vitest, typescript) must already be present in
  this image — the verifier must not install or download anything.

## 4. Reward logic (`test.sh` → `compute_reward.py`)

1. Copy `/tests/feature/*.test.ts` into `packages/zod/src/v4/classic/tests/`
   (or the module's own test folder for non-classic features).
2. Run `pnpm vitest run --project zod --reporter=json --outputFile=/logs/verifier/results.json`.
   Do **not** abort on test failure.
3. Map results to canonical IDs. vitest's JSON reporter emits **two entries
   per file** — one for the runtime run and one for the typecheck run (its
   first `ancestorTitle` is the relative file path). The canonical ID scheme
   is:
   - runtime:    `[zod] <relpath> > <ancestor> > ... > <test>`
   - typecheck:  `[zod:typecheck] <relpath> > <ancestor> > ... > <test>`
   where the hierarchy joins `ancestorTitles` + `title` with ` > ` (for
   typecheck entries the duplicated leading path is dropped). This is the
   same scheme used to build `fail_to_pass.json` / `pass_to_pass.json`.
4. **If any pass_to_pass ID is not `"passed"` → reward = 0.0.**
5. Otherwise `reward = (fail_to_pass passed) / (fail_to_pass total)`.
6. Write the float to `/logs/verifier/reward.txt`; also write a CTRF/summary
   JSON to the logs dir.
7. A missing results file or a crash must still write `0.0` plus a clear
   error — a run never returns null.

## 5. Test-file requirements

Every `feature/*.test.ts` must include both:

- **Runtime assertions** — `expect(...)`, and
- **Type assertions** — `expectTypeOf(...)`, enforced by zod's vitest
  typecheck (tsc).

A solution that works at runtime but ships wrong TypeScript types must fail.
Type-assertion counts per task are reported in `reports/summary.md`.

### nop = 0.0 design rules (learned from real failures — see `failures/README.md`)

Every `fail_to_pass` ID — runtime *and* typecheck entry — must fail on the
unmodified base. Three failure modes were hit during bring-up:

1. **No baseline-only assertions.** Anything true on pristine code cannot
   stand alone: absence assertions ("X doesn't leak"), lax bounds
   ("cap larger than the count"), valid-input checks, and single-issue
   error paths. Pair each with a behavioural assertion that requires the
   feature.
2. **Params bags are permissive.** Unknown params are spread into `def`
   by `normalizeParams`, and params types tolerate extra keys — so
   `schema.def.<feature>` may *exist at runtime* on pristine while the
   property only *typechecks* with the feature. Assert `.def.<feature>`
   (a typecheck-time failure on pristine) plus behaviour.
3. **Typecheck failures must live inside the test body.** vitest
   attributes tsc errors to the test containing the offending line;
   module-scope errors are "unhandled" and fail no entry. A compile-only
   assertion (`schema.def.fallback`, `satisfies ParseContext`) must be a
   statement inside `test(...)`, not a top-level sentinel.

## 6. Verification commands (authoritative)

```bash
harbor lint tasks/<id>                                   # static hygiene
harbor run -p tasks/<id> -a nop    -k 1 -o <out> --no-delete -y   # expect 0.0
harbor run -p tasks/<id> -a oracle -k 1 -o <out> --no-delete -y   # expect 1.0
harbor check tasks/<id>                                   # LLM rubric review
```

All four outputs are saved under `evidence/` per task.

> **Lint note (verified on harbor 0.25.0):** `harbor lint` flags
> `environment_mode = "shared"` via the `shared-verifier` rule. That finding
> is **intentional** — shared mode is required so the verifier sees the
> agent's changes (ADR-002). The task's lint baseline is therefore
> `harbor lint <task_dir> --ignore shared-verifier`; all other rules must be
> clean.
