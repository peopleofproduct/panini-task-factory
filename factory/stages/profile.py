"""S1 Profile — establish ground truth about the target repo.

Steps: build env image -> run the full test suite inside it `baseline_runs`
times -> parse every test ID into the canonical scheme -> pass_to_pass is
the IDs green in EVERY run (flake quarantine), plus the public API surface
used to ground ideation.

Outputs (runs/<id>/profile/):
  results.json        raw vitest JSON (last baseline run)
  run-<n>.json        raw vitest JSON per baseline run
  pass_to_pass.json   canonical IDs green in all baseline runs
  quarantine.json     IDs dropped because they were not green in every run
  api_surface.json    exported names per public-API file
  profile.json        stage summary (written via ctx.write_stage)
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from ..adapters import RepoAdapter
from ..config import Config
from ..images import docker, ensure_env_image
from ..runctx import RunCtx

_EXPORT = re.compile(r"export (?:const|function|class|interface|type)\s+(\w+)")


def _extract_api_surface(image: str, adapter: RepoAdapter, work: Path) -> dict[str, list[str]]:
    surface: dict[str, list[str]] = {}
    for rel in adapter.api_surface_files():
        p = docker(
            "run", "--rm", image, "cat", f"{adapter.workdir()}/{rel}", check=False
        )
        if p.returncode != 0:
            continue
        (work / "api").mkdir(exist_ok=True)
        (work / "api" / Path(rel).name).write_text(p.stdout)
        surface[rel] = _EXPORT.findall(p.stdout)
    return surface


def _effective_status(results) -> dict[str, str]:
    """Canonical id -> conservative status.

    22 test titles are duplicated within their files (44 collisions across
    runtime+typecheck — see evidence/flake_quarantine.md): one canonical ID
    maps to >1 assertion. Last-write-wins could mask a failing duplicate,
    so any non-"passed" occurrence wins.
    """
    seen: dict[str, str] = {}
    for r in results:
        if r.id not in seen or seen[r.id] == "passed":
            seen[r.id] = r.status
    return seen


def _run_suite(
    ctx: RunCtx, image: str, adapter: RepoAdapter, stage: Path, tag: str
) -> dict:
    """One suite run; retries once on missing JSON output (transient vitest
    non-zero exits were observed — V5 open issue)."""
    for attempt in (1, 2):
        p = docker(
            "run", "--rm", image, "bash", "-c",
            " ".join(adapter.test_cmd("/tmp/results.json"))
            + " && cat /tmp/results.json",
            check=False,
        )
        (stage / f"test-stdout-{tag}-{attempt}.txt").write_text(p.stdout + p.stderr)
        # results JSON is the last JSON blob in stdout — the suite prints after it
        marker = p.stdout.find('{"numTotalTestSuites"')
        if marker >= 0:
            return json.loads(p.stdout[marker:])
        ctx.log("S1", f"suite run {tag} attempt {attempt} produced no JSON results")
    raise RuntimeError(
        f"baseline suite produced no JSON results after 2 attempts; see {stage}/test-stdout-{tag}-*.txt"
    )


def run(ctx: RunCtx, adapter: RepoAdapter, cfg: Config, rebuild: bool = False) -> dict:
    t0 = time.time()
    stage = ctx.stage_dir("profile")
    image = ensure_env_image(ctx, adapter, cfg, rebuild=rebuild)

    baseline_runs = max(1, int(cfg.pipeline.get("baseline_runs", 3)))
    per_run_passed: list[set[str]] = []
    run_stats: list[dict] = []
    raw = None
    for n in range(1, baseline_runs + 1):
        ctx.log("S1", f"running full test suite inside env image (~1 min) — baseline {n}/{baseline_runs}")
        raw = _run_suite(ctx, image, adapter, stage, f"run{n}")
        (stage / f"run-{n}.json").write_text(json.dumps(raw))
        seen = _effective_status(adapter.parse_results(raw))
        green = {i for i, s in seen.items() if s == "passed"}
        per_run_passed.append(green)
        run_stats.append({"run": n, "unique_ids": len(seen), "green": len(green)})
        ctx.log("S1", f"baseline {n}: {len(green)}/{len(seen)} green")
    (stage / "results.json").write_text(json.dumps(raw))

    pass_to_pass = sorted(set.intersection(*per_run_passed))
    quarantined = sorted(
        (set.union(*per_run_passed) - set(pass_to_pass))
    )
    (stage / "pass_to_pass.json").write_text(json.dumps(pass_to_pass, indent=2))
    (stage / "quarantine.json").write_text(json.dumps({
        "baseline_runs": baseline_runs,
        "run_stats": run_stats,
        "quarantined_ids": quarantined,
    }, indent=2))
    if quarantined:
        ctx.log("S1", f"flake quarantine dropped {len(quarantined)} ids: {quarantined}")

    surface = _extract_api_surface(image, adapter, stage)
    (stage / "api_surface.json").write_text(json.dumps(surface, indent=2))

    summary = {
        "image": image,
        "baseline_runs": baseline_runs,
        "run_stats": run_stats,
        "unique_ids": run_stats[-1]["unique_ids"],
        "pass_to_pass": len(pass_to_pass),
        "quarantined": quarantined,
        "api_surface_files": len(surface),
        "duration_sec": round(time.time() - t0, 1),
    }
    ctx.write_stage("profile", summary)
    ctx.log("S1", f"pass_to_pass={len(pass_to_pass)} ids, api files={len(surface)}")

    # publish to the shared profile cache — `factory preflight` requires this
    # for the pinned base commit before any paid run
    from ..config import REPO_ROOT
    import shutil
    cache = REPO_ROOT / "runs" / "_profile-cache" / adapter.base_commit
    cache.mkdir(parents=True, exist_ok=True)
    for name in ("pass_to_pass.json", "quarantine.json", "api_surface.json"):
        shutil.copy(stage / name, cache / name)

    ctx.state["profile"] = summary
    ctx.state["pass_to_pass_path"] = str(stage / "pass_to_pass.json")
    return summary
