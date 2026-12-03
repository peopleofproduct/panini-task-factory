# Add `z.gstin()` — GSTIN string format with mod-36 checksum

Zod already ships string-format schemas for identifiers like `z.email()`,
`z.uuid()`, and `z.hostname()`. Add a new top-level string format,
`z.gstin()`, that validates **Indian GST Identification Numbers (GSTIN)**,
including verification of the mod-36 check character.

## API

```ts
z.gstin()                    // -> ZodCustomStringFormat<"gstin">
z.gstin({ error: "msg" })    // accepts the same params as other string formats
```

The function must be exported from the top level of `zod/v4` (i.e. available
as `z.gstin` after `import * as z from "zod/v4"`), consistent with how
`z.hostname()` / `z.hex()` are exported today. `z.infer` of the resulting
schema is `string`, and `schema._zod.def.format` is the literal `"gstin"`.

## Validation rules

A GSTIN is exactly **15 characters**:

| Position(s) | Content |
|-------------|---------|
| 1–2         | 2-digit state code (`[0-9]{2}`) |
| 3–7         | 5 uppercase letters (PAN surname block) |
| 8–11        | 4 digits (PAN sequence) |
| 12          | 1 uppercase letter (PAN check letter) |
| 13          | Entity code — alphanumeric, but not `0` (`[1-9A-Z]`) |
| 14          | Literal `Z` |
| 15          | **Mod-36 check character** (see below) |

The full structural pattern is equivalent to:

```
^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$
```

Validation is **case-sensitive** (lowercase input fails) and the check
character **must** be verified — a structurally valid 15-character string
with a wrong last character is invalid.

### Mod-36 check character

Computed over the first 14 characters:

1. Map each character to a digit: `'0'–'9'` → 0–9, `'A'–'Z'` → 10–35.
2. Alternating weight: index 0 → factor 1, index 1 → factor 2, index 2 → 1,
   and so on (even indices → 1, odd → 2).
3. For each position, compute `value * factor`, then add
   `floor(product / 36) + (product % 36)` to a running sum.
4. Check digit value = `(36 - (sum mod 36)) mod 36`; map back to a character
   using the same alphabet (`0-9`, `A-Z`).

The 15th input character must equal the computed check character.

## Errors and JSON Schema

- A failing parse produces an issue with `code: "invalid_format"` and
  `format: "gstin"` (the standard string-format issue shape; non-string input
  still produces `invalid_type`).
- `z.toJSONSchema(z.gstin())` must emit `{ "type": "string", "format": "gstin" }`.
- Standard string-format params (e.g. a custom `error` message, `abort`)
  work the same as on `z.stringFormat(...)`.

## Examples

```ts
z.gstin().parse("29ABCDE1234F1ZW"); // ok — check char 'W' is correct
z.gstin().parse("29ABCDE1234F1Z5"); // throws — valid shape, wrong check char
z.gstin().parse("29abcde1234f1zw"); // throws — lowercase
```

## Non-goals

- No `zod/v4-mini` variant is required.
- Do not change the behaviour of any existing format or schema.
- Do not add network calls or external dependencies; implement the checksum
  in plain TypeScript inside the package.
