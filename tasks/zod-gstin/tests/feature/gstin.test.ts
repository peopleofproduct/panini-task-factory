import { describe, expect, expectTypeOf, test } from "vitest";

import * as z from "zod/v4";

// GSTIN: 15 chars — 2-digit state code, 10-char PAN, entity code, 'Z', mod-36
// check character. Check characters below are computed with the documented
// algorithm (alternating weights 1/2, quotient + remainder mod 36).
const VALID_GSTINS = [
  "29ABCDE1234F1ZW",
  "27AAPFU0939F1ZV",
  "06AAHCS1234E1ZR",
  "33BBWPS1234K1Z8",
  "07AAACR1234L1ZI",
  "29AICDE1234F1ZH", // 'I' at index 3 — exercises the weighted-product boundary
];

describe("z.gstin()", () => {
  test("accepts GSTINs with a correct mod-36 check character", () => {
    for (const gstin of VALID_GSTINS) {
      expect(z.gstin().safeParse(gstin).success).toBe(true);
      expect(z.gstin().parse(gstin)).toBe(gstin);
    }
  });

  test("rejects a malformed structure", () => {
    const malformed = [
      "29ABCDE1234F1Z", // 14 chars
      "29ABCDE1234F1ZWA", // 16 chars
      "9ABCDE1234F1ZW", // 1-digit state code
      "29abcde1234F1ZW", // lowercase PAN
      "29ABCD1234F1ZWZ", // 4-char PAN surname block
      "29ABCDE12345FZW", // digit in PAN position 10
      "29ABCDE1234F0ZW", // 0 is not a valid entity code
      "29ABCDE1234F1AW", // position 14 must be 'Z'
    ];
    for (const bad of malformed) {
      const r = z.gstin().safeParse(bad);
      expect(r.success).toBe(false);
      if (!r.success) {
        const issue = r.error.issues[0]!;
        expect(issue.code).toBe("invalid_format");
        if (issue.code === "invalid_format") {
          expect(issue.format).toBe("gstin");
        }
      }
    }
  });

  test("rejects a valid shape with a wrong check character", () => {
    // "29ABCDE1234F1Z" expects check char W — all others must fail.
    for (const c of "0123456789ABCDEFGHIJKLMNOPQRSTUVXYZ".split("")) {
      expect(z.gstin().safeParse(`29ABCDE1234F1Z${c}`).success).toBe(false);
    }
    expect(z.gstin().safeParse("29ABCDE1234F1Z5").success).toBe(false);
    expect(z.gstin().safeParse("29ABCDE1234F1ZW").success).toBe(true);
  });

  test("rejects non-string input with invalid_type", () => {
    const r = z.gstin().safeParse(29);
    expect(r.success).toBe(false);
    if (!r.success) expect(r.error.issues[0]!.code).toBe("invalid_type");
  });

  test("respects a custom error message", () => {
    const schema = z.gstin({ error: "not a GSTIN" });
    const r = schema.safeParse("bad");
    expect(r.success).toBe(false);
    if (!r.success) expect(r.error.issues[0]!.message).toBe("not a GSTIN");
  });

  test("emits format gstin in JSON Schema", () => {
    expect(z.toJSONSchema(z.gstin())).toMatchObject({
      type: "string",
      format: "gstin",
    });
  });

  test("works inside objects and keeps working with other checks", () => {
    const schema = z.object({ gstin: z.gstin() });
    expect(schema.safeParse({ gstin: "29ABCDE1234F1ZW" }).success).toBe(true);
    expect(schema.safeParse({ gstin: "29ABCDE1234F1Z5" }).success).toBe(false);
  });

  test("infers string", () => {
    const schema = z.gstin();
    expectTypeOf<z.infer<typeof schema>>().toEqualTypeOf<string>();
    expectTypeOf<z.output<typeof schema>>().toEqualTypeOf<string>();
    expectTypeOf(schema._zod.def.format).toEqualTypeOf<"gstin">();
  });
});
