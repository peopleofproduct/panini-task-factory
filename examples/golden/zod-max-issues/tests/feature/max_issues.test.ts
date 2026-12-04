import { expect, expectTypeOf, test } from "vitest";
import { z } from "zod/v4";

const schema = z.object({
  name: z.string().min(3),
  age: z.number().int(),
  active: z.boolean(),
});
const bad = { name: "x", age: 1.5, active: "yes" };

test("absent or undefined maxIssues reports all; a cap truncates", () => {
  expect(schema.safeParse(bad).error!.issues.length).toBe(3);
  expect(schema.safeParse(bad, { maxIssues: undefined }).error!.issues.length).toBe(3);
  expect(schema.safeParse(bad, { maxIssues: 1 }).error!.issues.length).toBe(1);
});

test("maxIssues caps the reported issues", () => {
  expect(schema.safeParse(bad, { maxIssues: 1 }).error!.issues.length).toBe(1);
  expect(schema.safeParse(bad, { maxIssues: 2 }).error!.issues.length).toBe(2);
  // a cap larger than the count reports everything
  expect(schema.safeParse(bad, { maxIssues: 50 }).error!.issues.length).toBe(3);
});

test("cap preserves collection order", () => {
  const capped = schema.safeParse(bad, { maxIssues: 2 }).error!.issues;
  const full = schema.safeParse(bad).error!.issues;
  expect(capped).toEqual(full.slice(0, 2));
});

test("maxIssues 0 fails with an empty issue list", () => {
  const result = schema.safeParse(bad, { maxIssues: 0 });
  expect(result.success).toBe(false);
  expect(result.error!.issues).toEqual([]);
});

test("negative maxIssues behaves as 0", () => {
  const result = schema.safeParse(bad, { maxIssues: -4 });
  expect(result.success).toBe(false);
  expect(result.error!.issues).toEqual([]);
});

test("parse() throws a capped ZodError", () => {
  try {
    schema.parse(bad, { maxIssues: 2 });
    expect.unreachable();
  } catch (e) {
    const err = e as z.ZodError;
    expect(err.issues.length).toBe(2);
  }
});

test("safeParseAsync honours the cap", async () => {
  const result = await schema.safeParseAsync(bad, { maxIssues: 1 });
  expect(result.success).toBe(false);
  expect(result.error!.issues.length).toBe(1);
});

test("parseAsync honours the cap", async () => {
  try {
    await schema.parseAsync(bad, { maxIssues: 1 });
    expect.unreachable();
  } catch (e) {
    expect((e as z.ZodError).issues.length).toBe(1);
  }
});

test("nested issues count toward the same cap", () => {
  const outer = z.object({
    user: z.object({ a: z.string().min(9), b: z.string().min(9) }),
    flag: z.literal(true),
  });
  const badOuter = { user: { a: "x", b: "y" }, flag: false };
  const result = outer.safeParse(badOuter, { maxIssues: 2 });
  expect(result.error!.issues.length).toBe(2);
});

test("cap does not affect valid input but caps the same schema's failures", () => {
  const ok = { name: "hello", age: 3, active: true };
  const result = schema.safeParse(ok, { maxIssues: 1 });
  expect(result.success).toBe(true);
  if (result.success) expect(result.data).toEqual(ok);
  expect(schema.safeParse(bad, { maxIssues: 1 }).error!.issues.length).toBe(1);
});

test("error message reflects the capped issue list", () => {
  const capped = schema.safeParse(bad, { maxIssues: 1 }).error!;
  const full = schema.safeParse(bad).error!;
  expect(capped.message.length).toBeLessThan(full.message.length);
});

test("treeifyError only sees capped issues", () => {
  const result = schema.safeParse(bad, { maxIssues: 1 });
  const tree = z.treeifyError(result.error!);
  const total =
    (tree.errors?.length ?? 0) +
    Object.values(tree.properties ?? {}).reduce(
      (n, p) => n + (p.errors?.length ?? 0),
      0
    );
  expect(total).toBe(1);
});

test("maxIssues is accepted in parse params type", () => {
  // type-level: { maxIssues } must satisfy the public parse params
  const params = { maxIssues: 2 } satisfies z.core.ParseContext<z.core.$ZodIssue>;
  expectTypeOf<z.core.ParseContext<z.core.$ZodIssue>>().toHaveProperty("maxIssues");
  expectTypeOf<z.core.ParseContext<z.core.$ZodIssue>["maxIssues"]>().toEqualTypeOf<
    number | undefined
  >();
  expect(schema.safeParse(bad, params).error!.issues.length).toBe(2);
});
