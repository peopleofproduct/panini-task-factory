"""S5 Spec — write instruction.md for an accepted candidate.

The instruction is the ONLY file the evaluated agent sees: full spec, no
test code, no hints about test names (docs/TASK_SPEC.md §1).
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from ..adapters import RepoAdapter
from ..llm import LLMClient
from ..runctx import RunCtx

_SYSTEM = """You are a maintainer of the zod TypeScript library writing a GitHub
issue that describes a new feature for a contributor to implement. Write a
complete, precise instruction document in Markdown. Include: context, the
exact public API signature and TypeScript types, behaviour rules, error
messages and issue codes, worked examples, and non-goals. Never mention
tests, test names, or grading. Never give implementation hints beyond the
public contract."""

_SPEC_MD = re.compile(r"```(?:markdown|md)\s*\n(.*?)```", re.DOTALL)


def _extract_markdown(text: str) -> str:
    m = _SPEC_MD.search(text)
    return (m.group(1) if m else text).strip() + "\n"


def build_prompt(candidate: dict[str, Any], api_surface: dict[str, list[str]]) -> str:
    return f"""Write the maintainer-style instruction document for this feature.

CANDIDATE (JSON):
{{
  "id": {candidate['id']!r},
  "title": {candidate['title']!r},
  "axis": {candidate['axis']!r},
  "behaviour_rules": {candidate.get('behaviour_rules', [])!r},
  "api_signature": {candidate.get('api_signature', '')!r},
  "examples": {candidate.get('examples', [])!r},
  "edge_cases": {candidate.get('edge_cases', [])!r}
}}

The repo's public API exports (for grounding; do not expose file paths that
reveal implementation):
{api_surface}

Requirements for the document:
- Exact public API signature + TypeScript types.
- Behaviour rules spelled out; error/issue codes and messages included.
- Worked examples a contributor can test by hand.
- Explicit non-goals.
- No tests, test names, or grading details. No implementation hints.
"""


def run(
    ctx: RunCtx,
    adapter: RepoAdapter,
    llm: LLMClient,
    candidate: dict[str, Any],
    api_surface: dict[str, list[str]],
) -> Path:
    """Return path to generated instruction.md."""
    t0 = time.time()
    stage = ctx.stage_dir(f"spec-{candidate['id']}")
    prompt = build_prompt(candidate, api_surface)
    resp = llm.chat("spec", prompt, model=llm.cfg.spec,
                    candidate=candidate["id"])
    out = stage / "instruction.md"
    out.write_text(_extract_markdown(resp.text))
    ctx.write_stage(f"spec-{candidate['id']}", {
        "task_id": candidate["id"],
        "instruction": str(out),
        "chars": len(out.read_text()),
        "duration_sec": round(time.time() - t0, 1),
    })
    return out


_REPAIR_SYSTEM = """You are the spec reviewer who wrote the findings below.
Rewrite the instruction document so EVERY finding is resolved: open items
become concrete decisions, unspecified internals get exact names, types,
file locations and issue codes, and each ambiguous rule gets one stated
interpretation. Keep the same feature, format and public contract.
Never mention tests, test names, files, grading or scoring — a static lint
rejects documents containing them (e.g. `.test`, `test.ts`, `describe(`,
`grading`, `harbor`, `verifier`, `solution.patch`).
Output the complete corrected document only."""


def repair(
    ctx: RunCtx,
    llm: LLMClient,
    candidate: dict[str, Any],
    instruction: Path,
    findings: str,
) -> Path:
    """One bounded self-repair: feed spec-review findings back and rewrite
    instruction.md, then the caller re-gates once. Returns the new path."""
    t0 = time.time()
    task_id = candidate["id"]
    stage = ctx.stage_dir(f"spec-repair-{task_id}")
    prompt = f"""This instruction document failed review. Rewrite it so every
finding is resolved with a concrete decision — no open items, no unstated
internals, one interpretation per ambiguous rule. Same feature and format.

=== instruction.md ===
{instruction.read_text()}

=== review findings (resolve ALL) ===
{findings}

Output ONLY the complete corrected instruction document."""
    resp = llm.chat("spec", prompt, model=llm.cfg.repair,
                    system=_REPAIR_SYSTEM, candidate=task_id)
    out = stage / "instruction.md"
    out.write_text(_extract_markdown(resp.text))
    ctx.write_stage(f"spec-repair-{task_id}", {
        "task_id": task_id,
        "instruction": str(out),
        "chars": len(out.read_text()),
        "findings": findings[:2000],
        "duration_sec": round(time.time() - t0, 1),
    })
    return out
