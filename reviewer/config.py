"""Run configuration, .env loading and price table."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_MODELS = {"gemini": "gemini-4-hydrogen", "claude": "claude-opus-5-5"}

# USD per million tokens at paid list prices: (input, output, cache_write, cache_read).
# On the Gemini free tier the actual cost is zero; these give the cost a judge with a paid key would see.
PRICES = {
    "gemini-4-hydrogen": (1.50, 7.50, 1.50, 0.075),
    "gemini-3.8-flash": (0.75, 3.75, 0.75, 0.075),
    "gemini-3.6-flash": (0.75, 3.75, 0.75, 0.075),
    "gemini-3.5-flash-lite": (0.30, 2.50, 0.30, 0.03),
    "claude-opus-5-5": (4.00, 20.00, 5.00, 0.20),
    "claude-sonnet-5-5": (2.00, 10.00, 2.50, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.125, 0.01),
    "claude-opus-5": (5.00, 25.00, 6.25, 0.50),
    "claude-sonnet-5": (2.00, 10.00, 2.50, 0.20),
    "claude-opus-4-8": (5.00, 25.00, 6.25, 0.50),
}

# Models that accept the server-side refusal fallback parameter.
FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5", "claude-opus-5", "claude-fable-5-2", "claude-fable-5-1"}


def load_dotenv(path: Path) -> None:
    """Minimal .env loader: KEY=VALUE lines, never overrides variables already set."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass
class Config:
    provider: str = "gemini"
    model: str = DEFAULT_MODEL
    effort: str = "medium"
    max_turns: int = 24
    repair_turns: int = 6
    python_timeout: int = 180
    allow_fetch: bool = True
    language: str = "English"
    max_tokens: int = 48000
    fallback_models: bool = True

    @property
    def use_fallbacks(self) -> bool:
        return self.model in FALLBACK_MODELS


def cost_usd(model: str, usage: dict) -> float:
    p_in, p_out, p_cw, p_cr = PRICES.get(model, PRICES[DEFAULT_MODEL])
    return (
        usage.get("input_tokens", 0) * p_in
        + usage.get("output_tokens", 0) * p_out
        + usage.get("cache_creation_input_tokens", 0) * p_cw
        + usage.get("cache_read_input_tokens", 0) * p_cr
    ) / 1_000_000
