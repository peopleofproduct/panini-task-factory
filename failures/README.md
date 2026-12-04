# failures/

Failed validation attempts — kept as evidence that the gate rejects
weak tasks, not just weak agents. Each entry: what failed, root cause,
and the fix that brought it to nop=0.0 / oracle=1.0. Full before/after
state lives in git history; summaries per `evidence/<task>/`.

## zod-gstin — oracle 0.9375 (first oracle run)

- **Symptom:** one feature test failed under the reference patch.
- **Cause:** a hand-written GSTIN vector `29AICE1234F1Z` was 14 chars —
  the PAN segment needs 5 letters, `AICE` is 4.
- **Fix:** vector corrected to `29AICDE1234F1ZH` (valid check char via
  mod-36). Also the reason the mutation-derived edge vector was added:
  `I` at an odd index hits the `/36` divisor boundary.

## zod-unique — nop 0.0455 (first validate)

- **Symptom:** 2/44 fail_to_pass entries passed on pristine.
- **Cause:** the "`unique()` does not leak onto non-array schemas" test
  asserts *absence* — it passes without the feature.
- **Fix:** folded into a test that constructs `.unique()` first, so it
  fails on pristine.

## zod-max-issues — nop 0.21875 (first validate)

- **Symptom:** 7/26 entries passed on pristine.
- **Cause:** tests asserting baseline behaviour (absent/undefined param
  → all issues, cap larger than count, valid input, single-issue union)
  pass while the param is silently ignored.
- **Fix:** every test now pairs its baseline assertion with a cap
  assertion that requires the feature.

## zod-du-fallback — oracle 0.0 + nop 0.59 (first two validates)

- **Symptom 1 (oracle 0.0):** the packaged `solution.patch` was a stale
  pre-fix diff — its overload made `params` required, so every 2-arg
  `z.discriminatedUnion(disc, options)` call in the repo failed
  typecheck ("Expected 3 arguments"), torching 43 pass_to_pass tests.
- **Fix 1:** declared overloads + a loose implementation signature on
  both `_discriminatedUnion` and `discriminatedUnion`; regenerated the
  patch from the verified container.
- **Symptom 2 (nop 0.25):** typecheck entries compiled on pristine —
  `LoosePartial`-style params tolerate the extra `{ fallback }` key, and
  `def.fallback` is even populated at runtime by `normalizeParams`
  spreading unknown params into `def`.
- **Fix 2:** every surviving test now asserts `schema.def.fallback` in
  its body — a property that only *typechecks* with the feature's def
  type — alongside behavioural assertions that fail at runtime on
  pristine.

## Pattern learned (encoded in S7 guidance)

Any assertion that is *true on the pristine base* must not stand alone
in a feature test — pair it with a behavioural assertion requiring the
feature. Module-scope type errors are not attributed to typecheck test
entries; a compile-failing expression must live **inside the test body**.
