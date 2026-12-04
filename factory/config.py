"""Configuration loading for the factory."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

FACTORY_DIR = Path(__file__).resolve().parent
REPO_ROOT = FACTORY_DIR.parent
DEFAULT_CONFIG_PATH = FACTORY_DIR / "config.yaml"


@dataclass(frozen=True)
class RepoConfig:
    name: str
    url: str
    base_commit: str
    base_tag: str
    upstream_branch: str
    upstream_url: str


@dataclass(frozen=True)
class EnvConfig:
    node_image: str
    node_version: str
    pnpm_version: str


@dataclass(frozen=True)
class ModelConfig:
    backend: str  # "claude-cli" | "anthropic-api" | "mock"
    claude_bin: str
    ideate: str
    implement: str
    testgen: str
    judge: str
    spec: str = "claude-haiku-5-5"
    spec_review: str = "claude-haiku-5-5"
    repair: str = "claude-sonnet-5-5"
    harbor_check: str = "claude-haiku-5-5"


@dataclass(frozen=True)
class Thresholds:
    oracle_runs: int
    oracle_required: float
    nop_required: float
    mutation_target: float
    mutation_floor: float
    spec_similarity_max: float
    repair_rounds_max: int


@dataclass(frozen=True)
class Config:
    repo: RepoConfig
    env: EnvConfig
    models: ModelConfig
    pipeline: dict[str, Any]
    thresholds: Thresholds
    harbor: dict[str, Any] = field(default_factory=dict)
    pricing: dict[str, dict[str, Any]] = field(default_factory=dict)
    mock: dict[str, Any] = field(default_factory=dict)


def load_config(path: Path | None = None) -> Config:
    path = path or Path(os.environ.get("FACTORY_CONFIG", DEFAULT_CONFIG_PATH))
    raw: dict[str, Any] = yaml.safe_load(path.read_text())
    return Config(
        repo=RepoConfig(**raw["repo"]),
        env=EnvConfig(**raw["env"]),
        models=ModelConfig(**raw["models"]),
        pipeline=raw.get("pipeline", {}),
        thresholds=Thresholds(**raw["thresholds"]),
        harbor=raw.get("harbor", {}),
        pricing=raw.get("pricing", {}),
        mock=raw.get("mock", {}),
    )
