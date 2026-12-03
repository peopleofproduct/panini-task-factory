"""Host-side repo checkout management.

Authoring agents (S6a implementer, S6b test-writer) work against a shallow
local clone — the LLM environment needs no Node toolchain; all verification
happens inside Docker via Harbor.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from .adapters import RepoAdapter


def _git(*args: str, cwd: Path | None = None) -> str:
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {p.stderr.strip()}")
    return p.stdout


def checkout_at_base(adapter: RepoAdapter, dest: Path) -> Path:
    """Clone the repo at base_commit into dest; assert HEAD matches."""
    if (dest / ".git").exists():
        return dest
    _git("clone", "--filter=blob:none", adapter.repo_url, str(dest))
    _git("checkout", adapter.base_commit, cwd=dest)
    head = _git("rev-parse", "HEAD", cwd=dest).strip()
    assert head == adapter.base_commit, f"checkout drifted: {head} != {adapter.base_commit}"
    return dest


def diff_patch(repo: Path, out: Path) -> Path:
    """Write current uncommitted+staged changes in repo to out as a patch."""
    _git("add", "-A", cwd=repo)
    patch = _git("diff", "--cached", "--binary", cwd=repo)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(patch)
    return out


def apply_patch(repo: Path, patch: Path) -> None:
    _git("apply", str(patch), cwd=repo)


def reset_repo(repo: Path) -> None:
    _git("reset", "--hard", "HEAD", cwd=repo)
    _git("clean", "-fd", cwd=repo)


def upstream_clone(adapter: RepoAdapter, dest: Path) -> Path:
    """Shallow clone of upstream main for the novelty gate."""
    if (dest / ".git").exists():
        _git("fetch", "origin", adapter.upstream_branch, cwd=dest)
        _git("checkout", f"origin/{adapter.upstream_branch}", cwd=dest)
        return dest
    _git(
        "clone", "--depth=1", "--branch", adapter.upstream_branch,
        adapter.repo_url, str(dest),
    )
    return dest
