"""S6a Implement — reference solution agent.

Sees: instruction.md + the full repo checkout at base_commit.
Emits: solution.patch (source only, never tests).
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from ..adapters import RepoAdapter
from ..llm import LLMClient
from ..runctx import RunCtx
from .. import workspace

_SYSTEM = """You are an expert TypeScript engineer implementing a feature in the
zod repository checked out in the current working directory. Read the repo
conventions first (how existing string formats / schemas / checks are
structured), then implement the feature exactly as specified. Modify source
only — never create or edit test files. Before finishing, run `pnpm build`
in the checkout and fix every compile/type error it reports — your diff is
rejected if it does not build. When done, stop; the harness extracts
your diff with git."""


def build_prompt(instruction_text: str, repair_context: str = "") -> str:
    prompt = f"""Implement the feature described below in this repository.
Follow existing code conventions. Source files only — do not write tests.
Before you finish, run `pnpm build` and fix any errors it reports —
a non-compiling patch is rejected.

=== instruction.md ===
{instruction_text}
"""
    if repair_context:
        prompt += f"""
=== previous attempt failed validation ===
A previous patch built cleanly but its hidden feature tests did not all pass.
{repair_context}

Re-implement so the specification covers these cases. Do not stop at
`pnpm build` — reason carefully about the behaviours the failures point at.
"""
    return prompt


def run(
    ctx: RunCtx,
    adapter: RepoAdapter,
    llm: LLMClient,
    candidate: dict[str, Any],
    instruction: Path,
    checkout: Path,
    *,
    repair: bool = False,
    repair_context: str = "",
) -> Path:
    """Run the implementer against `checkout`; returns solution.patch path."""
    t0 = time.time()
    task_id = candidate["id"]
    stage = ctx.stage_dir(f"implement-{task_id}")

    workspace.reset_repo(checkout)
    prompt = build_prompt(instruction.read_text(), repair_context)
    resp = llm.chat(
        "implement", prompt,
        model=llm.cfg.repair if repair else llm.cfg.implement,
        system=_SYSTEM, cwd=checkout, candidate=task_id,
        # A7: headless agent controls — bounded turns, file/bash tools only,
        # fixed cwd, wall-clock timeout handled inside the client
        max_turns=25,
        allowed_tools="Read,Edit,Write,Bash,Glob,Grep",
        timeout_sec=1800,
    )

    patch = stage / "solution.patch"
    if llm.backend == "mock":
        # replay mode: the response text IS the diff the agent would have
        # written into the checkout — apply it so downstream stages see the
        # same side effects a real agent produces
        applied = stage / "mock-response.patch"
        applied.write_text(resp.text)
        try:
            workspace.apply_patch(checkout, applied)
        except RuntimeError as e:
            raise RuntimeError(
                f"implementer patch does not apply for {task_id}: {e}"
            ) from e
    workspace.diff_patch(checkout, patch)
    if not patch.read_text().strip():
        raise RuntimeError(f"implementer produced an empty diff for {task_id}")
    ctx.write_stage(f"implement-{task_id}", {
        "task_id": task_id,
        "patch": str(patch),
        "patch_bytes": patch.stat().st_size,
        "duration_sec": round(time.time() - t0, 1),
    })
    return patch
