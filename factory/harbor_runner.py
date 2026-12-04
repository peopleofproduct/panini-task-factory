"""Harbor runner — wraps `harbor run` / `harbor lint` / `harbor check`.

Assumes the harbor CLI is on PATH (pip install harbor==0.25.*) and Docker is
running. All outputs are captured to the run directory for the evidence trail.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class HarborRunResult:
    reward: float | None
    exit_code: int
    out_dir: Path
    trials: list[dict]
    # why the reward is null: trial exception_info + harbor output tail.
    # None when a reward was produced.
    error_hint: str | None = None


def _harbor() -> str:
    import shutil
    from .config import REPO_ROOT

    venv = REPO_ROOT / ".venv" / "bin" / "harbor"
    return str(venv) if venv.exists() else (shutil.which("harbor") or "harbor")


def lint(task_dir: Path, ignore_rules: list[str] | None = None) -> tuple[int, str]:
    cmd = [_harbor(), "lint", str(task_dir)]
    for r in ignore_rules or []:
        cmd += ["--ignore", r]
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr).strip()


def check(task_dir: Path) -> tuple[int, str]:
    p = subprocess.run(
        [_harbor(), "check", str(task_dir)], capture_output=True, text=True
    )
    return p.returncode, (p.stdout + p.stderr).strip()


def run(task_dir: Path, agent: str, out_dir: Path, k: int = 1) -> HarborRunResult:
    """harbor run -p <task> -a <agent> -k <k> -o <out> --no-delete -y"""
    p = subprocess.run(
        [_harbor(), "run", "-p", str(task_dir), "-a", agent, "-k", str(k),
         "-o", str(out_dir), "--no-delete", "-y"],
        capture_output=True, text=True, timeout=3600,
    )
    rewards: list[float] = []
    trials: list[dict] = []
    trial_errors: list[str] = []
    if out_dir.exists():
        # Per-trial results: <out>/<ts>/<task>__<id>/result.json with
        # verifier_result.rewards.reward. Job-level result.json has "stats".
        # A crashed earlier invocation can leave stale job dirs in out_dir —
        # only the newest job dir belongs to THIS call, else its rewards mix
        # with leftovers and disagree (observed: kill -9 mid-run orphaned a
        # harbor subprocess whose late trial polluted the resumed scan).
        job_dirs = sorted(
            d for d in out_dir.iterdir()
            if d.is_dir() and d.name[:2] == "20"
        )
        scan_root = job_dirs[-1] if job_dirs else out_dir
        for result in sorted(scan_root.rglob("result.json")):
            try:
                data = json.loads(result.read_text())
            except json.JSONDecodeError:
                continue
            # Trials that die before verification (agent crashes, env setup
            # failures) have exception_info and no verifier_result — collect
            # them independently or the error is invisible to callers.
            ei = data.get("exception_info")
            if isinstance(ei, dict) and ei.get("exception_type"):
                msg = (ei.get("exception_message") or "").strip().splitlines()
                trial_errors.append(
                    f"{data.get('trial_name', result.parent.name)}: "
                    f"{ei['exception_type']}: {msg[0][:400] if msg else ''}"
                )
            vr = data.get("verifier_result")
            if not isinstance(vr, dict):
                continue
            trials.append(data)
            r = (vr.get("rewards") or {}).get("reward")
            if isinstance(r, (int, float)):
                rewards.append(float(r))
        if not rewards:
            for reward_file in out_dir.rglob("reward.txt"):
                try:
                    rewards.append(float(reward_file.read_text().strip()))
                except ValueError:
                    pass
    reward = rewards[0] if len(set(rewards)) == 1 else None
    error_hint = (
        _error_hint(p, trial_errors, rewards) if reward is None else None
    )
    return HarborRunResult(
        reward=reward,
        exit_code=p.returncode,
        out_dir=out_dir,
        trials=trials,
        error_hint=error_hint,
    )


def _error_hint(
    p: subprocess.CompletedProcess,
    trial_errors: list[str],
    rewards: list[float],
) -> str | None:
    """Best-effort explanation for a null reward — trial exceptions first,
    then harbor's own stderr/stdout tail."""
    parts: list[str] = []
    if len(set(rewards)) > 1:
        parts.append(f"trial rewards disagree: {rewards}")
    parts.extend(trial_errors)
    tail = "\n".join((p.stdout + p.stderr).strip().splitlines()[-15:]).strip()
    if tail:
        parts.append(f"harbor output (tail):\n{tail}")
    return "\n".join(parts) or None
