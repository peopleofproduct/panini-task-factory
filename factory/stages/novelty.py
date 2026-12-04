"""S3 Novelty gate — reject candidates that already exist upstream.

Three layers (docs/ARCHITECTURE.md §3):
  a. grep upstream main for the proposed identifiers;
  b. check upstream CHANGELOG / release notes;
  c. LLM judge over the upstream diff v<base>..main for touched files.

Every rejection is logged with its reason — see evidence/novelty_rejections.md.
The z.iban() case is the regression test for this gate.
"""

from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path
from typing import Any

from ..adapters import RepoAdapter
from ..llm import LLMClient, errors
from ..runctx import RunCtx
from .. import workspace

_IDENT = re.compile(r"\b([a-zA-Z_]\w{2,})\b")

_VERDICT_SCHEMA = {
    "type": "object",
    "required": ["novel"],
    "properties": {
        "novel": {"type": "boolean"},
        "reason": {"type": "string"},
    },
    "additionalProperties": False,
}


def build_judge_prompt(candidate: dict[str, Any], changelog: str,
                       upstream_diff: str, base_commit: str,
                       upstream_branch: str) -> str:
    return f"""Decide whether this feature ALREADY EXISTS upstream in zod main.

CANDIDATE:
{json.dumps(candidate, indent=2)[:4000]}

UPSTREAM CHANGELOG (excerpt):
{changelog[:8000]}

DIFF STAT {base_commit}..{upstream_branch}:
{upstream_diff}

If any part of the candidate's core behaviour exists upstream, answer
{{"novel": false, "reason": "<what exists>"}}. Otherwise {{"novel": true}}."""


def _grep_upstream(repo: Path, terms: list[str]) -> dict[str, list[str]]:
    hits: dict[str, list[str]] = {}
    for term in terms:
        p = subprocess.run(
            ["git", "grep", "-l", "-i", term, "HEAD", "--", "packages/zod/src"],
            cwd=repo, capture_output=True, text=True,
        )
        files = [f for f in p.stdout.splitlines() if "CHANGELOG" not in f]
        if files:
            hits[term] = files[:10]
    return hits


def _candidate_terms(candidate: dict[str, Any]) -> list[str]:
    """Identifiers to grep for: the candidate's own coined API identifiers —
    tokens present in BOTH api_signature and title. Generic type names that
    appear only in the signature (ZodStringFormat, Params) and free-prose
    title words ("check", "Bank", "for") are excluded, else every candidate
    false-rejects on infrastructure/documentation noise."""
    stop = {"function", "return", "export", "const", "string", "number",
            "boolean", "params", "schema", "type", "zod", "z"}
    sig_terms = {
        m.group(1) for m in _IDENT.finditer(candidate.get("api_signature", ""))
        if m.group(1).lower() not in stop and not m.group(1).startswith("Zod")
    }
    title_terms = {
        m.group(1) for m in _IDENT.finditer(candidate.get("title", ""))
        if m.group(1) in sig_terms
    }
    common = sig_terms & title_terms
    return sorted(common if common else sig_terms)


def run(
    ctx: RunCtx,
    adapter: RepoAdapter,
    llm: LLMClient,
    candidates: list[dict[str, Any]],
    upstream_repo: Path,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Returns (accepted, rejected-with-reasons)."""
    t0 = time.time()
    workspace.upstream_clone(adapter, upstream_repo)

    changelog = ""
    for name in ("CHANGELOG.md", "CHANGELOG", "CHANGES.md"):
        p = upstream_repo / "packages" / "zod" / name
        if not p.exists():
            p = upstream_repo / name
        if p.exists():
            changelog = p.read_text()[:20000]
            break

    upstream_diff = subprocess.run(
        ["git", "diff", "--stat", adapter.base_commit, "HEAD"],
        cwd=upstream_repo, capture_output=True, text=True,
    ).stdout[:8000]

    accepted, rejected = [], []
    for cand in candidates:
        terms = _candidate_terms(cand)
        hits = _grep_upstream(upstream_repo, terms)
        if hits:
            rejected.append({
                "id": cand.get("id"), "reason": "upstream-grep",
                "detail": hits, "terms": terms,
            })
            continue
        prompt = build_judge_prompt(
            cand, changelog, upstream_diff,
            adapter.base_commit, adapter.upstream_branch,
        )
        try:
            verdict = llm.chat_json(
                "novelty-judge", prompt, _VERDICT_SCHEMA,
                model=llm.cfg.judge, candidate=cand.get("id"),
            )
        except errors.LLMOutputInvalid as e:
            # a judge that can't produce a verdict fails SAFE — reject rather
            # than let a possibly-duplicate candidate through
            rejected.append({
                "id": cand.get("id"), "reason": "judge-invalid",
                "detail": str(e)[:300],
            })
            continue
        if verdict.get("novel"):
            accepted.append(cand)
        else:
            rejected.append({
                "id": cand.get("id"), "reason": "llm-judge",
                "detail": verdict.get("reason"),
            })

    ctx.write_stage("novelty", {
        "accepted": [c.get("id") for c in accepted],
        "rejected": rejected,
        "duration_sec": round(time.time() - t0, 1),
    })
    ctx.log("S3", f"accepted={len(accepted)} rejected={len(rejected)}")
    return accepted, rejected
