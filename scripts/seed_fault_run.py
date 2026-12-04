#!/usr/bin/env python3
"""Seed a `factory run --resume` dir so a fault-matrix run skips S1-S5.

Usage: python3 scripts/seed_fault_run.py <run_id> [--skip-to testgen]

Copies the profile stage from the newest complete run and writes a
pipeline_state.json marking ideate/novelty/diversity done and the
zod-gstin candidate's spec + spec-gate done (and patch done when
--skip-to=testgen). The resumed run then starts at implement/testgen —
exactly where injected faults (g)-(j) need to land — without paying the
~4 min S1 baseline re-profile for each fault row.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RUNS = REPO / "runs"
SOURCE_RUN = "20261204-181743"   # the completed P1 mock run
CAND = "zod-gstin"


def newest_profile(src: Path) -> Path | None:
    p = src / "profile"
    return src if (p / "pass_to_pass.json").exists() and (p / "api_surface.json").exists() else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_id")
    ap.add_argument("--skip-to", default="implement",
                    choices=["implement", "testgen"])
    a = ap.parse_args()

    src = RUNS / SOURCE_RUN
    if not newest_profile(src):
        print(f"source run {SOURCE_RUN} lacks a complete profile stage", file=sys.stderr)
        return 1
    dst = RUNS / a.run_id
    dst.mkdir(parents=True, exist_ok=True)
    if (dst / "profile").exists():
        shutil.rmtree(dst / "profile")
    shutil.copytree(src / "profile", dst / "profile")

    state = json.loads((src / "pipeline_state.json").read_text())
    picked = [c for c in state["picked"] if c["id"] == CAND]
    assert picked, f"{CAND} not in picked of {SOURCE_RUN}"
    cand_state = state["per_candidate"][CAND]
    cs = {"instruction": cand_state["instruction"], "spec_gate_ok": True}
    if a.skip_to == "testgen":
        cs["patch"] = cand_state["patch"]
    new_state = {
        "phase": "post-diversity",
        "picked": picked,
        "reserve": [],
        "novelty_rejected": [],
        "per_candidate": {CAND: cs},
    }
    (dst / "pipeline_state.json").write_text(json.dumps(new_state, indent=2) + "\n")
    print(f"seeded {dst} -> resume starts at {a.skip_to} for {CAND}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
