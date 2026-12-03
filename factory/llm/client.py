"""Thin LLM wrapper. Backends:

- "claude-cli": headless `claude -p` subprocess (Claude Code).
- "anthropic-api": the anthropic Python SDK (needs ANTHROPIC_API_KEY).

Every call is logged verbatim to runs/<run-id>/llm/ — the run record is the
audit trail proving what each agent could see (ADR-006 information barrier).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..config import ModelConfig
from .log import log_call


class LLMUnavailable(RuntimeError):
    pass


@dataclass
class LLMResponse:
    text: str
    model: str
    backend: str
    raw: dict[str, Any] | None = None


class LLMClient:
    def __init__(self, cfg: ModelConfig, run_dir: Path):
        self.cfg = cfg
        self.run_dir = run_dir

    def check_available(self) -> None:
        """Fail fast with a clear message if the configured backend is missing."""
        if self.cfg.backend == "claude-cli":
            if not shutil.which(self.cfg.claude_bin):
                raise LLMUnavailable(
                    f"backend 'claude-cli' selected but `{self.cfg.claude_bin}` is not on PATH. "
                    "Install Claude Code or set models.backend: anthropic-api with ANTHROPIC_API_KEY."
                )
        elif self.cfg.backend == "anthropic-api":
            if not os.environ.get("ANTHROPIC_API_KEY"):
                raise LLMUnavailable(
                    "backend 'anthropic-api' selected but ANTHROPIC_API_KEY is not set."
                )
            try:
                import anthropic  # noqa: F401
            except ImportError as e:
                raise LLMUnavailable(
                    "anthropic SDK not installed — `pip install anthropic` or "
                    "`pip install -e .[llm]`"
                ) from e
        else:
            raise LLMUnavailable(f"unknown models.backend: {self.cfg.backend!r}")

    def chat(
        self,
        stage: str,
        prompt: str,
        model: str | None = None,
        system: str | None = None,
        cwd: Path | None = None,
        max_tokens: int = 8192,
    ) -> LLMResponse:
        model = model or getattr(self.cfg, "ideate")
        record: dict[str, Any] = {
            "model": model,
            "backend": self.cfg.backend,
            "cwd": str(cwd) if cwd else None,
            "system": system,
            "prompt": prompt,
        }
        if self.cfg.backend == "claude-cli":
            resp = self._chat_cli(prompt, model, system, cwd)
        else:
            resp = self._chat_api(prompt, model, system, max_tokens)
        record["response"] = resp.text
        record["raw"] = resp.raw
        log_call(self.run_dir, stage, record)
        return resp

    # ---- backends -----------------------------------------------------

    def _chat_cli(
        self, prompt: str, model: str, system: str | None, cwd: Path | None
    ) -> LLMResponse:
        cmd = [
            self.cfg.claude_bin,
            "-p",
            "--model", model,
            "--output-format", "json",
            "--dangerously-skip-permissions",
        ]
        if system:
            cmd += ["--system-prompt", system]
        proc = subprocess.run(
            cmd,
            input=prompt,
            capture_output=True,
            text=True,
            cwd=cwd,
            timeout=1800,
        )
        raw: dict[str, Any] = {"returncode": proc.returncode, "stderr": proc.stderr}
        if proc.returncode != 0:
            raise RuntimeError(f"claude CLI failed (rc={proc.returncode}): {proc.stderr[:2000]}")
        try:
            data = json.loads(proc.stdout)
            raw.update(data if isinstance(data, dict) else {"items": data})
            text = data.get("result", proc.stdout) if isinstance(data, dict) else proc.stdout
        except json.JSONDecodeError:
            text = proc.stdout
        return LLMResponse(text=text, model=model, backend="claude-cli", raw=raw)

    def _chat_api(
        self, prompt: str, model: str, system: str | None, max_tokens: int
    ) -> LLMResponse:
        import anthropic

        client = anthropic.Anthropic()
        kwargs: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            kwargs["system"] = system
        msg = client.messages.create(**kwargs)
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        return LLMResponse(
            text=text, model=model, backend="anthropic-api",
            raw={"stop_reason": msg.stop_reason, "usage": msg.usage.model_dump() if msg.usage else None},
        )
