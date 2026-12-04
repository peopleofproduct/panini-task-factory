"""LLM error taxonomy — retryable transport faults vs content faults.

Retryable (transport): RateLimited, Overloaded, Timeout — the request may
not have been served; bounded backoff applies.

Content faults: Truncated, Refusal, Empty, OutputInvalid — the API answered;
retrying the identical request is pointless, so they surface to the caller
(structured stages get exactly one repair re-ask).
"""

from __future__ import annotations


class LLMError(RuntimeError):
    pass


class LLMUnavailable(LLMError):
    pass


class LLMOfflineBlocked(LLMError):
    """PANINI_OFFLINE=1: a real LLM backend was invoked."""


class LLMRateLimited(LLMError):
    def __init__(self, message: str, retry_after: float = 0.0):
        super().__init__(message)
        self.retry_after = retry_after


class LLMOverloaded(LLMError):
    pass


class LLMTimeout(LLMError):
    pass


class LLMTruncated(LLMError):
    pass


class LLMRefusal(LLMError):
    pass


class LLMEmpty(LLMError):
    pass


class LLMOutputInvalid(LLMError):
    """Structured output failed schema validation after the repair re-ask."""


class LLMBudgetExceeded(LLMError):
    """Run-level dollar cap would be exceeded by the next call."""


class CandidateBudgetExceeded(LLMError):
    """Per-candidate dollar cap would be exceeded; fail that candidate."""

    def __init__(self, message: str, candidate: str | None = None):
        super().__init__(message)
        self.candidate = candidate
