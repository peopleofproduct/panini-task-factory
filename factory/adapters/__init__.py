"""Repo adapters — the single boundary for repo-specific knowledge."""

from .base import RepoAdapter, TestResult
from .zod import ZodAdapter

ADAPTERS = {
    "zod": ZodAdapter,
}

__all__ = ["RepoAdapter", "TestResult", "ZodAdapter", "ADAPTERS"]
