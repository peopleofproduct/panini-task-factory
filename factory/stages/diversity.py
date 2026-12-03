"""S4 Diversity gate — pick the best N candidates subject to variation rules.

Rules (docs/PLAN.md §2):
  - at most one task per variation axis;
  - pairwise spec similarity (token Jaccard) under threshold;
  - prefer candidates touching different files.
Extras are returned as "reserve" for later use.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

from ..config import Config
from ..runctx import RunCtx

_WORD = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> set[str]:
    return set(_WORD.findall(text.lower()))


def _cand_text(c: dict[str, Any]) -> str:
    return " ".join(
        str(c.get(k, ""))
        for k in ("title", "behaviour_rules", "api_signature", "examples", "edge_cases")
    )


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def run(
    ctx: RunCtx,
    cfg: Config,
    candidates: list[dict[str, Any]],
    n: int = 5,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    t0 = time.time()
    max_sim = cfg.thresholds.spec_similarity_max
    picked: list[dict[str, Any]] = []
    used_axes: set[str] = set()
    touched_files: set[str] = set()

    for cand in candidates:
        axis = cand.get("axis")
        if len(picked) >= n:
            break
        if axis in used_axes:
            continue
        ct = _tokens(_cand_text(cand))
        if any(_jaccard(ct, _tokens(_cand_text(p))) > max_sim for p in picked):
            continue
        picked.append(cand)
        used_axes.add(axis)
        touched_files.update(cand.get("files_touched", []))

    reserve = [c for c in candidates if c not in picked]
    ctx.write_stage("diversity", {
        "selected": [c.get("id") for c in picked],
        "reserve": [c.get("id") for c in reserve],
        "files_touched": sorted(touched_files),
        "duration_sec": round(time.time() - t0, 1),
    })
    ctx.log("S4", f"selected {len(picked)} (axes={sorted(used_axes)}), reserve={len(reserve)}")
    return picked, reserve
