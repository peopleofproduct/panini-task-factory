"""S2 Ideate — LLM proposes feature candidates grounded in the API surface.

Each candidate carries: id, axis, title, behaviour_rules, api_signature,
examples, edge_cases. Output is a JSON list; malformed output retries once.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

from ..adapters import RepoAdapter
from ..llm import LLMClient
from ..runctx import RunCtx

_SYSTEM = """You are a zod maintainer brainstorming realistic new features a
contributor might file as issues. Features must be NEW work (not bug fixes),
implementable in TypeScript, and plausible maintainer requests. Ground every
idea in the library's existing public API surface."""

_JSON_BLOCK = re.compile(r"```(?:json)?\s*(\[.*?\])\s*```", re.DOTALL)

CANDIDATES_SCHEMA = {
    "type": "array",
    "minItems": 1,
    "items": {
        "type": "object",
        "required": ["id", "axis", "title"],
        "properties": {
            "id": {"type": "string"},
            "axis": {"type": "string"},
            "title": {"type": "string"},
            "behaviour_rules": {"type": "array"},
            "api_signature": {"type": "string"},
            "examples": {"type": "array"},
            "edge_cases": {"type": "array"},
            "files_touched": {"type": "array"},
        },
    },
}


def _parse_candidates(text: str) -> list[dict[str, Any]]:
    m = _JSON_BLOCK.search(text)
    raw = json.loads(m.group(1) if m else text)
    assert isinstance(raw, list)
    return [c for c in raw if isinstance(c, dict) and c.get("title")]


def build_prompt(api_surface: dict[str, list[str]], axes: list[str], n: int,
                 avoid_ids: list[str] | None = None) -> str:
    avoid = ""
    if avoid_ids:
        avoid = f"""
Already-proposed candidates — do NOT re-propose these or close variants
(they were either rejected as non-novel against upstream or already
attempted): {json.dumps(sorted(set(avoid_ids)))}
"""
    return f"""Propose {n} candidate NEW features for this TypeScript
validation library. Each must be a feature-development task — no bug fixes,
no docs, no refactors.

Assign each to exactly one variation axis:
{json.dumps(axes, indent=2)}

Requirements per candidate (return a JSON array of objects):
- "id": kebab-case task id (e.g. "zod-gstin")
- "axis": one of the axes above
- "title": maintainer-style title
- "behaviour_rules": array of precise observable behaviours
- "api_signature": exact public API signature (TypeScript)
- "examples": array of code examples
- "edge_cases": array of edge cases
- "files_touched": best guess of source files to modify

Public API surface (existing exports — do NOT propose anything already here):
{json.dumps(api_surface, indent=2)}
{avoid}
Prefer precision: one good idea per axis beats fifteen shallow ones."""


def run(
    ctx: RunCtx,
    adapter: RepoAdapter,
    llm: LLMClient,
    api_surface: dict[str, list[str]],
    axes: list[str],
    n_candidates: int = 15,
    avoid_ids: list[str] | None = None,
) -> list[dict[str, Any]]:
    t0 = time.time()
    prompt = build_prompt(api_surface, axes, n_candidates, avoid_ids)
    candidates = llm.chat_json(
        "ideate", prompt, CANDIDATES_SCHEMA, model=llm.cfg.ideate
    )
    ctx.write_stage("ideate", {
        "proposed": len(candidates),
        "ids": [c.get("id") for c in candidates],
        "duration_sec": round(time.time() - t0, 1),
    })
    ctx.state["candidates"] = candidates
    ctx.log("S2", f"proposed {len(candidates)} candidates")
    return candidates
