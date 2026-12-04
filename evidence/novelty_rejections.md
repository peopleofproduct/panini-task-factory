# Novelty gate (S3) — rejected and accepted ideas

Method: every candidate is grepped against `colinhacks/zod@main`
(cloned to `/tmp/zod-upstream` during generation). A candidate is rejected
if the same public API, semantics, or format already exists upstream; a
name collision without semantic overlap does not reject. These greps are
the manual equivalent of stage S3 in `factory/stages/novelty.py`, which
runs the same check on every LLM-proposed candidate when credentials are
available.

## Rejected (exists upstream → factory must not accept)

| seed / candidate | evidence of upstream presence |
|------------------|-------------------------------|
| `z.iban()` (string-format axis seed; also the brief's demo example) | `core/regexes.ts:106` exports `iban` regex; `classic/schemas.ts:1043` exports `iban()` returning `ZodIBAN`; `"iban"` in the format union at `core/checks.ts:714` |
| `z.currencyCode()` (numeric-money axis seed) | `currencyCode` regex in `core/regexes.ts`; exported in `mini/schemas.ts`; covered by `mini/tests/string.test.ts` |
| `deepPartial` / `.deepPartial()` (object-composition seed) | `deepPartial` present in `mini/external.ts` + `mini/tests/deep-partial.test.ts` and `core/compile.ts` |
| "union fallback" as retry-all-options | `unionFallback?: boolean` on `$ZodDiscriminatedUnionDef` (`core/schemas.ts`), public param in `classic` + tested in `discriminated-unions.test.ts` — **however** a dedicated `fallback` *schema* is different (see accepted) |

## Accepted (absent upstream → built and validated)

| feature | negative evidence (no hits) |
|---------|-----------------------------|
| `z.gstin()` | `gstin`, `mod36`, `mod_36`, `mod-36` — zero hits under `src/` |
| `.maxDecimals(n)` | `maxDecimals`, `decimalPlaces` API, `z.decimal` — zero hits (only unrelated `decimal` regex/`floatSafeRemainder` internals) |
| `.unique()` on `z.array()` | `.unique(`/`distinct(` as methods — zero hits in `classic`/`core` schemas (`uniqueItems` only appears in the JSON-Schema vocab type) |
| `{ maxIssues }` parse option | `maxIssues`, `max_issues`, `issueLimit`, `issueBudget`, `max_errors` — zero hits repo-wide |
| `{ fallback }` on `z.discriminatedUnion()` | `fallback` on the DU def / a fallback-branch param — zero hits; only `unionFallback: boolean` exists, which merely retries tagged options |

## Automated gate run — checkpoint V3 (2026-12-04)

`stages.novelty.run` invoked directly on 4 hand-supplied candidates
(runs `20261204-092613` pre-fix, `20261204-092908` post-fix). Upstream:
`origin/main @ 9758cb66` (2026-12-02).

| candidate | layer | decision record |
|-----------|-------|-----------------|
| `zod-iban` | upstream-grep | **rejected** — `iban` hits 10 files under `packages/zod/src` incl. `classic/schemas.ts`, `core/regexes.ts`, `classic/tests/iban.test.ts` |
| `zod-currency-code` | upstream-grep | **rejected** — `currencyCode` hits 7 src files incl. `classic/schemas.ts`, `mini/schemas.ts`, `core/regexes.ts` |
| `zod-gstin` | upstream-grep → llm-judge | grep layer: **zero src hits** → proceeded to LLM judge → `FileNotFoundError: 'claude'` (no credentials — undecided, blocked) |
| `zod-ifsc` | upstream-grep → llm-judge | same — **zero src hits** → judge layer blocked (no credentials) |

**Gate fix during V3** (`factory/stages/novelty.py`, commit at V3):
`_candidate_terms` previously grepped every ≥3-char title word, so common
prose ("for", "check", "Bank", "ZodStringFormat") matched thousands of
upstream files and **all four candidates rejected** — including the two
genuinely novel ones. Terms are now the candidate's coined identifiers
(tokens present in both `api_signature` and `title`, generic `Zod*` type
names excluded), and grep is scoped to `packages/zod/src` — docs/logo/
workflow hits no longer count as API presence (an incidental "gstin" match
in `docs/components/ecosystem.tsx` was itself a false positive).

## Notes

- Upstream `main` has moved to the "Nub" toolchain and restructures not
  present in v4.5.4; the pinned base commit predates it (see
  `docs/DECISIONS.md`). Novelty is always checked against upstream `main`,
  not the pinned tag.
- `z.iban()` is the worked example for the demo video's rejection gate:
  a candidate spec for "IBAN string format" must be refused by S3 because
  the format is already a first-class export upstream.
