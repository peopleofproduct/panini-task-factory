"""Token -> dollars accounting.

The price table is pinned in config (`pricing:`) — USD per million tokens.
Cost is always computed HERE from recorded usage, never taken from a
response's self-reported `total_cost_usd`.
"""

from __future__ import annotations

from typing import Any

CHARS_PER_TOKEN = 3.5  # local approximation; all estimates labelled as such


def estimate_tokens(text: str) -> int:
    return max(1, int(len(text) / CHARS_PER_TOKEN))


def call_cost(model: str, usage: dict[str, Any], pricing: dict[str, dict[str, Any]]) -> float:
    """Dollars for one call given recorded token usage."""
    table = pricing.get(model) or {}
    inp = int(usage.get("input_tokens") or 0)
    out = int(usage.get("output_tokens") or 0)
    cw = int(usage.get("cache_creation_input_tokens") or 0)
    cr = int(usage.get("cache_read_input_tokens") or 0)

    p_in = float(table.get("input", 0.0))
    p_out = float(table.get("output", 0.0))
    if inp > 100_000 and table.get("over100k_input") is not None:
        p_in = float(table["over100k_input"])
        p_out = float(table.get("over100k_output", p_out))

    return round(
        inp * p_in / 1e6
        + out * p_out / 1e6
        + cw * float(table.get("cache_write_5m", p_in)) / 1e6
        + cr * float(table.get("cache_read", p_in)) / 1e6,
        6,
    )


def projected_cost(
    model: str,
    prompt_tokens: int,
    max_output_tokens: int,
    pricing: dict[str, dict[str, Any]],
) -> float:
    """Worst-case dollars for a call (max_tokens of output, no cache hits)."""
    return call_cost(
        model,
        {"input_tokens": prompt_tokens, "output_tokens": max_output_tokens},
        pricing,
    )
