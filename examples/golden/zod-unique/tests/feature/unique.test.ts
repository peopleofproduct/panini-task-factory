import { expect, expectTypeOf, test } from "vitest";
import { z } from "zod/v4";

test("accepts arrays with all-distinct primitives", () => {
  const schema = z.array(z.union([z.string(), z.number(), z.boolean()])).unique();
  expect(schema.safeParse(["a", "b", "c"]).success).toBe(true);
  expect(schema.safeParse([1, 2, 3]).success).toBe(true);
  expect(schema.safeParse([true, false]).success).toBe(true);
  expect(schema.safeParse(["a", 1, true]).success).toBe(true);
});

test("empty and single-element arrays pass", () => {
  const schema = z.array(z.number()).unique();
  expect(schema.safeParse([]).success).toBe(true);
  expect(schema.safeParse([42]).success).toBe(true);
});

test("rejects duplicate primitives", () => {
  const schema = z.array(z.string()).unique();
  const result = schema.safeParse(["a", "b", "a"]);
  expect(result.success).toBe(false);
});

test("does not conflate values of different types", () => {
  const schema = z.array(z.union([z.string(), z.number(), z.boolean(), z.null()])).unique();
  expect(schema.safeParse([1, "1"]).success).toBe(true);
  expect(schema.safeParse([0, false]).success).toBe(true);
  expect(schema.safeParse([null, 0]).success).toBe(true);
});

test("reports one custom issue with duplicate indices", () => {
  const schema = z.array(z.number()).unique();
  const result = schema.safeParse([5, 5, 5]);
  expect(result.success).toBe(false);
  expect(result.error!.issues).toHaveLength(1);
  const issue = result.error!.issues[0]!;
  expect(issue.code).toBe("custom");
  if (issue.code === "custom") {
    expect(issue.params?.reason).toBe("duplicate_element");
    expect(issue.params?.index).toBe(1);
    expect(issue.params?.duplicate_of).toBe(0);
  }
});

test("index points at the later occurrence", () => {
  const schema = z.array(z.string()).unique();
  const result = schema.safeParse(["a", "b", "c", "b"]);
  expect(result.success).toBe(false);
  const issue = result.error!.issues[0]!;
  if (issue.code === "custom") {
    expect(issue.params?.index).toBe(3);
    expect(issue.params?.duplicate_of).toBe(1);
  }
});

test("duplicate at the end of the array is caught", () => {
  const schema = z.array(z.number()).unique();
  const result = schema.safeParse([1, 2, 3, 4, 1]);
  expect(result.success).toBe(false);
  const issue = result.error!.issues[0]!;
  if (issue.code === "custom") {
    expect(issue.params?.index).toBe(4);
    expect(issue.params?.duplicate_of).toBe(0);
  }
});

test("issue path points at the array, not an element", () => {
  const schema = z.object({ items: z.array(z.string()).unique() });
  const result = schema.safeParse({ items: ["x", "x"] });
  expect(result.success).toBe(false);
  expect(result.error!.issues[0]!.path).toEqual(["items"]);
});

test("deep equality dedupes objects structurally", () => {
  const schema = z.array(z.object({ a: z.number() })).unique();
  expect(schema.safeParse([{ a: 1 }, { a: 1 }]).success).toBe(false);
  expect(schema.safeParse([{ a: 1 }, { a: 2 }]).success).toBe(true);
});

test("object key order does not matter", () => {
  const schema = z
    .array(z.object({ a: z.number(), b: z.string() }))
    .unique();
  const result = schema.safeParse([
    { a: 1, b: "x" },
    { b: "x", a: 1 },
  ]);
  expect(result.success).toBe(false);
});

test("objects with different key sets are distinct", () => {
  const schema = z
    .array(z.object({ a: z.number(), b: z.number().optional() }))
    .unique();
  expect(schema.safeParse([{ a: 1 }, { a: 1, b: 2 }]).success).toBe(true);
});

test("arrays do not equal objects with the same shape", () => {
  const schema = z
    .array(z.union([z.array(z.number()), z.record(z.string(), z.number())]))
    .unique();
  const result = schema.safeParse([
    [1, 2],
    { "0": 1, "1": 2 },
  ]);
  expect(result.success).toBe(true);
});

test("nested arrays dedupe element-wise", () => {
  const schema = z.array(z.array(z.number())).unique();
  expect(
    schema.safeParse([
      [1, 2],
      [1, 2],
    ]).success
  ).toBe(false);
  expect(
    schema.safeParse([
      [1, 2],
      [2, 1],
    ]).success
  ).toBe(true);
});

test("NaN counts as a duplicate of NaN", () => {
  const schema = z.array(z.union([z.nan(), z.number()])).unique();
  expect(schema.safeParse([NaN, NaN]).success).toBe(false);
  expect(schema.safeParse([NaN, 1]).success).toBe(true);
});

test("non-plain values compare by identity", () => {
  const m = new Map();
  const schema = z.array(z.any()).unique();
  expect(schema.safeParse([m, m]).success).toBe(false);
  expect(schema.safeParse([new Map(), new Map()]).success).toBe(true);
  expect(schema.safeParse([new Date(0), new Date(0)]).success).toBe(true);
});

test("supports custom error message string", () => {
  const schema = z.array(z.string()).unique("must be distinct");
  const result = schema.safeParse(["x", "x"]);
  expect(result.success).toBe(false);
  expect(result.error!.issues[0]!.message).toBe("must be distinct");
});

test("supports params object", () => {
  const schema = z.array(z.string()).unique({ error: "no repeats" });
  const result = schema.safeParse(["x", "x"]);
  expect(result.success).toBe(false);
  expect(result.error!.issues[0]!.message).toBe("no repeats");
});

test("chains with other array checks in order", () => {
  const schema = z.array(z.number()).min(2).unique();
  expect(schema.safeParse([1]).success).toBe(false);
  expect(schema.safeParse([1, 1]).success).toBe(false);
  expect(schema.safeParse([1, 2]).success).toBe(true);
});

test("dedupes post-transform output values", () => {
  const schema = z
    .array(z.string().transform((s) => s.toLowerCase()))
    .unique();
  expect(schema.safeParse(["ABC", "abc"]).success).toBe(false);
});

test("emits uniqueItems in JSON Schema", () => {
  const js = z.toJSONSchema(z.array(z.string()).unique());
  expect(js).toEqual({
    $schema: "https://json-schema.org/draft/2020-12/schema",
    type: "array",
    items: { type: "string" },
    uniqueItems: true,
  });
});

test("returns an array schema type and does not leak to non-array schemas", () => {
  const schema = z.array(z.string()).unique();
  expectTypeOf<z.infer<typeof schema>>().toEqualTypeOf<string[]>();
  expect(schema._zod.def.type).toBe("array");
  expect((z.number() as any).unique).toBeUndefined();
});
