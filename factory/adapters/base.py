"""Repo adapter contract — the ONLY place repo-specific knowledge lives.

Everything else in the pipeline (ideation, novelty, spec, implementation,
validation, reward, mutation, packaging) operates on this interface and is
repo-agnostic. See docs/ARCHITECTURE.md §5.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class TestResult:
    """One canonical test ID -> status mapping."""

    id: str
    status: str  # "passed" | "failed" | "skipped" | "pending" | ...
    file: str
    mode: str  # "runtime" | "typecheck"


class RepoAdapter(Protocol):
    """Contract every target repository must satisfy."""

    repo_url: str
    base_commit: str
    base_tag: str
    upstream_branch: str

    def docker_image(self) -> str:
        """Pinned base image for the task environment."""
        ...

    def install_cmd(self) -> list[str]:
        ...

    def build_cmd(self) -> list[str]:
        ...

    def test_cmd(self, results_path: str) -> list[str]:
        """Command that runs the full suite writing JSON results."""
        ...

    def feature_test_dir(self) -> str:
        """Repo-relative dir feature tests get copied into at verify time."""
        ...

    def workdir(self) -> str:
        """Repo root inside the container."""
        ...

    def parse_results(self, raw: dict) -> list[TestResult]:
        """Map the test runner's JSON output to canonical TestResult rows."""
        ...

    def api_surface_files(self) -> list[str]:
        """Files whose exports define the public API (for ideation grounding)."""
        ...
