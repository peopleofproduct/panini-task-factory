"""`factory` CLI — the pipeline entry point.

  factory run --repo zod --n 5 --out tasks/     full pipeline S1-S8
  factory profile [--rebuild]                   S1 only
  factory validate <task_dir>...                S7 checks on existing packages
  factory report                                regenerate reports/summary.*

All LLM calls and stage results are logged under runs/<run-id>/.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, stages
from .adapters import ADAPTERS, ZodAdapter
from .config import REPO_ROOT, Config, load_config
from .llm import LLMClient, LLMUnavailable
from .runctx import RunCtx
from . import workspace


def _adapter(name: str, cfg: Config):
    if name in ADAPTERS:
        adapter = ADAPTERS[name]()
        # keep the pinned facts honest: config must agree with the adapter
        assert adapter.base_commit == cfg.repo.base_commit, (
            "config base_commit disagrees with adapter"
        )
        return adapter
    raise SystemExit(f"unknown repo {name!r}; adapters: {sorted(ADAPTERS)}")


def cmd_run(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    adapter = _adapter(args.repo, cfg)
    ctx = RunCtx.create()
    ctx.log("run", f"factory {__version__} run_id={ctx.run_id} repo={args.repo} n={args.n}")

    # S1 — profile
    stages.profile.run(ctx, adapter, cfg, rebuild=args.rebuild_env)

    llm = LLMClient(
        cfg.models, ctx.run_dir,
        token_budget=int(cfg.pipeline.get("token_budget", 0)),
    )
    try:
        llm.check_available()
    except LLMUnavailable as e:
        ctx.log("run", f"LLM backend unavailable: {e}")
        ctx.log("run", "S1 profile completed; generation stages need an LLM backend.")
        return 2

    checkout = workspace.checkout_at_base(adapter, ctx.run_dir / "work" / "repo")
    upstream = ctx.run_dir / "work" / "upstream"

    api_surface = json.loads(
        (ctx.run_dir / "profile" / "api_surface.json").read_text()
    )

    # S2 — ideate
    candidates = stages.ideate.run(
        ctx, adapter, llm, api_surface,
        axes=cfg.pipeline.get("axes", []),
        n_candidates=cfg.pipeline.get("n_candidates", 15),
    )

    # S3 — novelty
    accepted, rejected = stages.novelty.run(ctx, adapter, llm, candidates, upstream)
    rej_path = REPO_ROOT / "evidence" / "novelty_rejections.json"
    rej_path.parent.mkdir(parents=True, exist_ok=True)
    rej_path.write_text(json.dumps(rejected, indent=2))

    # S4 — diversity
    picked, reserve = stages.diversity.run(
        ctx, cfg, accepted, n=args.n or cfg.pipeline.get("n_tasks", 5)
    )

    verdicts = []
    for cand in picked:
        try:
            instruction = stages.spec.run(ctx, adapter, llm, cand, api_surface)
            patch = stages.implement.run(ctx, adapter, llm, cand, instruction, checkout)
            test_file = stages.testgen.run(ctx, adapter, llm, cand, instruction, checkout)
            verdict = stages.validate.run(
                ctx, adapter, cfg, llm, cand, instruction, patch, test_file, checkout
            )
            if verdict.passed and verdict.task_dir:
                mut = stages.mutate.run(ctx, adapter, cfg, verdict.task_dir, cand)
                verdict.as_dict()  # keep as_dict exercised
                if mut.get("status") == "weak":
                    verdict.passed = False
                    verdict.failure_reason = (
                        f"mutation kill rate {mut.get('kill_rate')} below floor"
                    )
        except Exception as e:  # keep other candidates going
            ctx.log("run", f"{cand.get('id')}: pipeline error: {e}")
            verdict = {"task_id": cand.get("id"), "passed": False,
                       "failure_reason": f"pipeline error: {e}"}
        verdicts.append(verdict.as_dict() if hasattr(verdict, "as_dict") else verdict)

    # S8 — package
    result = stages.package.run(ctx, cfg, verdicts, out_dir=Path(args.out) if args.out else None)
    ctx.write_json("verdicts.json", verdicts)
    ctx.log("run", f"packaged: {result['packaged']}")
    return 0 if result["packaged"] else 1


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
    ap = argparse.ArgumentParser(prog="factory", description=__doc__)
    ap.add_argument("--version", action="version", version=f"factory {__version__}")
    sub = ap.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="run the full pipeline")
    p_run.add_argument("--repo", default="zod", choices=list(ADAPTERS))
    p_run.add_argument("--n", type=int, default=None, help="number of tasks to accept")
    p_run.add_argument("--out", default="tasks", help="task package output dir")
    p_run.add_argument("--config", type=Path, default=None)
    p_run.add_argument("--rebuild-env", action="store_true", help="rebuild env image")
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

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
