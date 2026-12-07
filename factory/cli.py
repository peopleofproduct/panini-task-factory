"""`factory` CLI — the pipeline entry point.

  factory run --repo zod --n 5 --out tasks/     full pipeline S1-S8
  factory run --resume <run-id>                 resume a crashed/interrupted run
  factory profile [--rebuild]                   S1 only
  factory validate <task_dir>...                S7 checks on existing packages
  factory preflight                             free GO/NO-GO before any paid run
  factory estimate --n <c> [--show-payload]     offline cost projection
  factory report                                regenerate reports/summary.*

All LLM calls and stage results are logged under runs/<run-id>/.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from . import __version__, stages
from .adapters import ADAPTERS, ZodAdapter
from .config import REPO_ROOT, Config, load_config
from .llm import (
    CandidateBudgetExceeded,
    LLMBudgetExceeded,
    LLMClient,
    LLMOfflineBlocked,
    LLMUnavailable,
)
from .runctx import RunCtx
from . import workspace

_SHARED = "runs/_shared"


def _adapter(name: str, cfg: Config):
    if name in ADAPTERS:
        adapter = ADAPTERS[name]()
        # keep the pinned facts honest: config must agree with the adapter
        assert adapter.base_commit == cfg.repo.base_commit, (
            "config base_commit disagrees with adapter"
        )
        return adapter
    raise SystemExit(f"unknown repo {name!r}; adapters: {sorted(ADAPTERS)}")


def _shared_dir(ctx: RunCtx, name: str) -> Path:
    d = REPO_ROOT / _SHARED / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def _make_llm(cfg: Config, ctx: RunCtx, args: argparse.Namespace) -> LLMClient:
    return LLMClient(
        cfg.models, ctx.run_dir,
        pricing=cfg.pricing,
        run_budget_usd=float(cfg.pipeline.get("run_budget_usd", 0)),
        per_candidate_budget_usd=float(cfg.pipeline.get("per_candidate_budget_usd", 0)),
        token_budget=int(cfg.pipeline.get("token_budget", 0)),
        max_tokens_per_stage=cfg.pipeline.get("max_tokens_per_call", {}),
        use_cache=not getattr(args, "no_llm_cache", False),
        logger=ctx.log,
        mock_fixtures=Path(cfg.mock.get("fixtures_dir", "fixtures/llm")),
    )


def _load_state(ctx: RunCtx) -> dict:
    p = ctx.run_dir / "pipeline_state.json"
    if p.exists():
        return json.loads(p.read_text())
    return {"phase": "init", "per_candidate": {}}


def _save_state(ctx: RunCtx, state: dict) -> None:
    (ctx.run_dir / "pipeline_state.json").write_text(
        json.dumps(state, indent=2, default=str) + "\n"
    )


def _fail_verdict(task_id: str, reason: str) -> dict:
    return {"task_id": task_id, "passed": False, "failure_reason": reason}


def _prior_candidate_ids(ctx: RunCtx) -> list[str]:
    """Candidate ids any earlier run proposed — rejected or picked — so ideate
    stops recycling the same pool. Read from each run's pipeline_state."""
    ids: list[str] = []
    runs_dir = ctx.run_dir.parent
    for state_file in sorted(runs_dir.glob("*/pipeline_state.json")):
        if state_file.parent == ctx.run_dir:
            continue
        try:
            s = json.loads(state_file.read_text())
        except json.JSONDecodeError:
            continue
        ids += [r.get("id", "") for r in s.get("novelty_rejected", [])]
        ids += [c.get("id", "") for c in s.get("picked", [])]
        ids += list(s.get("per_candidate", {}).keys())
    rej = REPO_ROOT / "evidence" / "novelty_rejections.json"
    if rej.exists():
        try:
            ids += [r.get("id", "") for r in json.loads(rej.read_text())]
        except json.JSONDecodeError:
            pass
    return [i for i in ids if i]


def cmd_run(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    adapter = _adapter(args.repo, cfg)
    ctx = RunCtx.create(run_id=args.resume, resume=bool(args.resume))
    state = _load_state(ctx)
    ctx.log("run", f"factory {__version__} run_id={ctx.run_id} repo={args.repo} "
                   f"n={args.n} resume={bool(args.resume)}")

    out_dir = Path(args.out) if args.out else REPO_ROOT / "tasks"
    backend = os.environ.get("PANINI_LLM_BACKEND") or cfg.models.backend
    if backend == "mock" and str(out_dir) == "tasks":
        out_dir = REPO_ROOT / "out" / "mock-tasks"
        ctx.log("run", f"mock backend — output redirected to {out_dir}")

    # S1 — profile (free; cached on resume)
    profile_done = (
        args.resume
        and (ctx.run_dir / "profile" / "pass_to_pass.json").exists()
    )
    if profile_done:
        ctx.state["pass_to_pass_path"] = str(
            ctx.run_dir / "profile" / "pass_to_pass.json"
        )
        ctx.log("S1", "reusing cached profile (resume)")
    else:
        stages.profile.run(ctx, adapter, cfg, rebuild=args.rebuild_env)

    llm = _make_llm(cfg, ctx, args)
    try:
        llm.check_available()
    except (LLMUnavailable, LLMOfflineBlocked) as e:
        ctx.log("run", f"LLM backend unavailable: {e}")
        ctx.log("run", "S1 profile completed; generation stages need an LLM backend.")
        return 2

    checkout = workspace.checkout_at_base(adapter, _shared_dir(ctx, "repo"))
    upstream = _shared_dir(ctx, "upstream")
    api_surface = json.loads(
        (ctx.run_dir / "profile" / "api_surface.json").read_text()
    )

    # S2-S4 — once per run; skipped wholesale on resume
    if state["phase"] != "post-diversity":
        try:
            candidates = stages.ideate.run(
                ctx, adapter, llm, api_surface,
                axes=cfg.pipeline.get("axes", []),
                n_candidates=cfg.pipeline.get("n_candidates", 15),
                avoid_ids=_prior_candidate_ids(ctx),
            )
            accepted, rejected = stages.novelty.run(
                ctx, adapter, llm, candidates, upstream
            )
            (ctx.run_dir / "novelty_rejections.json").write_text(
                json.dumps(rejected, indent=2)
            )
            if backend != "mock":
                shared = REPO_ROOT / "evidence" / "novelty_rejections.json"
                shared.parent.mkdir(parents=True, exist_ok=True)
                try:
                    prior = json.loads(shared.read_text()) if shared.exists() else []
                except json.JSONDecodeError:
                    prior = []
                seen = {r.get("id") for r in prior}
                shared.write_text(json.dumps(
                    prior + [r for r in rejected if r.get("id") not in seen],
                    indent=2,
                ))
            picked, reserve = stages.diversity.run(
                ctx, cfg, accepted, n=args.n or cfg.pipeline.get("n_tasks", 5)
            )
            state["phase"] = "post-diversity"
            state["picked"] = picked
            state["reserve"] = [c.get("id") for c in reserve]
            state["novelty_rejected"] = rejected
            _save_state(ctx, state)
        except LLMBudgetExceeded as e:
            ctx.log("run", f"run budget exhausted during S2-S4: {e}")
            _save_state(ctx, state)
            return 3
        except KeyboardInterrupt:
            ctx.log("run", f"interrupted during S2-S4 — resume with "
                          f"`factory run --resume {ctx.run_id}`")
            _save_state(ctx, state)
            return 130
        except Exception as e:
            ctx.log("run", f"S2-S4 failed, no candidates to process: {e}")
            _save_state(ctx, state)
            return 3
    else:
        picked = state["picked"]
        ctx.log("run", f"resume: skipping S2-S4 ({len(picked)} picked candidates)")

    # S5-S7 — per-candidate with checkpointing + budget gates
    verdicts: list[dict] = []
    for cand in picked:
        cid = cand["id"]
        cs = state["per_candidate"].setdefault(cid, {})
        if cs.get("verdict") is not None:
            ctx.log("run", f"{cid}: resume skip (verdict already recorded)")
            verdicts.append(cs["verdict"])
            continue
        try:
            if "instruction" not in cs:
                cs["instruction"] = str(
                    stages.spec.run(ctx, adapter, llm, cand, api_surface)
                )
                _save_state(ctx, state)
            instruction = Path(cs["instruction"])

            # cheap gates before any Sonnet spend (A6 order)
            if "spec_gate_ok" not in cs:
                ok, reason = stages.spec_gate.run(
                    ctx, adapter, llm, cand, instruction,
                    review=bool(cfg.pipeline.get("spec_review_enabled", True)),
                )
                # bounded self-repair: findings back to the writer, re-gate;
                # live runs showed one round often leaves residual gaps
                max_repairs = int(cfg.pipeline.get("spec_repair_rounds", 2))
                for _ in range(max_repairs if cfg.pipeline.get("spec_repair_enabled", True) else 0):
                    if ok:
                        break
                    instruction = stages.spec.repair(
                        ctx, llm, cand, instruction, reason)
                    cs["instruction"] = str(instruction)
                    cs["spec_repaired"] = True
                    ok, reason = stages.spec_gate.run(
                        ctx, adapter, llm, cand, instruction,
                        review=bool(cfg.pipeline.get("spec_review_enabled", True)),
                    )
                cs["spec_gate_ok"] = ok
                if not ok:
                    cs["verdict"] = _fail_verdict(cid, f"spec gate: {reason}")
                    _save_state(ctx, state)
                    verdicts.append(cs["verdict"])
                    continue
                _save_state(ctx, state)

            if "patch" not in cs:
                cs["patch"] = str(
                    stages.implement.run(ctx, adapter, llm, cand, instruction, checkout)
                )
                _save_state(ctx, state)
            if "test_file" not in cs:
                cs["test_file"] = str(
                    stages.testgen.run(ctx, adapter, llm, cand, instruction, checkout)
                )
                _save_state(ctx, state)
            if "verdict" not in cs:
                verdict = stages.validate.run(
                    ctx, adapter, cfg, llm, cand, instruction,
                    Path(cs["patch"]), Path(cs["test_file"]), checkout,
                )
                if verdict.passed and verdict.task_dir:
                    mut = stages.mutate.run(ctx, adapter, cfg, verdict.task_dir, cand)
                    if mut.get("status") == "weak":
                        verdict.passed = False
                        verdict.failure_reason = (
                            f"mutation kill rate {mut.get('kill_rate')} below floor"
                        )
                cs["verdict"] = verdict.as_dict()
                _save_state(ctx, state)
            verdicts.append(cs["verdict"])
        except CandidateBudgetExceeded as e:
            ctx.log("run", f"{cid}: {e}")
            cs["verdict"] = _fail_verdict(cid, "budget_exhausted")
            _save_state(ctx, state)
            verdicts.append(cs["verdict"])
            continue
        except LLMBudgetExceeded as e:
            ctx.log("run", f"run budget exhausted: {e}")
            cs["verdict"] = _fail_verdict(cid, "budget_exhausted")
            _save_state(ctx, state)
            verdicts.append(cs["verdict"])
            break
        except KeyboardInterrupt:
            ctx.log("run", f"interrupted during {cid} — state saved; "
                          f"resume with `factory run --resume {ctx.run_id}`")
            _save_state(ctx, state)
            return 130
        except Exception as e:  # keep other candidates going
            ctx.log("run", f"{cid}: pipeline error: {e}")
            cs["verdict"] = _fail_verdict(cid, f"pipeline error: {e}")
            _save_state(ctx, state)
            verdicts.append(cs["verdict"])
            continue

    # S8 — package
    result = stages.package.run(ctx, cfg, verdicts, out_dir=out_dir)
    state["phase"] = "done"
    _save_state(ctx, state)
    ctx.write_json("verdicts.json", verdicts)
    _print_funnel(ctx, state, verdicts, result["packaged"])
    return 0 if result["packaged"] else 1


def _print_funnel(ctx: RunCtx, state: dict, verdicts: list[dict],
                  packaged: list[str]) -> None:
    rejected = state.get("novelty_rejected", [])
    usage_p = ctx.run_dir / "llm" / "usage.json"
    total_cost = (
        json.loads(usage_p.read_text())["total"]["cost_usd"]
        if usage_p.exists() else 0.0
    )
    lines = [
        "",
        "=================== FUNNEL ===================",
        f"novelty-rejected : {len(rejected)}"
        + (f" ({[r['id'] for r in rejected]})" if rejected else ""),
        f"verdicts         : {len(verdicts)}"
        f" (pass={sum(1 for v in verdicts if v.get('passed'))}"
        f" fail={sum(1 for v in verdicts if not v.get('passed'))})",
        f"packaged         : {packaged}",
        f"total LLM cost   : ${total_cost:.4f}",
        "==============================================",
    ]
    for line in lines:
        ctx.log("funnel", line)


def cmd_validate(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    failures = 0
    for td in args.task_dirs:
        td = Path(td)
        ctx = RunCtx.create()
        rc, out = stages_validate_lint(td, cfg)
        print(f"{td}: lint rc={rc}\n{out}")
        nop = stages_validate_run(td, "nop", ctx)
        oracle = stages_validate_run(td, "oracle", ctx)
        print(f"{td}: nop={nop.reward} oracle={oracle.reward}")
        for tag, r in (("nop", nop), ("oracle", oracle)):
            if r.reward is None and r.error_hint:
                print(f"{td}: {tag} produced no reward —\n{r.error_hint}")
        if nop.reward != cfg.thresholds.nop_required or oracle.reward != cfg.thresholds.oracle_required:
            failures += 1
    return 1 if failures else 0


def stages_validate_lint(td: Path, cfg: Config):
    from . import harbor_runner
    return harbor_runner.lint(td, cfg.harbor.get("lint_ignore_rules", []))


def stages_validate_run(td: Path, agent: str, ctx: RunCtx):
    from . import harbor_runner
    return harbor_runner.run(td, agent, ctx.run_dir / agent)


def cmd_report(args: argparse.Namespace) -> int:
    reports = REPO_ROOT / "reports"
    reports.mkdir(exist_ok=True)
    verdicts = sorted(REPO_ROOT.glob("runs/*/verdicts.json"), key=lambda p: p.stat().st_mtime)
    if not verdicts:
        print("no runs with verdicts.json yet")
        return 1
    latest = json.loads(verdicts[-1].read_text())
    lines = ["# Factory run summary", ""]
    lines.append("| task | nop | oracle | partial | repairs | verdict |")
    lines.append("|------|-----|--------|---------|---------|---------|")
    for v in latest:
        lines.append(
            f"| {v.get('task_id')} | {v.get('nop_reward')} | {v.get('oracle_rewards')} "
            f"| {v.get('partial_reward')} | {v.get('repair_rounds', 0)} "
            f"| {'PASS' if v.get('passed') else 'FAIL: ' + str(v.get('failure_reason'))} |"
        )
    out = reports / "summary.md"
    out.write_text("\n".join(lines) + "\n")
    print(f"wrote {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    from dotenv import load_dotenv
    load_dotenv()  # judges: paste keys into .env — env vars still win
    ap = argparse.ArgumentParser(prog="factory", description=__doc__)
    ap.add_argument("--version", action="version", version=f"factory {__version__}")
    sub = ap.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="run the full pipeline")
    p_run.add_argument("--repo", default="zod", choices=list(ADAPTERS))
    p_run.add_argument("--n", type=int, default=None, help="number of tasks to accept")
    p_run.add_argument("--out", default="tasks", help="task package output dir")
    p_run.add_argument("--config", type=Path, default=None)
    p_run.add_argument("--rebuild-env", action="store_true", help="rebuild env image")
    p_run.add_argument("--resume", default=None, metavar="RUN_ID",
                       help="resume a previous run dir, skipping completed stages")
    p_run.add_argument("--no-llm-cache", action="store_true",
                       help="bypass the request/response cache")
    p_run.set_defaults(fn=cmd_run)

    p_prof = sub.add_parser("profile", help="S1 only")
    p_prof.add_argument("--repo", default="zod", choices=list(ADAPTERS))
    p_prof.add_argument("--config", type=Path, default=None)
    p_prof.add_argument("--rebuild-env", action="store_true")
    p_prof.set_defaults(fn=lambda a: (
        stages.profile.run(RunCtx.create(), _adapter(a.repo, load_config(a.config)),
                           load_config(a.config), rebuild=a.rebuild_env)
        and 0) or 0)

    p_val = sub.add_parser("validate", help="lint + nop + oracle on task dirs")
    p_val.add_argument("task_dirs", nargs="+")
    p_val.add_argument("--config", type=Path, default=None)
    p_val.set_defaults(fn=cmd_validate)

    p_rep = sub.add_parser("report", help="write reports/summary.md")
    p_rep.set_defaults(fn=cmd_report)

    from . import estimate, preflight

    p_pf = sub.add_parser("preflight", help="free GO/NO-GO checks before a paid run")
    p_pf.add_argument("--config", type=Path, default=None)
    p_pf.set_defaults(fn=preflight.run)

    p_est = sub.add_parser("estimate", help="offline cost projection from fixtures")
    p_est.add_argument("--n", type=int, default=5)
    p_est.add_argument("--candidate", default="zod-gstin")
    p_est.add_argument("--config", type=Path, default=None)
    p_est.add_argument("--show-payload", action="store_true",
                       help="print the exact API payloads that would be sent")
    p_est.set_defaults(fn=estimate.run)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
