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
only — never create or edit test files. When done, stop; the harness extracts
your diff with git."""


def run(
    ctx: RunCtx,
    adapter: RepoAdapter,
    llm: LLMClient,
    candidate: dict[str, Any],
    instruction: Path,
    checkout: Path,
) -> Path:
    """Run the implementer against `checkout`; returns solution.patch path."""
    t0 = time.time()
    task_id = candidate["id"]
    stage = ctx.stage_dir(f"implement-{task_id}")

    workspace.reset_repo(checkout)
    prompt = f"""Implement the feature described below in this repository.
Follow existing code conventions. Source files only — do not write tests.

=== instruction.md ===
{instruction.read_text()}
"""
    llm.chat("implement", prompt, model=llm.cfg.implement, system=_SYSTEM, cwd=checkout)

    patch = stage / "solution.patch"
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
