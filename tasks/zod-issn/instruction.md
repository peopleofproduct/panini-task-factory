# `z.issn()`: ISSN string format

## Summary

Add `issn()`, a string format that validates an International Standard Serial Number (ISO 3297). It checks the shape (`NNNN-NNNN`) and the mod-11 check digit. It follows the same conventions as the existing string formats such as `z.email()`, `z.uuid()` and `z.creditCard()`.

## Public API

```ts
export function issn(
  params?: string | (core.$ZodStringFormatParams & { hyphen?: boolean })
): ZodISSN;
```

```ts
export interface ZodISSN extends ZodStringFormat {
  // same surface as the other string-format schema types
}
```

- `ZodISSN` is exported alongside the other `Zod*` string-format types.
- A string argument is shorthand for `{ error: "<string>" }`, as with the other formats.
- `hyphen` defaults to `true`.
- The result is chainable like any other string-format schema (`.optional()`, `.refine()`, `.brand()`, and so on).
- Parsing returns the input string unchanged. There is no normalization.

## Behaviour rules

1. **Shape.** By default, a valid value is exactly 9 characters: seven digits (`0-9`), a hyphen, then a digit or uppercase `X`. The hyphen sits at index 4, giving `NNNN-NNNN`. Only ASCII digits are accepted.
2. **Check digit.** Let `d[0..6]` be the first seven digits, ignoring the hyphen. Then:
   `check = (11 - (Σ d[i] · (8 − i) for i = 0..6) mod 11) mod 11`.
   The eighth character must equal `check`. A `check` of 10 is written as `X`.
3. **Case.** Only uppercase `X` is valid as the check character. Lowercase `x` is rejected.
4. **Hyphen option.**
   - `{ hyphen: true }` (the default) requires the hyphen at index 4.
   - `{ hyphen: false }` accepts exactly 8 characters with no hyphen. The check-digit rule is unchanged.
   - Each mode rejects the other's form. `z.issn()` rejects `03178471`, and `z.issn({ hyphen: false })` rejects `0317-8471`.
5. **No trimming.** Leading or trailing whitespace causes rejection. Internal whitespace does too.
6. **Failure shape.** A string that fails any of the rules above produces a single issue:
   ```ts
   {
     code: "invalid_format",
     format: "issn",
     path: [...],
     message: "Invalid ISSN"   // default; overridable via `error` / `message` params
   }
   ```
   A malformed shape and a bad check digit produce the same issue. Custom `error` params and locale-level error maps apply as they do for other formats.
7. **Non-strings.** Non-string input fails with the standard `invalid_type` issue (`expected: "string"`), before any format check runs.
8. **Empty string.** `""` fails with `invalid_format`, `format: "issn"`.

## Worked examples

Check-digit arithmetic for `0317-8471`:
digits 0,3,1,7,8,4,7 with weights 8,7,6,5,4,3,2 give 0+21+6+35+32+12+14 = 120. 120 mod 11 = 10, and 11 − 10 = 1, so the check digit is `1`.

```ts
z.issn().parse("0317-8471");               // ok → "0317-8471"
z.issn().parse("0317-8470");               // throws invalid_format (check digit should be 1)
z.issn({ hyphen: false }).parse("03178471"); // ok
z.issn().parse("03178471");                // throws invalid_format (hyphen required)
z.issn({ hyphen: false }).parse("0317-8471"); // throws invalid_format
z.issn().parse("0317-847x");               // throws invalid_format (lowercase x)
z.issn().parse(" 0317-8471");              // throws invalid_format (whitespace)
z.issn().parse("031-78471");               // throws invalid_format (hyphen misplaced)
z.issn().parse("");                        // throws invalid_format
z.issn().parse(31788471);                  // throws invalid_type (expected string)
z.issn("Not an ISSN").safeParse("x").error?.issues[0].message; // "Not an ISSN"
```

**Check digit `X`.** `0000-006X` is valid: only d[6] = 6 is non-zero, so the sum is 6·2 = 12. 12 mod 11 = 1, and 11 − 1 = 10, which is written `X`.
- `z.issn().parse("0000-006X")` is ok.
- `z.issn().parse("0000-0060")` throws `invalid_format`.
- `z.issn().parse("0000-006x")` throws `invalid_format`.

**Check digit `0`.** The `mod 11` outer step maps 11 to 0. For example, a weighted sum divisible by 11 gives check digit `0`. `0000-0000` is valid (sum 0, check 0).

Failure output with `safeParse`:

```ts
z.issn().safeParse("0317-8470");
// { success: false, error: ZodError { issues: [{
//   code: "invalid_format", format: "issn", path: [], message: "Invalid ISSN"
// }] } }
```

## Edge cases

- `X` as the check character is only valid when the weighted sum has remainder 1 mod 11. In every other case an `X` is rejected.
- `X` is not allowed anywhere except the final position.
- Whitespace around the value is never stripped. Pair with `.trim()` on a plain `z.string()` upstream if that is wanted.
- Hyphen variants (en dash, non-breaking hyphen, and similar) are rejected.

## Non-goals

- No `ISSN-L`, `eISSN` or `pISSN` distinction, and no lookup against the ISSN registry.
- No `urn:issn:` prefix handling, and no `ISSN ` text prefix.
- No normalization, such as inserting or removing the hyphen, uppercasing `x`, or trimming.
- No validation of the first seven digits beyond being digits (no reserved-range checks).
- No JSON Schema `format` mapping guarantee beyond whatever the existing string-format machinery does by default.
- No changes to the behaviour of existing string formats.
- No ISBN, ISMN or other ISO identifier support. Those would be separate features.

## Note on the source spec

The candidate's edge case lists `'0000-001X'` as a valid X-check example. By the stated formula it is not valid: the sum is 2, giving check digit `9`. The document above uses `0000-006X` instead. Please confirm that substitution before this is handed to a contributor.
