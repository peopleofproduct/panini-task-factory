import { expect, expectTypeOf, test } from "vitest";
import { z } from "zod/v4";

const click = z.object({ type: z.literal("click"), x: z.number(), y: z.number() });
const scroll = z.object({ type: z.literal("scroll"), dy: z.number() });
const loose = z.object({ type: z.string(), note: z.string().optional() });
const schema = z.discriminatedUnion("type", [click, scroll], { fallback: loose });

test("matching values parse via options; unmatched values reach the fallback", () => {
  expect(schema.def.fallback).toBeDefined();
  expect(schema.parse({ type: "click", x: 1, y: 2 })).toEqual({ type: "click", x: 1, y: 2 });
  expect(schema.parse({ type: "scroll", dy: 5 })).toEqual({ type: "scroll", dy: 5 });
  const r = schema.safeParse({ type: "resize" });
  expect(r.success).toBe(true);
  if (r.success) expect(r.data).toEqual({ type: "resize" });
});

test("fallback result passes through fallback transforms", () => {
  const s = z.discriminatedUnion("kind", [z.object({ kind: z.literal("a") })], {
    fallback: z.object({ kind: z.string() }).transform((o) => ({ ...o, tagged: true })),
  });
  expect(s.parse({ kind: "other" })).toEqual({ kind: "other", tagged: true });
});

test("fallback failures surface the fallback's own issues", () => {
  expect(schema.def.fallback).toBeDefined();
  const r = schema.safeParse({ type: 42 });
  expect(r.success).toBe(false);
  const codes = r.error!.issues.map((i) => i.code);
  expect(codes).toContain("invalid_type");
  expect(codes).not.toContain("invalid_union");
});

test("non-object input stays invalid_type while unmatched objects reach fallback", () => {
  expect(schema.def.fallback).toBeDefined();
  const r = schema.safeParse("click");
  expect(r.success).toBe(false);
  expect(r.error!.issues[0]!.code).toBe("invalid_type");
  expect(schema.safeParse({ type: "other" }).success).toBe(true);
});

test("fallback takes precedence over unionFallback", () => {
  const s = z.discriminatedUnion("type", [click, scroll], {
    fallback: loose,
    unionFallback: true,
  });
  // unionFallback would try click/scroll and fail on the literal;
  // the dedicated fallback must win
  expect(s.safeParse({ type: "resize" }).success).toBe(true);
});

test("fallback need not contain the discriminator key", () => {
  const s = z.discriminatedUnion("type", [click, scroll], {
    fallback: z.object({ anything: z.string() }),
  });
  expect(s.safeParse({ type: "resize", anything: "ok" }).success).toBe(true);
  expect(s.safeParse({ type: "resize" }).success).toBe(false);
});

test("fallback may be a non-object schema", () => {
  const s = z.discriminatedUnion("type", [click, scroll], {
    fallback: z.unknown(),
  });
  expect(s.safeParse({ type: "anything" }).success).toBe(true);
});

test("def.fallback exposes the schema and is used at parse time", () => {
  expect(schema.def.fallback).toBe(loose);
  expect(schema.def.options).toHaveLength(2);
  expect(schema.def.options).not.toContain(loose);
  // proof it is not merely stored: it actually parses unmatched inputs
  expect(schema.safeParse({ type: "anything-else" }).success).toBe(true);
});

test("output type includes the fallback output and parses at runtime", () => {
  expectTypeOf<z.infer<typeof schema>>().toEqualTypeOf<
    { type: "click"; x: number; y: number } | { type: "scroll"; dy: number } | { type: string; note?: string | undefined }
  >();
  expect(schema.safeParse({ type: "fallback-only" }).success).toBe(true);
});

test("JSON Schema oneOf gains a branch for the fallback", () => {
  expect(schema.def.fallback).toBeDefined();
  expect(z.toJSONSchema(schema).oneOf).toHaveLength(3);
  const s = z.discriminatedUnion("type", [click, scroll]);
  expect(z.toJSONSchema(s).oneOf).toHaveLength(2);
  expect(z.toJSONSchema(s).oneOf?.length).not.toBe(z.toJSONSchema(schema).oneOf?.length);
});

test("nested parse path reports the fallback's inner issues", () => {
  expect(schema.def.fallback).toBeDefined();
  const outer = z.object({ event: schema });
  const r = outer.safeParse({ event: { type: 7 } });
  expect(r.success).toBe(false);
  expect(r.error!.issues[0]!.path).toEqual(["event", "type"]);
  expect(r.error!.issues[0]!.code).toBe("invalid_type");
});

test("getDiscriminatedOption resolves tagged options while the fallback catches the rest", () => {
  expect(schema.def.fallback).toBeDefined();
  const opt = z.getDiscriminatedOption(schema, "click");
  expect(opt).toBe(click);
  expect(schema.safeParse({ type: "not-an-option" }).success).toBe(true);
});
