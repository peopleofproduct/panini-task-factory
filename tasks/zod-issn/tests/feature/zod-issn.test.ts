import { expect, expectTypeOf, test } from "vitest";

import * as z from "zod/v4";

test("valid ISSNs", () => {
  const schema = z.issn();
  for (const v of ["0317-8471", "0000-006X", "0000-0000", "2049-3630", "0028-0836"]) {
    expect(schema.parse(v)).toBe(v);
  }
});

test("check digit mismatch", () => {
  const schema = z.issn();
  for (const v of ["0317-8470", "0000-0060", "0000-006x", "0317-847X", "0000-001X"]) {
    expect(schema.safeParse(v).success).toBe(false);
  }
});

test("X only valid as final check character", () => {
  const schema = z.issn();
  expect(schema.safeParse("X317-8471").success).toBe(false);
  expect(schema.safeParse("0317-X471").success).toBe(false);
  expect(schema.safeParse("0000-006X").success).toBe(true);
});

test("lowercase x rejected", () => {
  expect(z.issn().safeParse("0317-847x").success).toBe(false);
  expect(z.issn({ hyphen: false }).safeParse("0000006x").success).toBe(false);
});

test("hyphen option", () => {
  const withHyphen = z.issn();
  const explicit = z.issn({ hyphen: true });
  const without = z.issn({ hyphen: false });

  expect(withHyphen.safeParse("03178471").success).toBe(false);
  expect(explicit.parse("0317-8471")).toBe("0317-8471");
  expect(explicit.safeParse("03178471").success).toBe(false);

  expect(without.parse("03178471")).toBe("03178471");
  expect(without.parse("0000006X")).toBe("0000006X");
  expect(without.safeParse("0317-8471").success).toBe(false);
  expect(without.safeParse("03178470").success).toBe(false);
  expect(without.safeParse("0000006x").success).toBe(false);
});

test("misplaced hyphen and wrong length", () => {
  const schema = z.issn();
  for (const v of ["031-78471", "03178-471", "0317-847", "0317-84711", "0317--8471", "0317-8471-", "-0317-8471", "0317-847"]) {
    expect(schema.safeParse(v).success).toBe(false);
  }
  expect(z.issn({ hyphen: false }).safeParse("0317847").success).toBe(false);
  expect(z.issn({ hyphen: false }).safeParse("031784711").success).toBe(false);
});

test("no trimming, whitespace rejected", () => {
  const schema = z.issn();
  for (const v of [" 0317-8471", "0317-8471 ", "0317-8471\n", "0317 8471", "0317- 8471", "\t0317-8471"]) {
    expect(schema.safeParse(v).success).toBe(false);
  }
  expect(z.issn({ hyphen: false }).safeParse(" 03178471").success).toBe(false);
  expect(z.issn({ hyphen: false }).safeParse("03178471 ").success).toBe(false);
});

test("hyphen variants and non-ASCII digits rejected", () => {
  const schema = z.issn();
  expect(schema.safeParse("0317\u20138471").success).toBe(false);
  expect(schema.safeParse("0317\u20118471").success).toBe(false);
  expect(schema.safeParse("0317\u22128471").success).toBe(false);
  expect(schema.safeParse("０３１７-8471").success).toBe(false);
});

test("failure shape", () => {
  const result = z.issn().safeParse("0317-8470");
  expect(result.success).toBe(false);
  expect(result.error!.issues).toHaveLength(1);
  expect(result.error!.issues[0]).toMatchObject({
    code: "invalid_format",
    format: "issn",
    path: [],
    message: "Invalid ISSN",
  });

  // malformed shape produces the same issue
  const malformed = z.issn().safeParse("abc");
  expect(malformed.error!.issues).toHaveLength(1);
  expect(malformed.error!.issues[0]).toMatchObject({
    code: "invalid_format",
    format: "issn",
    message: "Invalid ISSN",
  });
});

test("empty string", () => {
  const result = z.issn().safeParse("");
  expect(result.success).toBe(false);
  expect(result.error!.issues).toHaveLength(1);
  expect(result.error!.issues[0]).toMatchObject({ code: "invalid_format", format: "issn" });
});

test("non-string input", () => {
  for (const v of [31788471, null, undefined, {}, [], true]) {
    const result = z.issn().safeParse(v);
    expect(result.success).toBe(false);
    expect(result.error!.issues).toHaveLength(1);
    expect(result.error!.issues[0]).toMatchObject({ code: "invalid_type", expected: "string" });
  }
  expect(() => z.issn().parse(31788471)).toThrow();
});

test("custom error params", () => {
  expect(z.issn("Not an ISSN").safeParse("x").error?.issues[0].message).toBe("Not an ISSN");
  expect(z.issn({ error: "bad one" }).safeParse("x").error?.issues[0].message).toBe("bad one");
  expect(z.issn({ message: "bad two" }).safeParse("x").error?.issues[0].message).toBe("bad two");
  expect(z.issn({ hyphen: false, error: "bad three" }).safeParse("0317-8471").error?.issues[0].message).toBe(
    "bad three"
  );
});

test("issue path inside object", () => {
  const schema = z.object({ id: z.issn() });
  const result = schema.safeParse({ id: "nope" });
  expect(result.error!.issues[0]).toMatchObject({ code: "invalid_format", format: "issn", path: ["id"] });
});

test("chainable", () => {
  const optional = z.issn().optional();
  expect(optional.parse(undefined)).toBe(undefined);
  expect(optional.parse("0317-8471")).toBe("0317-8471");
  expect(optional.safeParse("0317-8470").success).toBe(false);

  const nullable = z.issn().nullable();
  expect(nullable.parse(null)).toBe(null);

  const refined = z.issn().refine((v) => v.startsWith("03"));
  expect(refined.parse("0317-8471")).toBe("0317-8471");
  expect(refined.safeParse("0028-0836").success).toBe(false);

  const branded = z.issn().brand<"ISSN">();
  type branded = z.infer<typeof branded>;
  expectTypeOf<branded>().toEqualTypeOf<string & z.$brand<"ISSN">>();
  expect(branded.parse("0317-8471")).toBe("0317-8471");
});

test("trim upstream", () => {
  const schema = z.string().trim().pipe(z.issn());
  expect(schema.parse(" 0317-8471 ")).toBe("0317-8471");
});

test("types", () => {
  const schema = z.issn();
  type schema = z.infer<typeof schema>;
  expectTypeOf<schema>().toEqualTypeOf<string>();
  expectTypeOf<z.input<typeof schema>>().toEqualTypeOf<string>();
  expectTypeOf(schema).toEqualTypeOf<z.ZodISSN>();
  expectTypeOf(z.issn({ hyphen: false })).toEqualTypeOf<z.ZodISSN>();
  expectTypeOf(z.issn("msg")).toEqualTypeOf<z.ZodISSN>();
  expectTypeOf<z.ZodISSN>().toExtend<z.ZodStringFormat>();
  expectTypeOf<z.ZodISSN>().toExtend<z.ZodType<string>>();

  // @ts-expect-error hyphen must be boolean
  z.issn({ hyphen: "yes" });
  // @ts-expect-error params must be string or object
  z.issn(123);
});

test("exposes format on schema", () => {
  const schema = z.issn();
  expect(schema._zod.def.format).toBe("issn");
  expect(schema._zod.def.type).toBe("string");
});
