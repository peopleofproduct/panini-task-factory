"""S8 Package — promote validated tasks into tasks/ and run harbor check.

For each passing verdict: copy task dir to tasks/<id>/, run harbor check,
copy run evidence (verifier logs, lint output) into evidence/<id>/.
"""

from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path
from typing import Any

from .. import harbor_runner
from ..config import REPO_ROOT, Config
from ..runctx import RunCtx


def run(
    ctx: RunCtx,
    cfg: Config,
    verdicts: list[dict[str, Any]],
    out_dir: Path | None = None,
) -> dict[str, Any]:
    t0 = time.time()
    out_dir = out_dir or REPO_ROOT / "tasks"
    out_dir.mkdir(parents=True, exist_ok=True)
    evidence_root = REPO_ROOT / "evidence"
    packaged: list[str] = []

    for v in verdicts:
        if not v.get("passed") or not v.get("task_dir"):
            continue
        task_id = v["task_id"]
        dest = out_dir / task_id
        shutil.rmtree(dest, ignore_errors=True)
        shutil.copytree(v["task_dir"], dest)

        ev = evidence_root / task_id
        ev.mkdir(parents=True, exist_ok=True)
        if os.environ.get("PANINI_OFFLINE") == "1":
            # harbor check runs a real agent — creds-gated, skipped offline
            check_rc, check_out = -1, "(skipped — PANINI_OFFLINE)"
        else:
            check_rc, check_out = harbor_runner.check(dest)
        (ev / "harbor-check.txt").write_text(check_out or "(no output)")
        packaged.append(task_id)
        ctx.log("S8", f"packaged {task_id} -> {dest} (check rc={check_rc})")

    ctx.write_stage("package", {
        "packaged": packaged,
        "duration_sec": round(time.time() - t0, 1),
    })
    return {"packaged": packaged}
