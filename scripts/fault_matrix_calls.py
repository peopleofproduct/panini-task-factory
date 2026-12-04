#!/usr/bin/env python3
"""P2 fault matrix, call-layer rows (a)-(f).

Exercises each transport/parse fault through the REAL client path
(LLMClient.chat_json -> _call_with_retries -> MockBackend) so retries,
backoff, repair re-asks and cost accounting are all genuinely engaged.
Requires PANINI_OFFLINE=1 and PANINI_LLM_BACKEND=mock — no real API calls.

Per fault it records: attempts used, exception surfaced, $ charged.
Run from the repo root:  python3 scripts/fault_matrix_calls.py
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("PANINI_OFFLINE", "1")
os.environ["PANINI_LLM_BACKEND"] = "mock"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from factory.config import load_config  # noqa: E402
from factory.llm import LLMClient  # noqa: E402
from factory.stages.novelty import _VERDICT_SCHEMA  # noqa: E402

RUN_DIR = Path("runs/_fault-matrix")
RUN_DIR.mkdir(parents=True, exist_ok=True)
USAGE = RUN_DIR / "llm" / "usage.json"

PROMPT = ("Decide whether this feature ALREADY EXISTS upstream in zod main.\n\n"
          "CANDIDATE:\n{\"id\": \"zod-matrixprobe\"}\n\n"
          "UPSTREAM CHANGELOG (excerpt):\n(none)\n\nDIFF STAT: (none)\n\n"
          "If any part exists upstream answer {\"novel\": false}. "
          "Otherwise {\"novel\": true}.")

ROWS = [
    ("a", "malformed", "non-JSON output"),
    ("b", "truncated", "max_tokens hit mid-JSON"),
    ("c", "refusal", "refusal text instead of JSON"),
    ("c2", "empty", "empty response"),
    ("d", "rate_limit", "HTTP 429"),
    ("e", "overloaded", "HTTP 529/500"),
    ("f", "timeout", "request timeout"),
]


def _usage_snapshot() -> dict:
    if USAGE.exists():
        return json.loads(USAGE.read_text())
    return {"total": {}}


def main() -> int:
    cfg = load_config(None)
    llm = LLMClient(cfg.models, RUN_DIR, pricing=cfg.pricing,
                    run_budget_usd=10.0, per_candidate_budget_usd=6.0,
                    max_tokens_per_stage=cfg.pipeline.get("max_tokens_per_call", {}))
    llm.check_available()
    if USAGE.exists():
        USAGE.unlink()

    print(f"{'fault':<10} {'stage':<14} {'outcome':<58} {'attempts':<8} {'$':>8}")
    print("-" * 100)
    for letter, fault, desc in ROWS:
        stage = "novelty-judge"
        env_key = f"PANINI_FAULT_{stage.upper().replace('-', '_')}"
        os.environ[env_key] = fault
        before = _usage_snapshot()["total"]
        t0 = time.time()
        outcome, exc = "", ""
        # per-row nonce: each fault is exercised on a DISTINCT request, so the
        # response cache can never mask an injected fault
        prompt = PROMPT + f"\n\nrequest-id: fault-matrix/{letter}/{int(t0*1000)}"
        try:
            v = llm.chat_json(stage, prompt, _VERDICT_SCHEMA,
                              model=cfg.models.judge, candidate="zod-matrixprobe")
            outcome = f"returned {v}"
        except Exception as e:  # noqa: BLE001 — reporting what surfaced
            exc = f"{type(e).__name__}: {str(e)[:110]}"
        after = _usage_snapshot()["total"]
        calls = after.get("calls", 0) - before.get("calls", 0)
        failed = after.get("failed_attempts", 0) - before.get("failed_attempts", 0)
        cost = after.get("cost_usd", 0) - before.get("cost_usd", 0)
        print(f"{letter:>2} {fault:<8} {stage:<14} {(outcome or exc):<58} "
              f"{calls}+{failed}f   ${cost:>7.4f}")
        del os.environ[env_key]
    print("-" * 100)
    print("chat_json = 1 ask + <=1 repair re-ask; transport faults = <=3 "
          "attempts/call (bounded). All usage persisted to", USAGE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
