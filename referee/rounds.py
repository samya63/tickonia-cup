"""Round definitions. Add a new round by adding a RoundConfig to ROUNDS.

Model parameters are given as ranges, not values. The referee draws one value
per range for each match (see `draw_regimes`), from a seed nobody knows until
both contestants have revealed their nonces. The ranges are public; the drawn
values are printed only after the run.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from random import Random

from .fundamentals import Regime


@dataclass(frozen=True)
class Range:
    """A closed interval [lo, hi]; the referee draws uniformly from it."""
    lo: float
    hi: float

    def __post_init__(self) -> None:
        if not self.lo <= self.hi:
            raise ValueError(f"Range lo {self.lo} > hi {self.hi}")

    def draw(self, rng: Random) -> float:
        return self.lo if self.lo == self.hi else rng.uniform(self.lo, self.hi)

    def __str__(self) -> str:
        return f"[{self.lo:g}, {self.hi:g}]"


Param = float | Range | None


@dataclass(frozen=True)
class RegimeSpec:
    """A Regime whose numeric fields may be Ranges."""
    kind: str                  # "mr" or "rw"
    volatility: Param
    mean: Param = None         # mr only; None = value at regime start
    speed: Param = 0.1         # mr only
    drift: Param = 0.0         # rw only

    def draw(self, rng: Random) -> Regime:
        def pick(p: Param) -> float | None:
            return p.draw(rng) if isinstance(p, Range) else p
        # Draw in a fixed field order so a draw is reproducible from its seed.
        return Regime(self.kind, volatility=pick(self.volatility), mean=pick(self.mean),
                      speed=pick(self.speed), drift=pick(self.drift))

    def describe(self) -> str:
        if self.kind == "mr":
            return f"mean-reverting: volatility {self.volatility}, mean {self.mean}, speed {self.speed}"
        return f"random walk: volatility {self.volatility}, drift {self.drift}"


@dataclass(frozen=True)
class AssetConfig:
    name: str
    initial_price: int
    regimes: list[tuple[int, RegimeSpec]]  # (first event the regime applies to, spec)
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


def draw_regimes(cfg: RoundConfig, params_seed: int | str) -> dict[str, list[tuple[int, Regime]]]:
    """Draw concrete regimes for every asset from one seed (assets in config order)."""
    rng = Random(f"params:{cfg.number}:{params_seed}")
    return {a.name: [(start, spec.draw(rng)) for start, spec in a.regimes] for a in cfg.assets}


ROUNDS: dict[int, RoundConfig] = {
    1: RoundConfig(
        number=1,
        title="Calm Waters",
        assets=[
            # PROPOSED ranges: agree them with Ansh before Round 1 commitments.
            AssetConfig("SHELLS", 100, [(1, RegimeSpec(
                "mr", volatility=Range(0.3, 0.8), mean=Range(97, 103), speed=Range(0.05, 0.2)))]),
            AssetConfig("CORAL", 200, [(1, RegimeSpec("rw", volatility=Range(0.4, 1.0)))]),
        ],
    ),
}
