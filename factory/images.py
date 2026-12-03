"""Environment image management for the factory pipeline."""

from __future__ import annotations

import subprocess
from pathlib import Path

from .adapters import RepoAdapter
from .config import Config
from .render import render_environment
from .runctx import RunCtx


def docker(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    p = subprocess.run(["docker", *args], capture_output=True, text=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"docker {' '.join(args)} failed:\n{p.stdout}\n{p.stderr}")
    return p


def image_tag(adapter: RepoAdapter) -> str:
    return f"panini-factory-env:{adapter.repo_url.rstrip('/').split('/')[-1]}-{adapter.base_commit[:8]}"


def ensure_env_image(
    ctx: RunCtx, adapter: RepoAdapter, cfg: Config, rebuild: bool = False
) -> str:
    """Render the environment Dockerfile and build the task env image once."""
    tag = image_tag(adapter)
    existing = docker("images", "-q", tag, check=False).stdout.strip()
    if existing and not rebuild:
        ctx.log("S1", f"env image {tag} already built ({existing[:12]})")
        return tag
    env_root = ctx.stage_dir("profile") / "image"
    env_dir = env_root / "environment"
    dockerfile = render_environment(adapter, cfg, env_root)
    ctx.log("S1", f"building env image {tag} from {dockerfile}")
    p = docker("build", "-t", tag, str(env_dir), check=False)
    (env_root / "build.log").write_text(p.stdout + p.stderr)
    if p.returncode != 0:
        raise RuntimeError(f"env image build failed; see {env_root}/build.log")
    return tag
