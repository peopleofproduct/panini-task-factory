# Validation summary — Panini Task Factory

Base repo: `colinhacks/zod` @ `e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653` (v4.5.4)
Environment image: `node:24` pinned by digest; zod cloned at the pinned commit,
`pnpm install --frozen-lockfile` + `pnpm build` baked into `panini-factory-env:zod-e8e206fa`.

Reward model (identical for every task): the verifier copies the feature test
file into the source tree, runs the full `zod` vitest project (runtime +
typecheck entries), then

- `reward = 0` if any `pass_to_pass` test did not pass
- `reward = ftp_passed / ftp_total` otherwise
- `nop` runs the verifier with no agent edits; `oracle` applies
  `solution/solution.patch`

## Validation matrix

| task | axis | feature tests | nop | oracle | mutation kill | harbor lint |
|------|------|---------------|-----|--------|---------------|-------------|
| `zod-gstin` | string-format-checksum | 8 (16 ids) | 0.0 | 1.0 | 12/12 (100%) | clean* |
| `zod-max-decimals` | numeric-money | 8 (16 ids) | 0.0 | 1.0 | 11/12 (92%) | clean* |
| `zod-unique` | object-collection | 21 (42 ids) | 0.0 | 1.0 | 11/12 (92%) | clean* |
| `zod-max-issues` | error-reporting | 13 (26 ids) | 0.0 | 1.0† | 4/4 (100%) | clean* |
| `zod-du-fallback` | composition-union | 12 (24 ids) | 0.0 | 1.0 | 12/12 (100%) | clean* |

\* `harbor lint` is clean bare — each task.toml carries
`[metadata.harbor.lint] ignore = ["shared-verifier"]`; the shared
environment is a deliberate design choice (the verifier must observe the
agent-modified sandbox; see `docs/DECISIONS.md`).

† V6 (3-run oracle, `evidence/checkpoints/V6.md`): 1.0 / 0.0 / 1.0 — the
zero was a flaky `pass_to_pass` timing test
(`to-json-schema.test.ts > a registry of records with numeric keys
converts in linear time`), not a task defect; all 26 fail_to_pass passed
in that run.

## Per-task detail

### zod-gstin — `z.gstin()` string format (mod-36 checksum)

- Patch: `packages/zod/src/v4/{classic/schemas,core/regexes}.ts` (+~30 lines)
- `core._stringFormat` with a validator function; emits `invalid_format` /
  `format: "gstin"`, `format: "gstin"` in JSON Schema
- Evidence: `evidence/zod-gstin/`
- Mutation: 100% — one edge-case vector (`29AICDE1234F1ZH`, divisor-36
  boundary) was added after S7b found a `/36`→`/37` survivor

### zod-max-decimals — `z.number().maxDecimals(n)`

- Patch: 5 files — new `$ZodCheckMaxDecimals`, `_maxDecimals` API,
  `decimalPlaces` helper in `core/util.ts` (shortest-representation
  counting, so `1.005` = 3 places), `bag.multipleOf` for JSON Schema
  `multipleOf: 10^-n`
- Emits `too_big` / `origin: "number"` / `inclusive: true`
- Mutation survivor (documented): `||`→`&&` flip in the non-number guard
  is unreachable — `z.number()`'s own `invalid_type` check rejects those
  inputs first

### zod-unique — `z.array(T).unique()`

- Patch: 6 files — `$ZodCheckUnique`, `_unique` API, `deepEqual` helper
  (SameValueZero semantics, structural equality over JSON-compatible
  structures, identity for class instances/Map/Set/functions)
- Issue: `code: "custom"`, `params: { reason: "duplicate_element",
  index, duplicate_of }`; at most one issue per parse
- JSON Schema emits `uniqueItems: true` (bag flag read by
  `arrayProcessor`)
- Mutation survivor (documented): `if (!Array.isArray(arr)) return;`
  drop — unreachable, the check only ever attaches to array schemas
- Note: `z.number()` rejects `NaN` at the element level, so NaN dedup is
  specified via `z.nan()`/`z.union` in the task spec

### zod-max-issues — `{ maxIssues }` parse option

- Patch: `core/schemas.ts` (`ParseContext.maxIssues`) + `core/parse.ts`
  (`finalizeIssues` helper applied at all 4 error-assembly sites)
- Caps the reported issue list at the first N in collection order;
  `0`/negative → failing parse with empty issues; applies to
  `parse`/`safeParse`/async variants; derived surfaces (`error.message`,
  `treeifyError`) reflect the cap
- Spec: truncation at report time — parsing itself still completes

### zod-du-fallback — `{ fallback }` on `z.discriminatedUnion()`

- Patch: 4 files — `fallback?: Fallback` on `$ZodDiscriminatedUnionDef`,
  `Fallback` generic widened through `$ZodDiscriminatedUnionInternals`
  (output/input/optin/optout include the fallback's types), declared
  overloads + loose implementation signature on both factories, parse
  dispatch before `unionFallback`, `unionProcessor` emits the fallback as
  an extra `oneOf` branch
- Distinct from existing `unionFallback: boolean`, which only re-tries
  the tagged options; `fallback` is a dedicated schema — need not be an
  object, need not contain the discriminator

## How each task resists trivial passes

- `nop = 0.0` on all five: every fail_to_pass entry requires the feature.
  Two failure modes were found and fixed during bring-up:
  1. Tests asserting *baseline* behaviour (`def.fallback` exists because
     unknown params are spread into def; `{ maxIssues: 50 }` is ignored)
     passed on pristine — each such test now pairs its baseline assertion
     with a behavioural one that fails without the patch.
  2. Typecheck-only entries compiled on pristine (excess params keys are
     tolerated) — every test now contains a compile expression that only
     typechecks with the feature's types (`schema.def.fallback`,
     `{ maxIssues }` in `ParseContext`, `.unique()` on arrays).
- Mutation testing (S7b) applies comparator-flip, drop-statement,
  off-by-one and bool-literal mutants to added lines; survivors above are
  analysed in `evidence/*/mutation-report.json` — all unreachable-code
  guards, no coverage gaps.

## Novelty

All five features were verified absent from `colinhacks/zod@main` at
generation time (greps recorded in `evidence/novelty_rejections.md`).
Notably `currencyCode` exists upstream (rejected axis seed) while
`unionFallback` exists but is semantically different from a dedicated
`fallback` schema.
