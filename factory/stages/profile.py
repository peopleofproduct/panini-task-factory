"""S1 Profile — establish ground truth about the target repo.

Steps: build env image -> run the full test suite inside it -> parse every
test ID into the canonical scheme -> emit pass_to_pass candidates + the
public API surface used to ground ideation.

Outputs (runs/<id>/profile/):
  results.json        raw vitest JSON
  pass_to_pass.json   canonical IDs of all tests that passed at base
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


def run(ctx: RunCtx, adapter: RepoAdapter, cfg: Config, rebuild: bool = False) -> dict:
    t0 = time.time()
    stage = ctx.stage_dir("profile")
    image = ensure_env_image(ctx, adapter, cfg, rebuild=rebuild)

    ctx.log("S1", "running full test suite inside env image (~1 min)")
    p = docker(
        "run", "--rm", image, "bash", "-c",
        " ".join(adapter.test_cmd("/tmp/results.json"))
        + " && cat /tmp/results.json",
        check=False,
    )
    (stage / "test-stdout.txt").write_text(p.stdout + p.stderr)
    # results JSON is the last JSON blob in stdout — the suite prints after it
    marker = p.stdout.find('{"numTotalTestSuites"')
    if marker < 0:
        raise RuntimeError(
            f"baseline suite produced no JSON results; see {stage}/test-stdout.txt"
        )
    raw = json.loads(p.stdout[marker:])
    (stage / "results.json").write_text(json.dumps(raw))

    results = adapter.parse_results(raw)
    seen: dict[str, str] = {}
    for r in results:
        seen[r.id] = r.status
    pass_to_pass = sorted(i for i, s in seen.items() if s == "passed")
    (stage / "pass_to_pass.json").write_text(json.dumps(pass_to_pass, indent=2))

    surface = _extract_api_surface(image, adapter, stage)
    (stage / "api_surface.json").write_text(json.dumps(surface, indent=2))

    summary = {
        "image": image,
        "total_assertions": len(results),
        "unique_ids": len(seen),
        "pass_to_pass": len(pass_to_pass),
        "api_surface_files": len(surface),
        "duration_sec": round(time.time() - t0, 1),
    }
    ctx.write_stage("profile", summary)
    ctx.log("S1", f"pass_to_pass={len(pass_to_pass)} ids, api files={len(surface)}")
    ctx.state["profile"] = summary
    ctx.state["pass_to_pass_path"] = str(stage / "pass_to_pass.json")
    return summary
