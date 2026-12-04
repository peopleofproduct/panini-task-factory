# reserve/

Candidate task ideas that passed ideation + novelty screening but were
not selected for the shipped five (one per axis). When `factory run`
executes end-to-end, S4 fills this directory with full candidate specs;
entries here are the seeds on the backlog, each novelty-checked against
upstream `main` at the time noted.

| seed | axis | novelty verdict (upstream main) | notes |
|------|------|-------------------------------|-------|
| `z.string().iban()` | string-format-checksum | **REJECTED — exists** (`z.iban()`, `core/regexes.ts:106`) | the brief's demo-rejection example |
| `z.currencyCode()` | numeric-money | REJECTED — exists | kept as evidence in `evidence/novelty_rejections.md` |
| `.deepPartial()` | object-collection | REJECTED — exists in `zod/mini` | |
| `.sparse()` on `z.array()` | object-collection | novel (v3-era API removed in v4) | allows `undefined` holes; would be a 6th task if another collection slot opens |
| `.renameKeys()` / key-mapping on `z.object()` | object-collection | novel | parse-path surgery (rename must run pre-shape-validation) — sized but not built |
| `z.number().finite()` | numeric-money | novel at HEAD (`$ZodCheckFinite` is commented out in v4.5.4) | restores a designed-but-disabled check; risk: overlaps numeric-money slot already used |
| `.toSet()` on `z.array()` | composition-union | novel | output-type transform `T[] → Set<T>` |
| `z.toJSONSchema` option for `oneOf` on all exclusive unions | json-schema-output | needs scoping | sixth axis, unallocated |

Reserve entries carry `base_commit e8e206fa` scope by inheritance; any
one of them can be promoted to a full task by running the same
patch + tests + validate + mutate contract used for the shipped five.
