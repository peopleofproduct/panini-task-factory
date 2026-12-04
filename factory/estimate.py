"""`factory estimate --n <c>` — offline cost projection (A9/P6/P7).

Renders every stage prompt for one candidate from the committed fixtures +
cached profile artifacts, approximates tokens locally (chars/3.5 — labelled
estimate throughout), and prices expected vs worst-case (max_tokens) spend
under the current routing + caps. Zero LLM calls.
"""

from __future__ import annotations

import json
from pathlib import Path

from .adapters import ADAPTERS
from .config import REPO_ROOT, load_config
from .llm.client import build_api_payload
from .llm.cost import call_cost, estimate_tokens, projected_cost
from .stages import ideate, implement, novelty, spec, testgen, spec_gate


def _load_fixture(fx: Path, stage: str, cand: str) -> dict:
    for name in (f"{cand}.json", "default.json"):
        p = fx / stage / name
        if p.exists():
            return json.loads(p.read_text())
    return {}


def _api_surface(cfg) -> dict:
    cache = REPO_ROOT / "runs" / "_profile-cache" / cfg.repo.base_commit / "api_surface.json"
    if cache.exists():
        return json.loads(cache.read_text())
    # fall back to the newest profile stage output
    for p in sorted(REPO_ROOT.glob("runs/*/profile/api_surface.json"))[::-1]:
        return json.loads(p.read_text())
    return {"<profile-cache-missing>": ["run factory profile first"]}


def _style_samples(checkout: Path | None, adapter, fx_cand: str) -> str:
    # golden feature test doubles as the style reference offline
    golden = REPO_ROOT / "examples" / "golden" / fx_cand / "tests" / "feature"
    tests = sorted(golden.glob("*.test.ts"))
    return "\n\n".join(
        f"=== {f.name} (style reference) ===\n" + f.read_text()[:4000] for f in tests[:2]
    )


def run(args) -> int:
    cfg = load_config(args.config)
    adapter = ADAPTERS["zod"]()
    n = args.n
    cand_id = args.candidate
    fx = REPO_ROOT / cfg.mock.get("fixtures_dir", "fixtures/llm")
    surface = _api_surface(cfg)
    axes = cfg.pipeline.get("axes", [])
    max_tok = cfg.pipeline.get("max_tokens_per_call", {})
    pricing = cfg.pricing

    # candidate fixture: the ideate fixture's entry for --candidate
    ideate_fx = _load_fixture(fx, "ideate", "default")
    candidates = []
    try:
        candidates = json.loads(ideate_fx.get("response", "[]"))
    except json.JSONDecodeError:
        pass
    cand = next((c for c in candidates if c.get("id") == cand_id), None) or {
        "id": cand_id, "axis": "unknown", "title": cand_id,
        "behaviour_rules": [], "api_signature": "", "examples": [], "edge_cases": [],
    }
    instruction = (REPO_ROOT / "examples" / "golden" / cand_id / "instruction.md")
    instruction_text = instruction.read_text() if instruction.exists() else "<instruction>"

    rows: list[dict] = []

    def add(stage, model, prompt, sys_txt=""):
        est = estimate_tokens((sys_txt or "") + prompt)
        fix = _load_fixture(fx, stage, cand_id)
        fu = fix.get("usage") or {}
        expected = call_cost(model, fu, pricing) if fu else 0.0
        mt = max_tok.get(stage, 8192)
        worst = projected_cost(model, est, mt, pricing)
        rows.append({
            "stage": stage, "model": model, "est_in": est, "max_out": mt,
            "expected": expected, "worst": worst,
            "over100k": est > 100_000,
        })

    add("ideate", cfg.models.ideate, ideate.build_prompt(surface, axes, cfg.pipeline.get("n_candidates", 12)))
    add("novelty-judge", cfg.models.judge,
        novelty.build_judge_prompt(cand, "<changelog>", "<diffstat>", cfg.repo.base_commit, cfg.repo.upstream_branch))
    add("spec", cfg.models.spec, spec.build_prompt(cand, surface))
    add("spec-review", cfg.models.spec_review,
        f"<candidate json>\n{instruction_text[:8000]}")
    add("implement", cfg.models.implement, implement.build_prompt(instruction_text))
    add("testgen", cfg.models.testgen,
        testgen.build_prompt(instruction_text, _style_samples(None, adapter, cand_id),
                             adapter.feature_test_dir()))
    add("repair", cfg.models.repair, implement.build_prompt(instruction_text))

    print(f"\nfactory estimate — n={n} candidates (mock fixture: {cand_id})")
    print("tokens approximated as chars/3.5 — ESTIMATE ONLY\n")
    hdr = f"{'stage':<14} {'model':<18} {'est_in':>7} {'max_out':>7} {'$exp':>8} {'$worst':>8} {'<100k':>6}"
    print(hdr); print("-" * len(hdr))
    for r in rows:
        print(f"{r['stage']:<14} {r['model']:<18} {r['est_in']:>7} {r['max_out']:>7} "
              f"{r['expected']:>8.4f} {r['worst']:>8.4f} {'OK' if not r['over100k'] else 'OVER':>6}")

    exp_cand = sum(r["expected"] for r in rows if r["stage"] not in ("ideate", "repair"))
    worst_cand = sum(r["worst"] for r in rows if r["stage"] not in ("ideate", "repair"))
    repair_worst = 2 * max(r["worst"] for r in rows if r["stage"] == "repair")
    print("-" * len(hdr))
    print(f"per candidate : expected ${exp_cand:.4f} | worst ${worst_cand + repair_worst:.4f} (incl 2 repair rounds)")
    ideate_worst = next(r["worst"] for r in rows if r["stage"] == "ideate")
    print(f"run of {n}      : expected ${exp_cand * n:.4f} | worst ${worst_cand * n + repair_worst * n + ideate_worst:.4f} (incl 1 ideate call)")
    print(f"caps          : run ${cfg.pipeline.get('run_budget_usd')} | per-candidate ${cfg.pipeline.get('per_candidate_budget_usd')}")

    if args.show_payload:
        print("\n=== payload preview: one Haiku call (spec) ===")
        print(json.dumps(build_api_payload(
            model=cfg.models.spec, system="<<system prompt>>",
            prompt=spec.build_prompt(cand, surface)[:400] + " …",
            max_tokens=max_tok.get("spec", 8192),
        ), indent=2))
        print("\n=== payload preview: one Sonnet call (implement, tool-use schema) ===")
        print(json.dumps(build_api_payload(
            model=cfg.models.implement, system=implement._SYSTEM[:200] + " …",
            prompt=implement.build_prompt(instruction_text)[:400] + " …",
            max_tokens=max_tok.get("implement", 8192),
            schema={"type": "object", "properties": {"patch": {"type": "string"}}},
        ), indent=2))
        print("\nheaders that would accompany either call: "
              "{'x-api-key': '<redacted>', 'anthropic-version': '2023-06-01'}")
    return 0
