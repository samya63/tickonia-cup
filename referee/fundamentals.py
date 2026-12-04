"""Hidden-value models for multi-asset rounds.

`ShockBus` draws one vector of (optionally correlated) N(0,1) shocks per event.
Each asset's `BusDriven` model reads its shock, so assets can co-move (pairs,
baskets) while each still lives in its own MarketSimulator. A model can also
switch regime at a given event (Round 4 style).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from random import Random

from . import engine  # noqa: F401

from simulator import FundamentalModel


@dataclass(frozen=True)
class Regime:
    kind: str                      # "mr" (mean reverting) or "rw" (random walk)
    volatility: float
    mean: float | None = None      # mr: long-term mean (None = value at regime start)
    speed: float = 0.1             # mr: reversion speed per unit time
    drift: float = 0.0             # rw: drift per unit time

    def __post_init__(self) -> None:
        if self.kind not in ("mr", "rw"):
            raise ValueError("kind must be 'mr' or 'rw'")


class ShockBus:
    """Per-event correlated standard normal shocks, one per asset."""

    def __init__(self, assets: list[str], correlation: list[list[float]] | None, seed: int) -> None:
        self.assets = list(assets)
        n = len(self.assets)
        corr = correlation or [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
        self._chol = _cholesky(corr)
        self._rng = Random(seed)
        self._current: dict[str, float] = {a: 0.0 for a in self.assets}
        self.event = 0

    def advance(self) -> None:
        eps = [self._rng.gauss(0.0, 1.0) for _ in self.assets]
        for i, asset in enumerate(self.assets):
            self._current[asset] = sum(self._chol[i][k] * eps[k] for k in range(i + 1))
        self.event += 1

    def shock(self, asset: str) -> float:
        return self._current[asset]


class BusDriven(FundamentalModel):
    """Value driven by a ShockBus, following a schedule of (start_event, Regime).

    Events are numbered from 1. A regime with start k drives the value update of
    event k and every later event until the next regime starts, so the first
    regime must start at 1. A switch to an "mr" regime with mean=None anchors at
    the value reached after event k-1.
    """

    def __init__(self, asset: str, bus: ShockBus, initial_value: float,
                 regimes: list[tuple[int, Regime]], min_value: float = 1.0, seed: int = 0) -> None:
        regimes = sorted(regimes, key=lambda r: r[0])
        if not regimes or regimes[0][0] != 1:
            raise ValueError("first regime must start at event 1")
        if len({start for start, _ in regimes}) != len(regimes):
            raise ValueError("two regimes start at the same event")
        super().__init__(initial_value, regimes[0][1].volatility, seed)
        self._asset = asset
        self._bus = bus
        self._regimes = regimes
        self._min_value = min_value
        self._index = -1
        self._mean = initial_value
        self._events = 0

    def step(self, dt: float = 1.0) -> float:
        dt = super().step(dt)
        self._events += 1
        while self._index + 1 < len(self._regimes) and self._regimes[self._index + 1][0] <= self._events:
            self._index += 1
            regime = self._regimes[self._index][1]
            self._mean = self._F_t if regime.mean is None else regime.mean
        regime = self._regimes[self._index][1]
        z = self._bus.shock(self._asset)
        if regime.kind == "mr":
            nxt = self._F_t + regime.speed * dt * (self._mean - self._F_t)
        else:
            nxt = self._F_t + regime.drift * dt
        nxt += regime.volatility * math.sqrt(dt) * z
        self._F_t = max(self._min_value, nxt)
        self._time = self._candidate_time(dt)
        return self._F_t


def _cholesky(a: list[list[float]]) -> list[list[float]]:
    n = len(a)
    low = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            s = a[i][j] - sum(low[i][k] * low[j][k] for k in range(j))
            if i == j:
                if s <= 0:
                    raise ValueError("correlation matrix must be positive definite")
                low[i][j] = math.sqrt(s)
            else:
                low[i][j] = s / low[j][j]
    return low
