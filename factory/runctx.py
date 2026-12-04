"""Run context: owns runs/<run-id>/ and the per-stage JSON record files.

Every stage receives a RunCtx, writes its artefacts under ctx.stage_dir(name),
and appends structured results via ctx.write_stage(). The run record is the
audit trail promoted into evidence/ at package time.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import REPO_ROOT


@dataclass
class RunCtx:
    run_id: str
    run_dir: Path
    started_at: float = field(default_factory=time.time)
    state: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def create(cls, run_id: str | None = None, resume: bool = False) -> "RunCtx":
        run_id = run_id or time.strftime("%Y%m%d-%H%M%S")
        run_dir = REPO_ROOT / "runs" / run_id
        if resume:
            run_dir.mkdir(parents=True, exist_ok=True)
        else:
            run_dir.mkdir(parents=True, exist_ok=False)
        ctx = cls(run_id=run_id, run_dir=run_dir)
        if not resume:
            ctx.write_json("run.json", {"run_id": run_id, "started_at": ctx.started_at})
        return ctx

    def stage_dir(self, stage: str) -> Path:
        d = self.run_dir / stage
        d.mkdir(parents=True, exist_ok=True)
        return d

    def write_json(self, rel: str, data: Any) -> Path:
        p = self.run_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2, default=str) + "\n")
        return p

    def write_stage(self, stage: str, result: dict[str, Any]) -> Path:
        return self.write_json(f"stages/{stage}.json", {"stage": stage, **result})

    def log(self, stage: str, message: str) -> None:
        line = f"[{time.strftime('%H:%M:%S')}] [{stage}] {message}"
        print(line, flush=True)
        with (self.run_dir / "factory.log").open("a") as f:
            f.write(line + "\n")
