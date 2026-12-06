"""S7 Validate — the fairness matrix every task must pass.

Per candidate:
  1. Assemble the task package from templates.
  2. harbor lint (with the documented shared-verifier exception).
  3. nop run must be 0.0      -> feature absent at base; tests fail-to-pass.
  4. oracle runs must be 1.0 x N -> reference solves it; grader stable.
  5. partial patch check      -> reward in [0, 1): grading discriminates.
  6. Repair loop (<= repair_rounds_max) feeding failures back to the right
     agent; persistent failure returns a verdict the caller archives to
     failures/.
"""

from __future__ import annotations

import json
import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .. import __version__, harbor_runner, render, workspace
from ..adapters import RepoAdapter
from ..config import Config
from ..images import docker, image_tag
from ..llm import LLMClient
from ..runctx import RunCtx


@dataclass
class Verdict:
    task_id: str
    passed: bool
    nop_reward: float | None = None
    oracle_rewards: list[float] = field(default_factory=list)
    partial_reward: float | None = None
    lint_rc: int = -1
    lint_output: str = ""
    repair_rounds: int = 0
    failure_reason: str | None = None
    task_dir: Path | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "passed": self.passed,
            "nop_reward": self.nop_reward,
            "oracle_rewards": self.oracle_rewards,
            "partial_reward": self.partial_reward,
            "lint_rc": self.lint_rc,
            "repair_rounds": self.repair_rounds,
            "failure_reason": self.failure_reason,
            "task_dir": str(self.task_dir) if self.task_dir else None,
        }


def assemble_task(
    adapter: RepoAdapter,
    cfg: Config,
    candidate: dict[str, Any],
    instruction: Path,
    patch: Path,
    test_file: Path,
    pass_to_pass_path: Path,
    fail_to_pass: list[str],
    task_dir: Path,
) -> Path:
    """Write a complete Harbor task package into task_dir."""
    task_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy(instruction, task_dir / "instruction.md")
    render.render_task_toml(
        adapter, cfg, task_dir,
        task_id=candidate["id"], axis=candidate["axis"],
        title=candidate["title"], generator_version=__version__,
    )
    render.render_environment(adapter, cfg, task_dir)
    render.render_tests(adapter, cfg, task_dir)
    render.render_solve_sh(adapter, cfg, task_dir)
    shutil.copy(patch, task_dir / "solution" / "solution.patch")
    feat = task_dir / "tests" / "feature"
    feat.mkdir(parents=True, exist_ok=True)
    shutil.copy(test_file, feat / test_file.name)
    (task_dir / "tests" / "fail_to_pass.json").write_text(
        json.dumps(sorted(fail_to_pass), indent=2)
    )
    shutil.copy(pass_to_pass_path, task_dir / "tests" / "pass_to_pass.json")
    return task_dir


def _harvest_ftp(
    ctx: RunCtx, adapter: RepoAdapter, patch: Path, test_file: Path, work: Path
) -> list[str]:
    """Run the suite in the env image with patch+test applied; return the
    feature file's canonical test IDs."""
    work.mkdir(parents=True, exist_ok=True)
    image = image_tag(adapter)
    name = f"panini-harvest-{int(time.time())}"
    docker("run", "-d", "--name", name, image, "sleep", "300")
    try:
        docker("cp", str(patch), f"{name}:/tmp/solution.patch")
        # Build BEFORE copying the feature test in: `pnpm build`'s postbuild
        # runs biome over the whole tree, and a lint-tripping generated test
        # (e.g. a precision-losing numeric literal) must not fail the build.
        prep = docker(
            "exec", name, "bash", "-c",
            f"cd {adapter.workdir()} && git apply /tmp/solution.patch "
            f"&& {' '.join(adapter.build_cmd())} >/tmp/harvest-build.log 2>&1",
            check=False,
        )
        if prep.returncode != 0:
            tail = docker("exec", name, "tail", "-30", "/tmp/harvest-build.log",
                          check=False).stdout
            raise RuntimeError(f"harvest prep failed (git apply or build):\n{tail.strip()}")
        docker("cp", str(test_file),
               f"{name}:{adapter.workdir()}/{adapter.feature_test_dir()}/{test_file.name}")
        p = docker(
            "exec", name, "bash", "-c",
            f"cd {adapter.workdir()} && {' '.join(adapter.test_cmd('/tmp/results.json'))} >/dev/null 2>&1; cat /tmp/results.json",
            check=False,
        )
        marker = p.stdout.find('{"numTotalTestSuites"')
        if marker < 0:
            raise RuntimeError("harvest run produced no results JSON")
        raw = json.loads(p.stdout[marker:])
        (work / "harvest-results.json").write_text(json.dumps(raw))
        results = adapter.parse_results(raw)
        ids = sorted({r.id for r in results if r.file.endswith(test_file.name)})
        if not ids:
            raise RuntimeError(f"no test IDs harvested for {test_file.name}")
        return ids
    finally:
        docker("rm", "-f", name, check=False)


def _verifier_detail(out_dir: Path, key: str, stdout_tail: int = 0) -> str:
    """Extract failure context from the newest verifier summary under a
    harbor out dir: the fail_to_pass ids in `key` ('passed' or 'failed')
    plus, optionally, a tail of the vitest stdout for error text."""
    summaries = sorted(out_dir.rglob("verifier/summary.json"))
    if not summaries:
        return ""
    try:
        data = json.loads(summaries[-1].read_text())
    except json.JSONDecodeError:
        return ""
    ids = (data.get("fail_to_pass") or {}).get(key) or []
    parts = []
    if ids:
        label = "passed without the fix" if key == "passed" else "still failing"
        parts.append(f"fail_to_pass tests {label}:\n" + "\n".join(f"- {i}" for i in ids))
    if stdout_tail:
        results_files = sorted(out_dir.rglob("verifier/results.json"))
        if results_files:
            try:
                raw = json.loads(results_files[-1].read_text())
                msgs = []
                for suite in raw.get("testResults", []):
                    for a in suite.get("assertionResults", []):
                        if a.get("status") == "failed":
                            fm = (a.get("failureMessages") or [""])[0]
                            msgs.append(f"### {a.get('title')}\n{fm[:800]}")
                if msgs:
                    parts.append("failure messages:\n" + "\n\n".join(msgs[:6]))
            except json.JSONDecodeError:
                pass
    return "\n\n".join(parts)


def _split_patch_hunks(patch: Path, work: Path) -> Path | None:
    """Emit a patch containing roughly the first half of the original
    per-file diffs. Splitting at `@@ ` boundaries is wrong — a hunk slice
    trailing into the next file's `diff --git` header produces a corrupt
    patch. Whole file-diffs always apply cleanly. Returns None when the
    patch has <2 file diffs to split."""
    text = patch.read_text()
    parts = re.split(r"(?=^diff --git )", text, flags=re.MULTILINE)
    header = [p for p in parts if not p.startswith("diff --git")]
    files = [p for p in parts if p.startswith("diff --git")]
    if len(files) < 2:
        return None
    half = files[: max(1, len(files) // 2)]
    out = work / "partial.patch"
    out.write_text("".join(header + half))
    return out


def _partial_check(
    ctx: RunCtx, adapter: RepoAdapter, task_dir: Path, patch: Path, work: Path
) -> float | None:
    """Apply ~half the patch hunks inside the env image; score with the
    task's own reward logic. Expected strictly in [0, 1)."""
    partial = _split_patch_hunks(patch, work)
    if partial is None:
        ctx.log("S7", "patch has <2 hunks; partial check skipped")
        return None
    image = image_tag(adapter)
    name = f"panini-partial-{int(time.time())}"
    docker("run", "-d", "--name", name, image, "sleep", "600")
    try:
        docker("cp", str(partial), f"{name}:/tmp/partial.patch")
        docker("cp", str(task_dir / "tests" / "feature"), f"{name}:/tmp/feature")
        prep = docker(
            "exec", name, "bash", "-c",
            f"cd {adapter.workdir()} && git apply /tmp/partial.patch "
            f"&& {' '.join(adapter.build_cmd())} >/dev/null 2>&1 "
            f"&& cp /tmp/feature/*.test.ts {adapter.feature_test_dir()}/",
            check=False,
        )
        if prep.returncode != 0:
            ctx.log("S7", "partial patch does not compile — check skipped")
            return None
        p = docker(
            "exec", name, "bash", "-c",
            f"cd {adapter.workdir()} && {' '.join(adapter.test_cmd('/tmp/results.json'))} >/dev/null 2>&1; cat /tmp/results.json",
            check=False,
        )
        marker = p.stdout.find('{"numTotalTestSuites"')
        if marker < 0:
            return None
        raw = json.loads(p.stdout[marker:])
        results = adapter.parse_results(raw)
        status = {r.id: r.status for r in results}
        ftp = json.loads((task_dir / "tests" / "fail_to_pass.json").read_text())
        ptp = json.loads((task_dir / "tests" / "pass_to_pass.json").read_text())
        if any(status.get(i) != "passed" for i in ptp):
            return 0.0
        return sum(status.get(i) == "passed" for i in ftp) / len(ftp)
    finally:
        docker("rm", "-f", name, check=False)


def run(
    ctx: RunCtx,
    adapter: RepoAdapter,
    cfg: Config,
    llm: LLMClient,
    candidate: dict[str, Any],
    instruction: Path,
    patch: Path,
    test_file: Path,
    checkout: Path,
    implement_fn=None,
    testgen_fn=None,
) -> Verdict:
    """Full S7 matrix + bounded repair loop. Returns the verdict."""
    from . import implement as implement_stage
    from . import testgen as testgen_stage

    implement_fn = implement_fn or implement_stage.run
    testgen_fn = testgen_fn or testgen_stage.run

    task_id = candidate["id"]
    th = cfg.thresholds
    lint_ignore = cfg.harbor.get("lint_ignore_rules", [])
    stage = ctx.stage_dir(f"validate-{task_id}")
    verdict = Verdict(task_id=task_id, passed=False)

    for round_no in range(1 + th.repair_rounds_max):
        tag = f"r{round_no}"
        ctx.log("S7", f"{task_id}: validation round {round_no}")

        # --- harvest fail_to_pass ids and assemble the package -------------
        ftp = _harvest_ftp(ctx, adapter, patch, test_file, stage / tag)
        (stage / f"fail_to_pass.{tag}.json").write_text(json.dumps(ftp, indent=2))
        task_dir = stage / "task"
        shutil.rmtree(task_dir, ignore_errors=True)
        assemble_task(
            adapter, cfg, candidate, instruction, patch, test_file,
            Path(ctx.state["pass_to_pass_path"]), ftp, task_dir,
        )
        verdict.task_dir = task_dir

        # --- lint ----------------------------------------------------------
        rc, out = harbor_runner.lint(task_dir, lint_ignore)
        (stage / f"lint.{tag}.txt").write_text(out)
        verdict.lint_rc, verdict.lint_output = rc, out
        if rc != 0:
            verdict.failure_reason = f"harbor lint failed: {out[:500]}"
            break

        # --- nop -----------------------------------------------------------
        nop = harbor_runner.run(task_dir, "nop", stage / "nop" / tag)
        verdict.nop_reward = nop.reward
        if nop.reward != th.nop_required:
            verdict.failure_reason = f"nop reward {nop.reward} != {th.nop_required}"
            ctx.log("S7", f"{task_id}: nop={nop.reward} — test not fail-to-pass")
            if round_no >= th.repair_rounds_max:
                break  # last round: a repair here would never be validated
            detail = _verifier_detail(nop.out_dir, "passed", stdout_tail=20)
            test_file = testgen_fn(
                ctx, adapter, llm, candidate, instruction, checkout,
                repair=True, repair_context=detail,
            )
            verdict.repair_rounds += 1
            continue

        # --- oracle x N ----------------------------------------------------
        verdict.oracle_rewards = []
        flaky = False
        r = None
        for i in range(th.oracle_runs):
            r = harbor_runner.run(task_dir, "oracle", stage / "oracle" / f"{tag}-{i}")
            verdict.oracle_rewards.append(r.reward if r.reward is not None else -1.0)
            if r.reward != th.oracle_required:
                flaky = True
                break
        if flaky:
            verdict.failure_reason = (
                f"oracle rewards {verdict.oracle_rewards} != {th.oracle_required}"
            )
            ctx.log("S7", f"{task_id}: oracle failed — repairing via implementer")
            if round_no >= th.repair_rounds_max:
                break
            detail = _verifier_detail(r.out_dir, "failed", stdout_tail=40) if r else ""
            patch = implement_fn(
                ctx, adapter, llm, candidate, instruction, checkout,
                repair=True, repair_context=detail,
            )
            verdict.repair_rounds += 1
            continue

        # --- partial -------------------------------------------------------
        verdict.partial_reward = _partial_check(
            ctx, adapter, task_dir, patch, stage / tag
        )
        if verdict.partial_reward is not None and verdict.partial_reward >= 1.0:
            verdict.failure_reason = "partial patch scored 1.0 — grading does not discriminate"
            if round_no >= th.repair_rounds_max:
                break
            detail = (
                "A partial solution containing only about half of the reference "
                "patch's file changes scored a perfect 1.0 — the tests do not "
                "discriminate between a complete and an incomplete implementation. "
                "Rewrite the tests so they also cover behaviour that only the full "
                "implementation satisfies (deeper edge cases, interactions between "
                "the changed areas, error-path coverage)."
            )
            test_file = testgen_fn(
                ctx, adapter, llm, candidate, instruction, checkout,
                repair=True, repair_context=detail,
            )
            verdict.repair_rounds += 1
            continue

        verdict.passed = True
        verdict.failure_reason = None
        ctx.write_stage(f"validate-{task_id}", verdict.as_dict())
        return verdict

    ctx.write_stage(f"validate-{task_id}", verdict.as_dict())
    return verdict
