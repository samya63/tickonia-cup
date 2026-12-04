"""The interface contestant bots implement.

A bot trades several assets. Each asset is its own exchange (order book, cash
account, risk limits). The bot gets one `Leg` per asset; a `Leg` is a normal
TradingSystem `Agent`, so it has the usual methods:

    leg.get_market_snapshot(timestamp, depth=5)
    leg.get_portfolio() / leg.get_exposure() / leg.get_active_orders()
    leg.submit_limit_order(side, price, qty, timestamp)
    leg.submit_market_order(side, qty, timestamp)
    leg.cancel_order(order_id) / leg.cancel_all_orders()
    leg.asset / leg.position_limit

Your bot file must define exactly one class named `Bot` subclassing `ChallengeBot`.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from random import Random

from . import engine  # noqa: F401  (sets sys.path)

import trading_core as tc
from agents import Agent


class Leg(Agent):
    """A contestant's account on one asset's exchange.

    The simulator never meaningfully schedules a Leg (its weight is ~0 and
    on_step does nothing); the referee activates the whole bot instead.
    """

    def __init__(self, trader_id: int, gateway: tc.TradingGateway, seed=None, asset: str = "",
                 position_limit: int = 0) -> None:
        super().__init__(trader_id, gateway, seed)
        self.asset = asset
        self.position_limit = position_limit  # |position + same-side open orders| must stay <= this
        self.risk_rejects = 0
        self.orders_sent = 0

    def on_step(self, timestamp: int) -> None:  # never does anything
        return None

    def _count(self, report: tc.ExecutionReport) -> tc.ExecutionReport:
        self.orders_sent += 1
        if not report.accepted:
            self.risk_rejects += 1
        return report

    def submit_limit_order(self, side, price, quantity, timestamp):
        return self._count(super().submit_limit_order(side, price, quantity, timestamp))

    def submit_market_order(self, side, quantity, timestamp):
        return self._count(super().submit_market_order(side, quantity, timestamp))


class ChallengeBot(ABC):
    """Base class for a contestant. Subclass it as `Bot` in your file."""

    def __init__(self, legs: Mapping[str, Leg], seed: int) -> None:
        self.legs: dict[str, Leg] = dict(legs)
        self._rng = Random(seed)  # the only randomness you may use

    @property
    def assets(self) -> tuple[str, ...]:
        return tuple(self.legs)

    @abstractmethod
    def on_step(self, timestamp: int) -> None:
        """Called when the referee activates you. Trade any asset via self.legs."""

    def receive_signal(self, asset: str, signal: float, timestamp: int) -> None:
        """Signal rounds only: called just before on_step with F(t) + sigma*Z.

        Default ignores it. Override to use it. It may never be called.
        """
        return None
