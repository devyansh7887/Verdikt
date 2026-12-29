"""Offline synthetic token counts, never provider rates."""

from decimal import Decimal

import pytest
from app import accounting
from app.provider import Settings

SAMPLE = {
    "promptTokenCount": 20,
    "candidatesTokenCount": 8,
    "thoughtsTokenCount": 2,
    "totalTokenCount": 30,
}


def test_cost_is_attempt_specific(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JUDGE_INPUT_USD_PER_MILLION", "0.50")
    monkeypatch.setenv("JUDGE_OUTPUT_USD_PER_MILLION", "2")
    cfg = Settings.read()
    result = accounting.bill(SAMPLE, cfg.input_price, cfg.output_price)
    assert Decimal(result["estimated_usd"]) == Decimal("0.000030")
    assert cfg.config()["input_per_million"] == "0.50"


@pytest.mark.parametrize(
    "value", ["-1", "NaN", "1e3", "", "0.3.2", "Infinity", "9999999999"]
)
def test_invalid_price(value: str) -> None:
    assert accounting.rate(value) is None
    assert accounting.bill(SAMPLE, None, "1")["estimated_usd"] is None


@pytest.mark.parametrize(
    "updates",
    [
        {"totalTokenCount": 27},
        {"cachedContentTokenCount": 2},
        {"toolUsePromptTokenCount": 3},
        {"promptTokenCount": True},
        {"candidatesTokenCount": -1},
    ],
)
def test_unknown_cost(updates: dict) -> None:
    assert accounting.bill({**SAMPLE, **updates}, "1", "2")["estimated_usd"] is None
