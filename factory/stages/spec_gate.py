"""S5b Spec gates — the cheap filters that run BEFORE Sonnet stages.

Two gates (A6 order):
  1. spec_lint (free): the instruction must not leak grading details and
     must carry the contract basics — no LLM call.
  2. spec_review (Haiku, optional via pipeline.spec_review): a JSON verdict
     that the instruction is implementable from the candidate alone.

A candidate failing either gate never reaches implementer/test-writer
spend — fail cheap.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from ..adapters import RepoAdapter
from ..llm import LLMClient
from ..runctx import RunCtx

# grading/harness vocabulary that must never reach instruction.md
_FORBIDDEN = re.compile(
    r"(fail_to_pass|pass_to_pass|compute_reward|reward\.txt|verifier|"
    r"solution\.patch|expectTypeOf|describe\(|test\.ts|grading|rubric|"
    r"harbor|\.test\b|tests/feature)",
    re.IGNORECASE,
)

_VERDICT_SCHEMA = {
    "type": "object",
    "required": ["ok", "missing"],
    "properties": {
        "ok": {"type": "boolean"},
        "missing": {"type": "array", "items": {"type": "string"}},
    },
    "additionalProperties": False,
}


def spec_lint(instruction_text: str, candidate: dict[str, Any]) -> list[str]:
    """Free static checks. Returns a list of violations ([] = pass)."""
    errs: list[str] = []
    m = _FORBIDDEN.search(instruction_text)
    if m:
        errs.append(f"leaked grading/test term: {m.group(0)!r}")
    if len(instruction_text) < 800:
        errs.append(f"instruction too thin ({len(instruction_text)} chars)")
    sig = candidate.get("api_signature", "")
    # the public entry point must appear verbatim somewhere in the doc.
    # Feature members are camelCase/lowercase (z.gstin(), .unique(),
    # maxIssues) — skip Capitalized type names (ParseContext, ZodString),
    # which a user-facing instruction may not name.
    keywords = {"function", "return", "string", "number", "export",
                "const", "type", "interface", "readonly", "this"}
    for token in re.findall(r"[a-zA-Z_]\w{3,}", sig):
        if token in keywords or token[0].isupper():
            continue
        if token not in instruction_text:
            errs.append(f"signature token {token!r} absent from instruction")
        break  # checking the first meaningful token is enough
    return errs


def spec_review(
    ctx: RunCtx,
    llm: LLMClient,
    candidate: dict[str, Any],
    instruction_text: str,
) -> dict[str, Any]:
    """Haiku verdict: is the instruction implementable from the candidate
    spec alone? Bounded, structured, cheap."""
    import json
    prompt = f"""You are reviewing a task instruction for completeness before an
engineer implements it. Decide whether the document alone contains enough to
implement the feature precisely.

CANDIDATE SPEC:
{json.dumps(candidate, indent=2)[:3000]}

INSTRUCTION:
{instruction_text[:8000]}

Report only gaps in the PUBLIC CONTRACT a user of this feature would see:
the exact API signature and types, behaviour rules, error/issue codes and
messages, worked examples, and stated edge cases. Do NOT require internal
implementation details — class names, file wiring, registration and
internal type shapes are the implementer's design choice, not the spec's
job. Unresolved "open items" count as missing only if they change
observable behaviour. If the document is sufficient, answer
{{"ok": true, "missing": []}}."""
    verdict = llm.chat_json(
        "spec-review", prompt, _VERDICT_SCHEMA,
        model=llm.cfg.spec_review, candidate=candidate.get("id"),
    )
    return verdict


def run(
    ctx: RunCtx,
    adapter: RepoAdapter,
    llm: LLMClient,
    candidate: dict[str, Any],
    instruction: Path,
    *,
    review: bool = True,
) -> tuple[bool, str | None]:
    """Returns (ok, failure_reason)."""
    t0 = time.time()
    text = instruction.read_text()
    errs = spec_lint(text, candidate)
    verdict: dict[str, Any] | None = None
    if not errs and review:
        verdict = spec_review(ctx, llm, candidate, text)
        if not verdict.get("ok"):
            errs.append(f"spec-review: missing {verdict.get('missing')}")
    ctx.write_stage(f"spec-gate-{candidate['id']}", {
        "task_id": candidate["id"],
        "lint_errors": errs,
        "review_verdict": verdict,
        "duration_sec": round(time.time() - t0, 1),
    })
    ok = not errs
    ctx.log("S5b", f"{candidate['id']}: spec gates {'pass' if ok else errs}")
    return ok, (None if ok else "; ".join(errs))
