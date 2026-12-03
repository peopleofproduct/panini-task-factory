"""S7b Mutation testing — mutate lines added by solution.patch; measure how
many mutants the feature tests kill.

Mutations applied to added lines only:
  - flip comparators (< <= > >= == != === !==)
  - swap boolean operators (&& ||)
  - off-by-one on numeric literals (n -> n+1)
  - negate boolean literals (true <-> false)
  - early return / drop a check (delete a line)

Target kill rate >= thresholds.mutation_target; below mutation_floor the
task is sent back to test-gen. Implemented in milestone M4 — the stage
currently reports not-implemented so validation flow stays honest.
"""

from __future__ import annotations

from typing import Any

from ..adapters import RepoAdapter
from ..config import Config
from ..runctx import RunCtx


def run(
    ctx: RunCtx,
    adapter: RepoAdapter,
    cfg: Config,
    task_dir: Any,
    candidate: dict[str, Any],
) -> dict[str, Any]:
    ctx.write_stage(f"mutate-{candidate['id']}", {
        "task_id": candidate["id"],
        "status": "not-implemented",
        "note": "S7b lands in milestone M4",
    })
    return {"task_id": candidate["id"], "kill_rate": None, "status": "not-implemented"}
