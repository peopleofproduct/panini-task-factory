"""Mock LLM backend — replay mode for offline pipeline exercise.

Serves canned responses from fixtures/llm/<stage>/<id>.json (or
default.json). Per-call variants <id>.r<N>.json / default.r<N>.json let a
fixture script different replies for the Nth repeat call (e.g. repair
rounds). Never performs any network I/O.

Fixture format:
  {"response": "<text>", "usage": {...}, "stop_reason": "end_turn",
   "fault": null | <fault-name>, "retry_after": 0}

Fault injection is selectable per stage via env PANINI_FAULT_<STAGE>
(stage uppercased, '-' -> '_'), e.g. PANINI_FAULT_IMPLEMENT=bad_patch.
An env fault overrides fixture output on EVERY call to that stage.
"""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any

from . import errors

FIXTURE_DIR_DEFAULT = Path("fixtures/llm")

_ID_RE = re.compile(r"zod-[a-z0-9-]+")


def _fixture_id(stage: str, prompt: str) -> str | None:
    """Pick the fixture file matching the task id embedded in the prompt."""
    ids = _ID_RE.findall(prompt)
    return ids[0] if ids else None


class MockBackend:
    def __init__(self, fixtures_dir: Path | None = None):
        self.dir = fixtures_dir or FIXTURE_DIR_DEFAULT
        self._calls: dict[tuple[str, str | None], int] = {}
        self.delay = float(os.environ.get("PANINI_MOCK_DELAY_SEC", "0"))

    def _load(self, stage: str, prompt: str, cand: str | None = None) -> tuple[dict[str, Any], Path]:
        cand = cand or _fixture_id(stage, prompt)
        key = (stage, cand)
        n = self._calls.get(key, 0)
        self._calls[key] = n + 1
        stage_dir = self.dir / stage
        candidates = []
        if cand:
            candidates += [f"{cand}.r{n}.json", f"{cand}.json"]
        candidates += [f"default.r{n}.json", "default.json"]
        for name in candidates:
            p = stage_dir / name
            if p.exists():
                return json.loads(p.read_text()), p
        raise errors.LLMError(
            f"mock fixture missing for stage {stage!r} (id={cand!r}); "
            f"looked in {stage_dir}"
        )

    def _load_fault_fixture(
        self, stage: str, cand: str | None, n: int, fault: str
    ) -> tuple[dict, Path] | None:
        """Named-fault fixtures script a specific broken payload:
        fixtures/llm/<stage>/<cand>.r<n>.<fault>.json or <cand>.<fault>.json."""
        stage_dir = self.dir / stage
        names = []
        if cand:
            names += [f"{cand}.r{n}.{fault}.json", f"{cand}.{fault}.json"]
        names += [f"default.{fault}.json"]
        for name in names:
            p = stage_dir / name
            if p.exists():
                return json.loads(p.read_text()), p
        return None

    def chat(
        self,
        stage: str,
        prompt: str,
        model: str,
        system: str | None,
        cwd: Path | None,
        max_tokens: int,
        candidate: str | None = None,
    ):
        if self.delay:
            time.sleep(self.delay)
        cand = candidate or _fixture_id(stage, prompt)
        data, path = self._load(stage, prompt, cand)
        n = self._calls.get((stage, cand), 0) - 1
        fault = os.environ.get(
            f"PANINI_FAULT_{stage.upper().replace('-', '_')}"
        ) or data.get("fault")
        if fault:
            fx = self._load_fault_fixture(stage, cand, n, fault)
            if fx:
                data, path = fx
            else:
                self._raise_or_shape(fault, data, data.get("usage") or {},
                                     max_tokens, path)
        usage = data.get("usage") or {
            "input_tokens": len(prompt) // 4,
            "output_tokens": len(data.get("response", "")) // 4,
        }
        text = data.get("response", "")
        if not isinstance(text, str):
            text = json.dumps(text)
        raw = {
            "usage": usage,
            "stop_reason": data.get("stop_reason", "end_turn"),
            "mock_fixture": str(path),
        }
        return _MockResp(
            text=text,
            model=model,
            backend="mock",
            raw=raw,
        )

    @staticmethod
    def _raise_or_shape(fault: str, data: dict, usage: dict, max_tokens: int, path: Path):
        """Faults raise transport errors or rewrite the response to be broken."""
        if fault == "rate_limit":  # (d) 429
            raise errors.LLMRateLimited(
                "429 rate_limit_error", retry_after=float(data.get("retry_after", 0))
            )
        if fault == "overloaded":  # (e) 529/500
            raise errors.LLMOverloaded("529 overloaded_error")
        if fault == "server_error":
            raise errors.LLMOverloaded("500 internal_server_error")
        if fault == "timeout":  # (f)
            raise errors.LLMTimeout("request timed out")
        if fault == "malformed":  # (a)
            data["response"] = '{"broken": [1, 2, '
        elif fault == "truncated":  # (b)
            data["response"] = str(data.get("response", ""))[:40]
            data["stop_reason"] = "max_tokens"
        elif fault == "refusal":  # (c)
            data["response"] = "I can't help with that."
        elif fault == "empty":  # (c)
            data["response"] = ""
        elif fault == "bad_patch":  # (g)
            data["response"] = "diff --git a/packages/zod/src/v4/core/parse.ts b/x\n@@ -1 +1 @@\n-not a real hunk\n"
        elif fault == "nop_pass":  # (h) test that passes at base
            data["response"] = (
                'import { expect, test } from "vitest";\n'
                'test("trivially true", () => { expect(1 + 1).toBe(2); });\n'
            )
        elif fault == "type_break":  # (i) compiles, wrong types — supply a
            # named fixture <cand>.r<n>.type_break.json for scripted runs;
            # generic env fallback = a patch that never applies
            data["response"] = "diff --git a/x b/x\n@@ -1 +1 @@\n-type-break placeholder\n"
        elif fault == "import_throw":  # (j)
            data["response"] = (
                'throw new Error("import bomb: file explodes on load");\n'
            )
        else:
            raise errors.LLMError(f"unknown mock fault {fault!r} (fixture {path})")


class _MockResp:
    """Duck-typed LLMResponse (avoids a circular import with client)."""

    def __init__(self, text: str, model: str, backend: str, raw: dict):
        self.text = text
        self.model = model
        self.backend = backend
        self.raw = raw
