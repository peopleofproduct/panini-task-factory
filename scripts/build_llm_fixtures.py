#!/usr/bin/env python3
"""Build fixtures/llm/ from the golden task packages.

Each fixture: {"response": <text>, "usage": {...}} — the usage numbers are
plausible values so cost accounting is exercised offline (cache fields
included).

  python3 scripts/build_llm_fixtures.py
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "examples" / "golden"
OUT = ROOT / "fixtures" / "llm"

TASKS = ["zod-gstin", "zod-max-decimals", "zod-unique", "zod-max-issues", "zod-du-fallback"]

# ideate candidates: 3 that will survive to packaging + 2 that the novelty
# gate rejects (iban + currencyCode exist upstream)
CANDIDATES = [
    {
        "id": "zod-gstin",
        "axis": "string-format-checksum",
        "title": "Add z.gstin() string format with GSTIN checksum validation",
        "behaviour_rules": [
            "z.gstin() returns a ZodCustomStringFormat with format 'gstin'",
            "valid GSTINs pass; wrong checksum fails with custom error",
            "check digit is computed mod-36 over the 14 payload characters",
        ],
        "api_signature": "z.gstin(): ZodCustomStringFormat<'gstin'>",
        "examples": ["z.gstin().parse('27AAPFU0939F1ZV')"],
        "edge_cases": ["lowercase rejected", "14-char payload wrong checksum fails"],
        "files_touched": ["packages/zod/src/v4/classic/schemas.ts",
                          "packages/zod/src/v4/core/registries.ts"],
    },
    {
        "id": "zod-iban",
        "axis": "string-format-checksum",
        "title": "Add z.iban() ISO 13616 IBAN validation",
        "behaviour_rules": ["validates IBAN checksum (mod-97)"],
        "api_signature": "z.iban(): ZodCustomStringFormat<'iban'>",
        "examples": ["z.iban().parse('DE89370400440532013000')"],
        "edge_cases": ["invalid mod-97 fails"],
        "files_touched": ["packages/zod/src/v4/classic/schemas.ts"],
    },
    {
        "id": "zod-currency-code",
        "axis": "numeric-money",
        "title": "Add z.currencyCode() ISO 4217 alpha-3 validation",
        "behaviour_rules": ["validates against ISO 4217 table"],
        "api_signature": "z.currencyCode(): ZodCustomStringFormat<'currency_code'>",
        "examples": ["z.currencyCode().parse('USD')"],
        "edge_cases": ["XXX reserved code rejected"],
        "files_touched": ["packages/zod/src/v4/classic/schemas.ts"],
    },
    {
        "id": "zod-unique",
        "axis": "object-collection",
        "title": "Add .unique() array check with deep-equality relation",
        "behaviour_rules": [
            "chainable like .nonempty(); rejects duplicate elements",
            "SameValueZero for primitives; deep equality for objects",
            "toJSONSchema emits uniqueItems: true",
        ],
        "api_signature": ".unique(params?): this",
        "examples": ["z.array(z.number()).unique()"],
        "edge_cases": ["NaN equals NaN", "key-order-insensitive objects"],
        "files_touched": ["packages/zod/src/v4/classic/schemas.ts",
                          "packages/zod/src/v4/classic/checks.ts"],
    },
    {
        "id": "zod-max-issues",
        "axis": "error-reporting",
        "title": "Add maxIssues parse option capping reported issues",
        "behaviour_rules": [
            "safeParse(input, { maxIssues: n }) caps error.issues at n",
            "0 or negative cap yields an empty issue list but still fails",
        ],
        "api_signature": "ParseContext.maxIssues?: number",
        "examples": ["schema.safeParse(v, { maxIssues: 1 })"],
        "edge_cases": ["cap larger than issue count", "nested issues count to same cap"],
        "files_touched": ["packages/zod/src/v4/core/parse.ts"],
    },
]


def usage(inp: int, out: int, cw: int = 0, cr: int = 0) -> dict:
    return {
        "input_tokens": inp,
        "output_tokens": out,
        "cache_creation_input_tokens": cw,
        "cache_read_input_tokens": cr,
    }


def write(stage: str, name: str, response, u: dict, extra: dict | None = None):
    d = OUT / stage
    d.mkdir(parents=True, exist_ok=True)
    payload = {"response": response, "usage": u, "stop_reason": "end_turn"}
    payload.update(extra or {})
    (d / f"{name}.json").write_text(json.dumps(payload, indent=2) + "\n")
    print(f"  fixtures/llm/{stage}/{name}.json")


def main():
    # --- ideate: one call returning the full candidate list --------------
    write("ideate", "default", json.dumps(CANDIDATES, indent=2),
          usage(3200, 1400))

    # --- novelty judge ----------------------------------------------------
    write("novelty-judge", "default",
          {"novel": True}, usage(2600, 40))
    write("novelty-judge", "zod-iban",
          {"novel": False,
           "reason": "z.iso.iban() exists upstream in v4 ISO format set"},
          usage(2600, 60))
    write("novelty-judge", "zod-currency-code",
          {"novel": False,
           "reason": "ISO 4217 currency validation already ships as z.iso.currency()"},
          usage(2600, 60))

    # --- spec review ------------------------------------------------------
    write("spec-review", "default", {"ok": True, "missing": []},
          usage(2200, 30))

    # --- per-task fixtures from golden packages ---------------------------
    for t in TASKS:
        td = GOLDEN / t
        write("spec", t, (td / "instruction.md").read_text(),
              usage(1800, 900, cw=900))
        write("implement", t, (td / "solution" / "solution.patch").read_text(),
              usage(2600, 700, cw=1500, cr=900))
        tests = sorted((td / "tests" / "feature").glob("*.test.ts"))
        write("testgen", t, tests[0].read_text(),
              usage(2400, 800, cw=1200, cr=800))
        # repair fixtures: same golden content (idempotent repair path)
        write("implement", f"{t}.r1", (td / "solution" / "solution.patch").read_text(),
              usage(2600, 700, cr=4200))
        write("testgen", f"{t}.r1", tests[0].read_text(),
              usage(2400, 800, cr=3200))

    # --- named fault fixtures (env PANINI_FAULT_<STAGE> selects them) ------
    # type_break for zod-gstin: r0 = mistyped patch (compiles, fails typecheck
    # -> oracle fails -> routed to implement repair), r1 = correct patch
    good = (GOLDEN / "zod-gstin" / "solution" / "solution.patch").read_text()
    broken = good.replace('ZodCustomStringFormat<"gstin">',
                          'ZodCustomStringFormat<"gstinX">')
    assert broken != good, "type-break mangle did not apply"
    write("implement", "zod-gstin.r0.type_break", broken, usage(2600, 700))
    write("implement", "zod-gstin.r1.type_break", good, usage(2600, 700, cr=4200))
    write("testgen", "zod-gstin.import_throw",
          'throw new Error("import bomb: file explodes on load");\n',
          usage(2400, 60))
    write("testgen", "zod-gstin.nop_pass",
          'import { expect, test } from "vitest";\n'
          'test("trivially true", () => { expect(1 + 1).toBe(2); });\n',
          usage(2400, 50))

    print("done")


if __name__ == "__main__":
    main()
