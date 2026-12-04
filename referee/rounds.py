"""Round definitions. Add a new round by adding a RoundConfig to ROUNDS."""
from __future__ import annotations

from dataclasses import dataclass, field

from .fundamentals import Regime


@dataclass(frozen=True)
class AssetConfig:
    name: str
    initial_price: int
    regimes: list[tuple[int, Regime]]
    position_limit: int = 200
    initial_cash: int = 100_000
    signal_sigma: float | None = None      # None = no private signal for contestants
    population: dict[str, int] = field(default_factory=lambda: {
        "NoiseTrader": 20, "InformedTrader": 3, "LiquidityProvider": 4,
    })


@dataclass(frozen=True)
class RoundConfig:
    number: int
    title: str
    assets: list[AssetConfig]
    events: int = 20_000
    time_step: float = 0.1
    bot_activation_prob: float = 1 / 28    # ~ one equal-weight agent among 28
    correlation: list[list[float]] | None = None   # between assets' shocks


ROUNDS: dict[int, RoundConfig] = {
    1: RoundConfig(
        number=1,
        title="Calm Waters",
        assets=[
            AssetConfig("SHELLS", 100, [(0, Regime("mr", volatility=0.5, mean=100, speed=0.1))]),
            AssetConfig("CORAL", 200, [(0, Regime("rw", volatility=0.6))]),
        ],
    ),
}
