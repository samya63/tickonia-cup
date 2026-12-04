"""Interface example only: reads every asset each activation and does not trade.

Copy this to bots/<name>_round<k>.py and write your strategy in on_step.
Run it against itself to check your setup:
    python -m referee.run --round 1 --bot a=bots/example_bot.py --bot b=bots/example_bot.py --seeds 1
"""
from __future__ import annotations

import trading_core as tc  # noqa: F401  (tc.Side.BUY / tc.Side.SELL for orders)

from referee.bot_api import ChallengeBot


class Bot(ChallengeBot):
    def __init__(self, legs, seed):
        super().__init__(legs, seed)
        self.last_mid: dict[str, float | None] = {asset: None for asset in self.assets}

    def on_step(self, timestamp: int) -> None:
        for asset, leg in self.legs.items():
            market = leg.get_market_snapshot(timestamp)
            if market.mid_price is None:
                continue
            self.last_mid[asset] = market.mid_price
            # your logic here, e.g.
            # leg.submit_limit_order(tc.Side.BUY, market.best_bid, 5, timestamp)
