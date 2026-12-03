"""Minimal {{placeholder}} rendering for task templates."""

from __future__ import annotations

import re
from pathlib import Path

from .adapters import RepoAdapter
from .config import Config

_TEMPLATES = Path(__file__).resolve().parent / "templates"
_SLOT = re.compile(r"\{\{(\w+)\}\}")


def render(text: str, **slots: str) -> str:
    return _SLOT.sub(lambda m: slots.get(m.group(1), m.group(0)), text)


def render_file(src: Path, dest: Path, **slots: str) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(render(src.read_text(), **slots))
    return dest


def adapter_slots(adapter: RepoAdapter, cfg: Config) -> dict[str, str]:
    """Slots every adapter-providing template shares."""
    return {
        "repo_url": adapter.repo_url,
        "repo_name": adapter.repo_url.rstrip("/").split("/")[-2] + "/"
        + adapter.repo_url.rstrip("/").split("/")[-1],
        "base_commit": adapter.base_commit,
        "base_tag": adapter.base_tag,
        "node_image": adapter.docker_image(),
        "pnpm_version": cfg.env.pnpm_version,
        "workdir": adapter.workdir(),
        "feature_test_dir": adapter.feature_test_dir(),
        "install_cmd": " ".join(adapter.install_cmd()),
        "build_cmd": " ".join(adapter.build_cmd()),
        "test_cmd": " ".join(adapter.test_cmd("/logs/verifier/results.json")),
    }


def render_environment(adapter: RepoAdapter, cfg: Config, out_dir: Path) -> Path:
    """Render environment/Dockerfile for a task package."""
    slots = adapter_slots(adapter, cfg)
    return render_file(
        _TEMPLATES / "environment" / "Dockerfile",
        out_dir / "environment" / "Dockerfile",
        **slots,
    )


def render_tests(adapter: RepoAdapter, cfg: Config, out_dir: Path) -> Path:
    """Render tests/test.sh (+ copy compute_reward.mjs)."""
    slots = adapter_slots(adapter, cfg)
    test_sh = render_file(
        _TEMPLATES / "tests" / "test.sh",
        out_dir / "tests" / "test.sh",
        **slots,
    )
    test_sh.chmod(0o755)
    dest = out_dir / "tests" / "compute_reward.mjs"
    dest.write_text((_TEMPLATES / "tests" / "compute_reward.mjs").read_text())
    return test_sh


def render_task_toml(
    adapter: RepoAdapter, cfg: Config, out_dir: Path,
    *, task_id: str, axis: str, title: str, generator_version: str,
) -> Path:
    slots = adapter_slots(adapter, cfg)
    return render_file(
        _TEMPLATES / "task.toml",
        out_dir / "task.toml",
        **{**slots, "task_id": task_id, "axis": axis, "title": title,
           "generator_version": generator_version},
    )


def render_solve_sh(adapter: RepoAdapter, cfg: Config, out_dir: Path) -> Path:
    slots = adapter_slots(adapter, cfg)
    p = render_file(
        _TEMPLATES / "solution" / "solve.sh",
        out_dir / "solution" / "solve.sh",
        **slots,
    )
    p.chmod(0o755)
    return p
