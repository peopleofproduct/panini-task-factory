import { describe, expect, expectTypeOf, test } from "vitest";

import * as z from "zod/v4";

describe("z.number().maxDecimals()", () => {
  test("accepts values within the decimal-place limit", () => {
    const price = z.number().maxDecimals(2);
    for (const v of [12.34, 5, 0.3, -7.2, 100, 0]) {
      expect(price.safeParse(v).success).toBe(true);
      expect(price.parse(v)).toBe(v);
    }
    expect(z.number().maxDecimals(0).parse(3)).toBe(3);
  });

  test("rejects values with too many decimal places", () => {
    const price = z.number().maxDecimals(2);
    for (const v of [2.999, 1.005, 1e-7, 0.000001, -1.23456]) {
      const r = price.safeParse(v);
      expect(r.success).toBe(false);
      if (!r.success) {
        const issue = r.error.issues[0]!;
        expect(issue.code).toBe("too_big");
        if (issue.code === "too_big") {
          expect(issue.origin).toBe("number");
          expect(issue.maximum).toBe(2);
          expect(issue.inclusive).toBe(true);
        }
      }
    }
  });

  test("1.005 counts as 3 decimal places, not float noise", () => {
    // 1.005 is stored as 1.00499999...; shortest representation wins.
    expect(z.number().maxDecimals(3).safeParse(1.005).success).toBe(true);
    expect(z.number().maxDecimals(2).safeParse(1.005).success).toBe(false);
  });

  test("respects a custom error message", () => {
    const schema = z.number().maxDecimals(2, { error: "too precise" });
    const r = schema.safeParse(2.999);
    expect(r.success).toBe(false);
    if (!r.success) expect(r.error.issues[0]!.message).toBe("too precise");
  });

  test("emits multipleOf 10^-n in JSON Schema", () => {
    expect(z.toJSONSchema(z.number().maxDecimals(2))).toMatchObject({
      type: "number",
      multipleOf: 0.01,
    });
    expect(z.toJSONSchema(z.number().maxDecimals(0))).toMatchObject({
      type: "number",
      multipleOf: 1,
    });
  });

  test("rejects non-number input with invalid_type", () => {
    const r = z.number().maxDecimals(2).safeParse("1.23");
    expect(r.success).toBe(false);
    if (!r.success) expect(r.error.issues[0]!.code).toBe("invalid_type");
  });

  test("chains with other checks in order", () => {
    const schema = z.number().positive().maxDecimals(2);
    expect(schema.safeParse(4.99).success).toBe(true);
    expect(schema.safeParse(4.999).success).toBe(false);
    expect(schema.safeParse(-4.99).success).toBe(false);
  });

  test("infers number", () => {
    const schema = z.number().maxDecimals(2);
    expectTypeOf<z.infer<typeof schema>>().toEqualTypeOf<number>();
    expectTypeOf<z.output<typeof schema>>().toEqualTypeOf<number>();
    expectTypeOf(schema).toEqualTypeOf<z.ZodNumber>();
  });
});
