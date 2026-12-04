# Add `z.array(T).unique()` — distinct-element constraint

Add a chainable check `.unique()` to array schemas that requires every
element to be distinct under deep equality. This is useful for tag lists,
IDs, coordinate sets, and any collection where silent duplicates corrupt
downstream logic.

## API

```ts
z.array(z.string()).unique()                    // all strings distinct
z.array(z.object({ id: z.number() })).unique()  // deep-equality dedup
z.array(z.number()).unique("must be distinct")
```

The method signature is `unique(params?): this` — chainable like
`.nonempty()`, accepting the same params (a string error message or an
options object such as `{ error }` / `{ abort }`). `z.infer` stays
`T[]`.

## Semantics

- An array passes iff **no two elements are equal** under the
  deep-equality relation defined below.
- Equality is **structural over JSON-compatible structures**:
  - primitives compare by value with SameValueZero semantics —
    `NaN` equals `NaN`, `0` equals `-0`, `"1"` does not equal `1`;
  - arrays are equal when they have the same length and element-wise
    equal items;
  - plain objects are equal when they have the same set of own
    enumerable keys and equal values per key — **key order is
    irrelevant**;
  - anything else (class instances, `Map`, `Set`, `Date`, functions)
    compares by **reference identity only**.
- The check runs on the parsed array (after element-level transforms), so
  it dedupes on output values.
- Empty and single-element arrays always pass.
- At most **one** violation is reported per parse (the first duplicate
  found, scanning left to right); the check does not emit one issue per
  duplicate pair.

## Errors

- A failing array produces a `custom` issue whose `params` object
  contains:
  - `reason: "duplicate_element"`
  - `index` — the index of the offending element (the **later**
    occurrence)
  - `duplicate_of` — the index of the earlier equal element
- The issue `path` points at the array itself (e.g. `["items"]` when the
  array is a property of an object), not at an element index.
- Standard check params (`error` message, `abort`) behave as on
  `.nonempty()`.

## JSON Schema

`z.toJSONSchema(z.array(z.string()).unique())` must emit
`{ "type": "array", "items": { "type": "string" }, "uniqueItems": true }`.

## Examples

```ts
const tags = z.array(z.string()).unique();
tags.parse(["a", "b"]);        // ok
tags.parse(["a", "b", "a"]);   // throws — custom issue, params.index: 2

z.array(z.object({ x: z.number() })).unique()
  .parse([{ x: 1 }, { x: 1 }]); // throws — deep-equal duplicates

z.array(z.nan()).unique().parse([NaN, NaN]); // throws — NaN dedupes with itself
```

## Non-goals

- No standalone `z.set()`/`z.uniqueArray()` schema; this is a method on
  existing array schemas only.
- No key-selector variant (`uniqueBy`); the check compares whole
  elements.
- Do not change `.min()`, `.max()`, `.length()`, or any existing array
  check's behaviour.
- No new dependencies; implement the deep-equality comparison in plain
  TypeScript inside the package.
