# Add `{ maxIssues }` parse option — cap reported issues

Add a parse context option `maxIssues` that caps how many issues a failed
parse reports. Validating large payloads against loose schemas can flood
callers with hundreds of issues; consumers usually want only the first
few, in collection order.

## API

```ts
schema.safeParse(data, { maxIssues: 2 })
schema.parse(data, { maxIssues: 1 })        // throws error with ≤1 issue
await schema.safeParseAsync(data, { maxIssues: 5 })
```

`maxIssues` is a field on the standard parse params object — the same
object that already carries `error`, `reportInput`, and `jitless` — so it
is accepted by `.parse()`, `.safeParse()`, `.parseAsync()`, and
`.safeParseAsync()` (and any alias that forwards those params).

## Semantics

- `maxIssues` is a **non-negative integer**. When absent or `undefined`,
  behaviour is unchanged — all issues are reported.
- When set, the error's `issues` array contains **at most `maxIssues`
  entries — the first N in collection order**. Issues are not
  re-prioritized or re-ordered.
- `maxIssues: 0` is valid: a failing parse still fails
  (`success: false` / throws `ZodError`) but reports **zero** issues.
- Negative values behave as `0`. Fractional values are floored by the
  usual `Array.prototype.slice` semantics.
- The cap applies to the **final, flattened issue list** produced by the
  top-level parse — nested object/array/union issues count toward the
  same cap. Parsing itself still runs to completion; the cap truncates
  reporting, not traversal.
- The cap applies to every error surface built on these params:
  `error.issues`, `error.message` (derived from issues),
  `z.treeifyError`/`z.flattenError` output, etc.

## Examples

```ts
const schema = z.object({
  name: z.string().min(3),
  age: z.number().int(),
  active: z.boolean(),
});

const bad = { name: "x", age: 1.5, active: "yes" };

schema.safeParse(bad).error!.issues.length;              // 3
schema.safeParse(bad, { maxIssues: 1 }).error!.issues;   // [too_small]
schema.safeParse(bad, { maxIssues: 2 }).error!.issues.length; // 2

const r = schema.safeParse(bad, { maxIssues: 0 });
r.success;                    // false
r.error!.issues.length;       // 0
```

## Non-goals

- The cap does **not** abort parsing early; `abort: true` on individual
  checks keeps its existing meaning.
- No per-schema or global-config variant (e.g. `z.config({ maxIssues })`);
  parse params only.
- Do not change issue ordering, deduplication, or the shape of any issue.
- No new dependencies.
