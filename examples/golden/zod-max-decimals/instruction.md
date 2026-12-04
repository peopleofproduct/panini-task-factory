# Add `z.number().maxDecimals(n)` — decimal-place constraint

Add a chainable check `.maxDecimals(maximum)` to number schemas that limits
how many decimal places a value may have. This is useful for money, weights,
and other fixed-precision quantities, and complements `.multipleOf()`, which
is float-noise-prone for decimal steps.

## API

```ts
z.number().maxDecimals(2)          // at most 2 decimal places
z.number().maxDecimals(0)          // integers only
z.number().maxDecimals(2, { error: "too precise" })
```

The method signature is `maxDecimals(maximum: number, params?): this` —
chainable like `.multipleOf()`, accepting the same params (a string error
message or an options object such as `{ error }` / `{ abort }`). `z.infer`
stays `number`.

## Semantics

- A value passes iff its decimal representation contains **at most `maximum`
  digits after the decimal point**.
- "Decimal places" means the count in the value's *shortest* decimal
  representation (what `Number.prototype.toExponential()` produces without
  arguments), so `1.005` counts as **3** decimal places — binary
  floating-point storage noise must not inflate the count.
- Non-finite values (`NaN`, `±Infinity`) are already rejected by
  `z.number()`'s invalid-type check before this check runs; the check itself
  passes them through harmlessly.
- `maximum` is a non-negative integer count of decimal places; values with
  more places are rejected.

| input | `maxDecimals(2)` | `maxDecimals(0)` |
|-------|------------------|------------------|
| `12.34` | pass | fail |
| `5` | pass | pass |
| `0.3` | pass | fail |
| `1.005` | fail | fail |
| `-7.2` | pass | fail |
| `1e-7` | fail | fail |
| `100` | pass | pass |

## Errors

- A failing value produces a `too_big` issue with `origin: "number"`,
  `maximum` set to the decimal-place limit, and `inclusive: true`.
- Standard check params (`error` message, `abort`) behave as on
  `.multipleOf()`.

## JSON Schema

`z.toJSONSchema(z.number().maxDecimals(2))` must emit
`{ "type": "number", "multipleOf": 0.01 }` — i.e. `multipleOf` of
`10 ** -maximum`.

## Examples

```ts
const price = z.number().maxDecimals(2);
price.parse(12.34);   // ok
price.parse(2.999);   // throws — too_big, maximum: 2

z.number().maxDecimals(0).parse(3);   // ok
z.number().maxDecimals(0).parse(3.1); // throws
```

## Non-goals

- No standalone `z.decimal()` schema; this is a method on existing number
  schemas only.
- Do not change `.multipleOf()` or any existing check's behaviour.
- No new dependencies; implement the decimal-place counting in plain
  TypeScript inside the package.
