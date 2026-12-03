"""S6b Test-gen — independent grading-tests agent.

Sees: instruction.md + a few existing test files FOR STYLE ONLY.
Never sees: solution.patch or anything the implementer wrote (ADR-006).
The prompt text passed to this stage is logged verbatim to runs/<id>/llm/.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from ..adapters import RepoAdapter
from ..llm import LLMClient
from ..runctx import RunCtx
from .. import workspace

_SYSTEM = """You are a zod maintainer writing feature tests in vitest for a new
feature described by an instruction document. You have NOT seen any
implementation — derive assertions only from the documented public contract.
Cover runtime behaviour with expect() AND TypeScript types with
expectTypeOf(); a solution that runs but has wrong types must fail. Follow
the existing test-file style exactly. Output ONLY the test file contents."""

_TEST_MD = re.compile(r"```(?:typescript|ts)\s*\n(.*?)```", re.DOTALL)


def _extract_test(text: str) -> str:
    m = _TEST_MD.search(text)
    return (m.group(1) if m else text).strip() + "\n"


def _style_samples(checkout: Path, adapter: RepoAdapter, n: int = 2) -> str:
    d = checkout / adapter.feature_test_dir()
    files = sorted(d.glob("*.test.ts"))[:n]
    return "\n\n".join(
        f"=== {f.name} (style reference) ===\n" + f.read_text()[:4000] for f in files
    )


def run(
    ctx: RunCtx,
    adapter: RepoAdapter,
    llm: LLMClient,
    candidate: dict[str, Any],
    instruction: Path,
    checkout: Path,
) -> Path:
    """Returns path to the generated feature .test.ts file."""
    t0 = time.time()
    task_id = candidate["id"]
    stage = ctx.stage_dir(f"testgen-{task_id}")

    workspace.reset_repo(checkout)
    prompt = f"""Write ONE vitest feature test file for the feature specified below.

Rules:
- Runtime assertions via expect(); type assertions via expectTypeOf().
- Cover the documented behaviour rules, error codes, edge cases, and the
  type-level contract (inferred types, literal format/type fields).
- Import style and helpers must match the reference tests shown.
- The file will be placed in {adapter.feature_test_dir()}/.
- Output ONLY the TypeScript source of the test file.

=== reference test style (existing files, for style only) ===
{_style_samples(checkout, adapter)}

=== instruction.md (the specification — the ONLY source of truth) ===
{instruction.read_text()}
"""
    resp = llm.chat("testgen", prompt, model=llm.cfg.testgen, system=_SYSTEM, cwd=checkout)

    name = re.sub(r"[^a-z0-9]+", "-", task_id.lower()).strip("-")
    out = stage / f"{name}.test.ts"
    out.write_text(_extract_test(resp.text))
    ctx.write_stage(f"testgen-{task_id}", {
        "task_id": task_id,
        "test_file": str(out),
        "chars": len(out.read_text()),
        "type_assertions": out.read_text().count("expectTypeOf"),
        "duration_sec": round(time.time() - t0, 1),
    })
    return out
