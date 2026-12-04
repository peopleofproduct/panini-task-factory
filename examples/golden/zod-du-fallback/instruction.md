# Add `{ fallback }` to `z.discriminatedUnion()` — catch-all branch

Add a `fallback` option to `z.discriminatedUnion()`: a dedicated schema
that parses inputs whose discriminator value matches **no** option.
Today such inputs fail with a "No matching discriminator" `invalid_union`
issue, and `unionFallback: true` merely retries every tagged option — it
cannot describe an intentionally loose catch-all shape (the common
"unknown event type" case in event/log schemas).

## API

```ts
const event = z.discriminatedUnion(
  "type",
  [
    z.object({ type: z.literal("click"), x: z.number(), y: z.number() }),
    z.object({ type: z.literal("scroll"), dy: z.number() }),
  ],
  { fallback: z.object({ type: z.string() }) }
);

event.parse({ type: "click", x: 1, y: 2 }); // parsed by the click option
event.parse({ type: "resize" });            // parsed by the fallback
```

`fallback` accepts **any schema** — it need not be discriminable, need
not be an object, and need not contain the discriminator key.

## Semantics

- Resolution order for an input:
  1. The discriminator lookup runs first; a matching option parses the
     input exactly as today.
  2. If no option matches and `fallback` is set, the input is parsed by
     `def.fallback` and its result (value or issues) is returned.
  3. Only when `fallback` is absent do the existing behaviours apply:
     `unionFallback`/`backward`-direction union matching, then the
     "No matching discriminator" `invalid_union` issue.
- `fallback` takes precedence over `unionFallback` when both are set.
- Non-object inputs still produce the existing `invalid_type`
  (`expected: "object"`) issue; `fallback` is only consulted for objects
  whose discriminator matches nothing.
- When the fallback itself fails, **the fallback's own issues** are
  reported (no `invalid_union` wrapper).
- `z.infer`/`z.input`/`z.output` include the fallback's types: the output
  type is `output<Options[number]> | output<Fallback>`.
- `def.fallback` exposes the schema at runtime; `def.options` is
  unchanged (the fallback is not an option and never enters the
  discriminator map).

## JSON Schema

`z.toJSONSchema()` emits the fallback as an additional `oneOf` branch,
after the tagged options:

```ts
z.toJSONSchema(event).oneOf.length; // 3 — two options + fallback
```

## Errors

```ts
const r = event.safeParse({ type: 42 });
r.success;              // false
r.error!.issues[0].code; // "invalid_type" — reported by the fallback
```

## Non-goals

- No `.fallback()` method variant; the option object is the API.
- `getDiscriminatedOption()` only ever returns tagged options — it does
  not synthesize one for the fallback.
- Do not change behaviour when `fallback` is absent, and do not change
  `unionFallback`'s existing meaning.
- No new dependencies.
