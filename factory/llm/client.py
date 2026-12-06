"""Thin LLM wrapper. Backends:

- "claude-cli": headless `claude -p` subprocess (Claude Code agent).
- "anthropic-api": the anthropic Python SDK (needs ANTHROPIC_API_KEY).
- "mock": replay canned responses from fixtures/llm/ — zero cost, offline.

Cross-cutting controls (all enforced before/after every call):

- PANINI_OFFLINE=1           real backends raise immediately
- response cache           runs/_llm-cache/<sha>.json — same request => $0
- structured outputs       chat_json validates against a schema, ONE repair
                           re-ask on invalid output, then LLMOutputInvalid
- retry policy             429/5xx/timeout => <=3 attempts, exponential
                           backoff honouring retry-after; attempts counted
                           in cost
- budgets                  run_budget_usd + per_candidate_budget_usd checked
                           against worst-case projection BEFORE each call;
                           token_budget kept as a secondary hard stop
- cost                     $ computed from usage x config price table; every
                           call prints a live cost line and accumulates into
                           runs/<id>/llm/usage.json

Every call is also logged verbatim to runs/<run-id>/llm/ (ADR-006 audit).
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from ..config import ModelConfig, REPO_ROOT
from . import cost as cost_mod
from . import errors
from .log import log_call
from .schema import validate as schema_validate

CACHE_DIR = REPO_ROOT / "runs" / "_llm-cache"
_MAX_HTTP_ATTEMPTS = 3          # 429/5xx/timeout retries (A3)
_REPAIR_REASKS = 1              # structured-output repair re-asks (A3)
_BACKOFF_BASE_SEC = 1.0
# stages whose response has side effects a cache hit cannot reproduce
# (agent edits files in the checkout). Mock responses are reapplied by the
# stage itself, so the bypass only applies to real backends.
_SIDE_EFFECT_STAGES = {"implement"}


@dataclass
class LLMResponse:
    text: str
    model: str
    backend: str
    raw: dict[str, Any] | None = None


# keep old import names working
LLMUnavailable = errors.LLMUnavailable
LLMBudgetExceeded = errors.LLMBudgetExceeded


def _offline() -> bool:
    return os.environ.get("PANINI_OFFLINE") == "1"


class LLMClient:
    def __init__(
        self,
        cfg: ModelConfig,
        run_dir: Path,
        *,
        pricing: dict[str, dict[str, Any]] | None = None,
        run_budget_usd: float = 0.0,
        per_candidate_budget_usd: float = 0.0,
        token_budget: int = 0,
        max_tokens_per_stage: dict[str, int] | None = None,
        use_cache: bool = True,
        logger: Callable[[str, str], None] | None = None,
        mock_fixtures: Path | None = None,
    ):
        self.cfg = cfg
        self.run_dir = run_dir
        self.backend = os.environ.get("PANINI_LLM_BACKEND") or cfg.backend
        if (
            self.backend == "claude-cli"
            and not shutil.which(cfg.claude_bin)
            and os.environ.get("ANTHROPIC_API_KEY")
        ):
            # judges paste a key into .env — don't make them also edit config
            self.backend = "anthropic-api"
        self.pricing = pricing or {}
        self.run_budget_usd = float(run_budget_usd or 0)
        self.per_candidate_budget_usd = float(per_candidate_budget_usd or 0)
        self.token_budget = token_budget
        self.max_tokens_per_stage = max_tokens_per_stage or {}
        self.use_cache = use_cache
        self._log = logger
        self._mock = None
        if self.backend == "mock":
            from .mock import MockBackend
            self._mock = MockBackend(mock_fixtures)

    # ------------------------------------------------------------------
    # availability / offline

    def check_available(self) -> None:
        """Fail fast with a clear message if the configured backend is missing."""
        if self.backend == "mock":
            return
        if _offline():
            raise errors.LLMOfflineBlocked(
                f"PANINI_OFFLINE=1 — real backend {self.backend!r} blocked"
            )
        if self.backend == "claude-cli":
            if not shutil.which(self.cfg.claude_bin):
                raise LLMUnavailable(
                    f"backend 'claude-cli' selected but `{self.cfg.claude_bin}` is not on PATH. "
                    "Install Claude Code or set models.backend: anthropic-api with ANTHROPIC_API_KEY."
                )
        elif self.backend == "anthropic-api":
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
            raise LLMUnavailable(f"unknown models.backend: {self.backend!r}")

    # ------------------------------------------------------------------
    # public calls

    def stage_max_tokens(self, stage: str) -> int:
        return int(self.max_tokens_per_stage.get(stage, 8192))

    def chat(
        self,
        stage: str,
        prompt: str,
        model: str | None = None,
        system: str | None = None,
        cwd: Path | None = None,
        max_tokens: int | None = None,
        candidate: str | None = None,
        max_turns: int | None = None,
        allowed_tools: str | None = None,
        timeout_sec: int = 1800,
    ) -> LLMResponse:
        model = model or getattr(self.cfg, "ideate", self.cfg.implement)
        max_tokens = max_tokens or self.stage_max_tokens(stage)
        record: dict[str, Any] = {
            "model": model, "backend": self.backend,
            "cwd": str(cwd) if cwd else None,
            "system": system, "prompt": prompt,
            "candidate": candidate,
        }
        self._budget_gate(stage, model, prompt, system, max_tokens, candidate)

        key = self._cache_key(model, max_tokens, system, prompt)
        fault_armed = bool(
            os.environ.get(f"PANINI_FAULT_{stage.upper().replace('-', '_')}")
        )
        cacheable = self.use_cache and not fault_armed and (
            self.backend == "mock" or stage not in _SIDE_EFFECT_STAGES
        )
        if cacheable:
            hit = self._cache_get(key)
            if hit is not None:
                record["response"] = hit["text"]
                record["cache_hit"] = True
                record["usage"] = hit["usage"]
                log_call(self.run_dir, stage, record)
                self._accumulate(stage, candidate, hit["usage"], cached=True)
                self._cost_line(stage, model, hit["usage"], 0.0, cached=True)
                return LLMResponse(
                    text=hit["text"], model=model,
                    backend=self.backend, raw=hit.get("raw"),
                )

        resp = self._call_with_retries(
            stage, prompt, model, system, cwd, max_tokens,
            max_turns, allowed_tools, timeout_sec, candidate,
        )
        usage = self._extract_usage(resp)
        record["response"] = resp.text
        record["raw"] = resp.raw
        record["usage"] = usage
        log_call(self.run_dir, stage, record)
        dollars = self._accumulate(stage, candidate, usage, model)
        self._cost_line(stage, model, usage, dollars)
        if cacheable:
            self._cache_put(key, resp, usage)
        return resp

    def chat_json(
        self,
        stage: str,
        prompt: str,
        schema: dict[str, Any],
        model: str | None = None,
        system: str | None = None,
        candidate: str | None = None,
    ) -> Any:
        """Structured call: request JSON, validate against schema, ONE repair
        re-ask on invalid output, then raise LLMOutputInvalid."""
        json_prompt = (
            prompt
            + "\n\nOutput ONLY a JSON value matching this JSON schema:\n"
            + json.dumps(schema, indent=2)
        )
        resp = self.chat(stage, json_prompt, model=model, system=system,
                         candidate=candidate)
        value, errs = _parse_and_validate(resp.text, schema)
        if not errs:
            return value
        # exactly one repair re-ask carrying the validation error (A3)
        repair_prompt = (
            json_prompt
            + "\n\nYour previous output failed validation:\n"
            + "\n".join(errs[:10])
            + "\nOutput corrected JSON only."
        )
        resp = self.chat(stage, repair_prompt, model=model, system=system,
                         candidate=candidate)
        value, errs = _parse_and_validate(resp.text, schema)
        if not errs:
            return value
        raise errors.LLMOutputInvalid(
            f"{stage}: invalid structured output after 1 repair re-ask: {errs[:5]}"
        )

    # ------------------------------------------------------------------
    # offline guard / budgets

    def _check_budget_tokens(self, stage: str) -> None:
        if not self.token_budget:
            return
        path = self._usage_path()
        if not path.exists():
            return
        total = json.loads(path.read_text()).get("total", {})
        spent = int(total.get("total_tokens") or 0)
        if spent >= self.token_budget:
            raise errors.LLMBudgetExceeded(
                f"token budget exhausted before {stage} call: "
                f"{spent}/{self.token_budget} tokens used — see {path}"
            )

    def _budget_gate(
        self, stage: str, model: str, prompt: str, system: str | None,
        max_tokens: int, candidate: str | None,
    ) -> None:
        self._check_budget_tokens(stage)
        if not (self.run_budget_usd or self.per_candidate_budget_usd):
            return
        est_in = cost_mod.estimate_tokens((system or "") + prompt)
        worst = cost_mod.projected_cost(model, est_in, max_tokens, self.pricing)
        data = self._usage_data()
        run_spent = float(data["total"].get("cost_usd") or 0)
        if self.run_budget_usd and run_spent + worst > self.run_budget_usd:
            raise errors.LLMBudgetExceeded(
                f"{stage}: projected ${worst:.4f} would exceed run budget "
                f"${self.run_budget_usd:.2f} (spent ${run_spent:.4f})"
            )
        if candidate and self.per_candidate_budget_usd:
            cand_spent = float(
                data["candidates"].get(candidate, {}).get("cost_usd") or 0
            )
            if cand_spent + worst > self.per_candidate_budget_usd:
                raise errors.CandidateBudgetExceeded(
                    f"{candidate}: {stage} projected ${worst:.4f} would exceed "
                    f"per-candidate budget ${self.per_candidate_budget_usd:.2f} "
                    f"(spent ${cand_spent:.4f})",
                    candidate=candidate,
                )

    # ------------------------------------------------------------------
    # transport: dispatch + bounded retry (A3)

    def _call_with_retries(self, stage, prompt, model, system, cwd, max_tokens,
                           max_turns, allowed_tools, timeout_sec,
                           candidate: str | None = None) -> LLMResponse:
        if _offline() and self.backend != "mock":
            raise errors.LLMOfflineBlocked(
                f"PANINI_OFFLINE=1 — real backend {self.backend!r} blocked at dispatch"
            )
        attempt = 0
        while True:
            attempt += 1
            try:
                if self.backend == "mock":
                    resp = self._mock.chat(stage, prompt, model, system, cwd,
                                           max_tokens, candidate=candidate)
                elif self.backend == "claude-cli":
                    resp = self._chat_cli(prompt, model, system, cwd,
                                          max_turns, allowed_tools, timeout_sec)
                elif cwd is not None and allowed_tools:
                    resp = self._chat_api_agentic(
                        prompt, model, system, max_tokens, cwd,
                        max_turns or 25, timeout_sec, stage, candidate)
                else:
                    resp = self._chat_api(prompt, model, system, max_tokens)
                if resp.raw and resp.raw.get("stop_reason") == "max_tokens":
                    resp.raw["truncated"] = True
                return resp
            except errors.LLMRateLimited as e:
                self._count_failed_attempt(stage)
                if attempt >= _MAX_HTTP_ATTEMPTS:
                    raise
                self._backoff(attempt, e.retry_after, f"429 on {stage}")
            except (errors.LLMOverloaded, errors.LLMTimeout) as e:
                self._count_failed_attempt(stage)
                if attempt >= _MAX_HTTP_ATTEMPTS:
                    raise
                self._backoff(attempt, 0.0, f"{e.__class__.__name__} on {stage}")

    def _backoff(self, attempt: int, retry_after: float, what: str) -> None:
        delay = max(retry_after, _BACKOFF_BASE_SEC * (2 ** (attempt - 1)))
        self._emit("cost", f"{what} — retry {attempt}/{_MAX_HTTP_ATTEMPTS} in {delay:.1f}s")
        time.sleep(delay)

    def _count_failed_attempt(self, stage: str) -> None:
        """A failed transport attempt still lands in usage.json (attempts are
        part of the cost record — a real 429/5xx can still bill ingress)."""
        self._accumulate(stage, None, {
            "input_tokens": 0, "output_tokens": 0,
            "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0,
            "failed_attempt": True,
        })

    # ------------------------------------------------------------------
    # response cache (A5)

    @staticmethod
    def _cache_key(model: str, max_tokens: int, system: str | None, prompt: str) -> str:
        return hashlib.sha256(
            json.dumps(
                {"model": model, "max_tokens": max_tokens,
                 "system": system, "prompt": prompt},
                sort_keys=True,
            ).encode()
        ).hexdigest()

    def _cache_get(self, key: str) -> dict | None:
        p = CACHE_DIR / f"{key}.json"
        if p.exists():
            return json.loads(p.read_text())
        return None

    def _cache_put(self, key: str, resp: LLMResponse, usage: dict) -> None:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        (CACHE_DIR / f"{key}.json").write_text(json.dumps({
            "text": resp.text, "usage": usage, "raw": resp.raw,
        }, default=str))

    # ------------------------------------------------------------------
    # usage accounting + cost lines

    @staticmethod
    def _extract_usage(resp: LLMResponse) -> dict[str, Any]:
        raw = resp.raw or {}
        u = raw.get("usage") or {}
        inp = int(u.get("input_tokens") or 0)
        out = int(u.get("output_tokens") or 0)
        return {
            "input_tokens": inp,
            "output_tokens": out,
            "cache_creation_input_tokens": int(
                u.get("cache_creation_input_tokens") or u.get("cache_write_input_tokens") or 0
            ),
            "cache_read_input_tokens": int(u.get("cache_read_input_tokens") or 0),
            "total_tokens": inp + out,
        }

    def _usage_path(self) -> Path:
        return self.run_dir / "llm" / "usage.json"

    def _usage_data(self) -> dict[str, Any]:
        path = self._usage_path()
        if path.exists():
            return json.loads(path.read_text())
        return {"stages": {}, "candidates": {}, "total": _empty_bucket()}

    def _accumulate(self, stage: str, candidate: str | None,
                    usage: dict[str, Any], model: str | None = None,
                    cached: bool = False) -> float:
        """Append usage; compute $ from the price table; return $ of this call."""
        dollars = 0.0 if cached else cost_mod.call_cost(
            model or self.cfg.implement, usage, self.pricing
        )
        path = self._usage_path()
        data = self._usage_data()
        buckets = [data["total"], data["stages"].setdefault(stage, _empty_bucket())]
        if candidate:
            buckets.append(data["candidates"].setdefault(candidate, _empty_bucket()))
        for b in buckets:
            for k in ("input_tokens", "output_tokens", "total_tokens",
                      "cache_creation_input_tokens", "cache_read_input_tokens"):
                b[k] += usage.get(k, 0)
            b["calls"] += 1
            b["cost_usd"] = round(b["cost_usd"] + dollars, 6)
            if usage.get("failed_attempt"):
                b["failed_attempts"] = b.get("failed_attempts", 0) + 1
            if cached:
                b["cache_hits"] = b.get("cache_hits", 0) + 1
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2) + "\n")
        return dollars

    def _cost_line(self, stage: str, model: str, usage: dict,
                   dollars: float, cached: bool = False) -> None:
        total = self._usage_data()["total"]
        self._emit(
            "cost",
            f"{stage} | {model} | in={usage['input_tokens']} "
            f"cr={usage['cache_read_input_tokens']} "
            f"cw={usage['cache_creation_input_tokens']} "
            f"out={usage['output_tokens']} | "
            f"${dollars:.4f}{' (cache hit)' if cached else ''} | "
            f"run ${total['cost_usd']:.4f}",
        )

    def _emit(self, tag: str, msg: str) -> None:
        if self._log:
            self._log(tag, msg)
        else:
            print(f"[{tag}] {msg}", flush=True)

    # ------------------------------------------------------------------
    # real backends

    def _chat_cli(
        self, prompt: str, model: str, system: str | None, cwd: Path | None,
        max_turns: int | None, allowed_tools: str | None, timeout_sec: int,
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
        if max_turns:
            cmd += ["--max-turns", str(max_turns)]
        if allowed_tools:
            cmd += ["--allowedTools", allowed_tools]
        try:
            proc = subprocess.run(
                cmd, input=prompt, capture_output=True, text=True,
                cwd=cwd, timeout=timeout_sec,
            )
        except subprocess.TimeoutExpired as e:
            raise errors.LLMTimeout(f"claude CLI timed out after {timeout_sec}s") from e
        raw: dict[str, Any] = {"returncode": proc.returncode, "stderr": proc.stderr}
        if proc.returncode != 0:
            err = (proc.stderr or "") + proc.stdout[:500]
            if "429" in err or "rate_limit" in err:
                raise errors.LLMRateLimited(f"claude CLI rate limited: {err[:300]}")
            raise RuntimeError(f"claude CLI failed (rc={proc.returncode}): {proc.stderr[:2000]}")
        try:
            data = json.loads(proc.stdout)
            raw.update(data if isinstance(data, dict) else {"items": data})
            if isinstance(data, dict) and data.get("is_error"):
                subtype = str(data.get("subtype", ""))
                if "429" in proc.stdout or "rate_limit" in subtype:
                    raise errors.LLMRateLimited("claude CLI rate limited")
                raise errors.LLMRefusal(str(data.get("result", "agent error"))[:500])
            text = data.get("result", proc.stdout) if isinstance(data, dict) else proc.stdout
        except json.JSONDecodeError:
            text = proc.stdout
        return LLMResponse(text=text, model=model, backend="claude-cli", raw=raw)

    def _chat_api(
        self, prompt: str, model: str, system: str | None, max_tokens: int,
    ) -> LLMResponse:
        import anthropic

        client = anthropic.Anthropic()
        payload = build_api_payload(
            model=model, system=system, prompt=prompt, max_tokens=max_tokens,
        )
        try:
            with client.messages.stream(**payload) as stream:
                msg = stream.get_final_message()
        except anthropic.RateLimitError as e:
            retry = float(getattr(e.response.headers, "get", lambda *_: 0)("retry-after") or 0)
            raise errors.LLMRateLimited(str(e), retry_after=retry) from e
        except anthropic.APIStatusError as e:
            if e.status_code >= 500:
                raise errors.LLMOverloaded(str(e)) from e
            raise
        except anthropic.APITimeoutError as e:
            raise errors.LLMTimeout(str(e)) from e
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        return LLMResponse(
            text=text, model=model, backend="anthropic-api",
            raw={
                "stop_reason": msg.stop_reason,
                "usage": msg.usage.model_dump() if msg.usage else None,
            },
        )

    # -- agentic loop for anthropic-api: bash/read/write tools in `cwd` ------

    _AGENTIC_TOOLS = [
        {
            "name": "bash",
            "description": "Run a bash command in the repository checkout "
                           "(grep, sed, git, pnpm test, etc).",
            "input_schema": {
                "type": "object",
                "properties": {"command": {"type": "string"}},
                "required": ["command"],
            },
        },
        {
            "name": "read_file",
            "description": "Print a file's contents with line numbers.",
            "input_schema": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
        {
            "name": "write_file",
            "description": "Create or overwrite a file with exact content.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
        },
    ]

    def _chat_api_agentic(
        self, prompt: str, model: str, system: str | None, max_tokens: int,
        cwd: Path, max_turns: int, timeout_sec: int,
        stage: str, candidate: str | None,
    ) -> LLMResponse:
        """Tool-use loop equivalent of `claude -p` for the raw Messages API.

        The implement/testgen prompts are agentic — they expect real tools.
        We give the model bash/read_file/write_file scoped to the checkout
        dir, execute each tool_use locally, and feed results back until
        end_turn, the turn cap, or the wall-clock budget is spent. Usage is
        summed across turns so cost accounting stays real.
        """
        import anthropic

        client = anthropic.Anthropic()
        messages: list[dict[str, Any]] = [
            {"role": "user", "content": [{"type": "text", "text": prompt}]}
        ]
        payload: dict[str, Any] = {
            "model": model, "max_tokens": max_tokens,
            "messages": messages, "tools": self._AGENTIC_TOOLS,
        }
        if system:
            payload["system"] = [{"type": "text", "text": system,
                                  "cache_control": {"type": "ephemeral"}}]

        turns = 0
        deadline = time.time() + timeout_sec
        total: dict[str, int] = {}
        last_text, stop = "", "max_turns"
        while turns < max_turns and time.time() < deadline:
            try:
                with client.messages.stream(**payload) as stream:
                    msg = stream.get_final_message()
            except anthropic.RateLimitError as e:
                retry = float(e.response.headers.get("retry-after") or 0)
                raise errors.LLMRateLimited(str(e), retry_after=retry) from e
            except anthropic.APIStatusError as e:
                if e.status_code >= 500:
                    raise errors.LLMOverloaded(str(e)) from e
                raise
            except anthropic.APITimeoutError as e:
                raise errors.LLMTimeout(str(e)) from e
            turns += 1
            if msg.usage:
                for k, v in msg.usage.model_dump().items():
                    if isinstance(v, int):
                        total[k] = total.get(k, 0) + v
            messages.append({"role": "assistant", "content": msg.model_dump()["content"]})
            results: list[dict[str, Any]] = []
            for block in msg.content:
                if block.type == "text":
                    last_text = block.text
                elif block.type == "tool_use":
                    out, is_err = self._run_agentic_tool(block.name, block.input, cwd)
                    results.append({"type": "tool_result", "tool_use_id": block.id,
                                    "content": out, "is_error": is_err})
            stop = msg.stop_reason or "end_turn"
            if stop != "tool_use" or not results:
                break
            messages.append({"role": "user", "content": results})
            if candidate and self.per_candidate_budget_usd:
                spent = cost_mod.call_cost(model, total, self.pricing) if total else 0.0
                if spent >= self.per_candidate_budget_usd:
                    stop = "budget_cap"
                    break
        return LLMResponse(
            text=last_text, model=model, backend="anthropic-api",
            raw={"stop_reason": stop, "agentic_turns": turns, "usage": total},
        )

    @staticmethod
    def _run_agentic_tool(name: str, inp: dict[str, Any], cwd: Path) -> tuple[str, bool]:
        try:
            if name == "bash":
                proc = subprocess.run(
                    inp["command"], shell=True, cwd=cwd,
                    capture_output=True, text=True, timeout=120)
                out = (proc.stdout + proc.stderr).strip() or f"(exit {proc.returncode})"
                return out[-16000:], False
            path = (cwd / str(inp.get("path", ""))).resolve()
            if not str(path).startswith(str(cwd.resolve())):
                return "path outside the checkout", True
            if name == "read_file":
                lines = path.read_text().splitlines()
                return "\n".join(f"{i+1}\t{l}" for i, l in enumerate(lines))[:32000], False
            if name == "write_file":
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(str(inp.get("content", "")))
                return f"wrote {path.relative_to(cwd)}", False
            return f"unknown tool {name}", True
        except Exception as e:  # tool errors feed back to the model, not the pipeline
            return f"{type(e).__name__}: {e}", True


def _empty_bucket() -> dict[str, Any]:
    return {
        "input_tokens": 0, "output_tokens": 0, "total_tokens": 0,
        "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0,
        "calls": 0, "cost_usd": 0.0,
    }


def _parse_and_validate(text: str, schema: dict[str, Any]) -> tuple[Any, list[str]]:
    import re
    m = re.search(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", text, re.DOTALL)
    candidate = m.group(1) if m else text.strip()
    try:
        value = json.loads(candidate)
    except json.JSONDecodeError as e:
        return None, [f"output is not valid JSON: {e}"]
    return value, schema_validate(value, schema)


def build_api_payload(
    model: str,
    system: str | None,
    prompt: str,
    max_tokens: int,
    schema: dict[str, Any] | None = None,
    stable_prefix: str | None = None,
) -> dict[str, Any]:
    """The anthropic request shape used for paid calls — also printed verbatim
    by `factory estimate --show-payload` (A7/P7).

    Stable content first with prompt caching enabled; variable content last.
    Structured stages send a tool-use schema and parse the tool call back.
    """
    payload: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": []}],
    }
    if system:
        payload["system"] = [
            {"type": "text", "text": system,
             "cache_control": {"type": "ephemeral"}},
        ]
    blocks = payload["messages"][0]["content"]
    if stable_prefix:
        blocks.append({"type": "text", "text": stable_prefix,
                       "cache_control": {"type": "ephemeral"}})
    blocks.append({"type": "text", "text": prompt})
    if schema:
        payload["tools"] = [{
            "name": "emit_result",
            "description": "Emit the structured result for this stage.",
            "input_schema": schema,
        }]
        payload["tool_choice"] = {"type": "tool", "name": "emit_result"}
    return payload
