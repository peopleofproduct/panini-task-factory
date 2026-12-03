"""Prompt/response audit log — every LLM call is recorded verbatim.

Records land in runs/<run-id>/llm/<stage>-<seq>.json. These logs are the
evidence that the test-writer never saw the reference patch (ADR-006).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

_seq = 0


def log_call(run_dir: Path, stage: str, record: dict[str, Any]) -> Path:
    global _seq
    _seq += 1
    d = run_dir / "llm"
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{_seq:03d}-{stage}.json"
    record = {"ts": time.time(), "stage": stage, **record}
    path.write_text(json.dumps(record, indent=2, default=str) + "\n")
    return path
