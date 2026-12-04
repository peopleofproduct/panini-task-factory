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


class LLMBudgetExceeded(RuntimeError):
    pass


@dataclass
class LLMResponse:
    text: str
    model: str
    backend: str
    raw: dict[str, Any] | None = None


class LLMClient:
    def __init__(self, cfg: ModelConfig, run_dir: Path, token_budget: int = 0):
        self.cfg = cfg
        self.run_dir = run_dir
        self.token_budget = token_budget  # total-token cap for the run; 0 = no cap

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
        self._check_budget(stage)
        if self.cfg.backend == "claude-cli":
            resp = self._chat_cli(prompt, model, system, cwd)
        else:
            resp = self._chat_api(prompt, model, system, max_tokens)
        record["response"] = resp.text
        record["raw"] = resp.raw
        record["usage"] = self._extract_usage(resp)
        self._accumulate(stage, record["usage"])
        log_call(self.run_dir, stage, record)
        return resp

    # ---- token accounting ---------------------------------------------

    @staticmethod
    def _extract_usage(resp: LLMResponse) -> dict[str, Any]:
        """Normalize usage from either backend to a common shape."""
        raw = resp.raw or {}
        u = raw.get("usage") or {}
        inp = int(u.get("input_tokens") or 0)
        out = int(u.get("output_tokens") or 0)
        cost = raw.get("total_cost_usd")
        if cost is None:
            cost = u.get("cost_usd")
        return {
            "input_tokens": inp,
            "output_tokens": out,
            "total_tokens": inp + out,
            "cost_usd": cost,
        }

    def _usage_path(self) -> Path:
        return self.run_dir / "llm" / "usage.json"

    def _accumulate(self, stage: str, usage: dict[str, Any]) -> dict[str, Any]:
        """Append usage to run_dir/llm/usage.json (per-stage + total)."""
        path = self._usage_path()
        data: dict[str, Any] = (
            json.loads(path.read_text())
            if path.exists()
            else {"stages": {}, "total": {"input_tokens": 0, "output_tokens": 0,
                                        "total_tokens": 0, "cost_usd": 0.0, "calls": 0}}
        )
        s = data["stages"].setdefault(
            stage, {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0,
                    "cost_usd": 0.0, "calls": 0}
        )
        for bucket in (s, data["total"]):
            for k in ("input_tokens", "output_tokens", "total_tokens"):
                bucket[k] += usage[k]
            bucket["cost_usd"] = round(bucket["cost_usd"] + (usage["cost_usd"] or 0.0), 6)
            bucket["calls"] += 1
        path.write_text(json.dumps(data, indent=2) + "\n")
        return data["total"]

    def _check_budget(self, stage: str) -> None:
        if not self.token_budget:
            return
        path = self._usage_path()
        if not path.exists():
            return
        total = json.loads(path.read_text()).get("total", {})
        spent = int(total.get("total_tokens") or 0)
        if spent >= self.token_budget:
            raise LLMBudgetExceeded(
                f"token budget exhausted before {stage} call: "
                f"{spent}/{self.token_budget} tokens used — see {path}"
            )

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
