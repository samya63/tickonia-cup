# Round 1: "Calm Waters"

## Story
Tickonia's exchange has opened two markets. **SHELLS** is the island's old, stable currency: everyone agrees roughly what it's worth, and it never strays far from that. **CORAL** is newer, and its value wanders with no anchor at all. Locals already trade both: retail noise traders, a few insiders and some slow market makers quoting about ±2 ticks wide.

Your firm wants a bot that **earns the spread** in both markets without blowing up on inventory. Ansh's firm wants the same thing. Only one of you gets the bonus.

## Products

| Asset | Starting price | Position limit | Starting cash (its own account) | How it moves (qualitatively) |
|---|---|---|---|---|
| SHELLS | ~100 | ±200 | 100,000 | Mean-reverting around a fixed level |
| CORAL | ~200 | ±200 | 100,000 | Random walk with no anchor and no drift |

- The exact parameters are hidden from both of you, and from whoever wrote this round. The referee draws them once per match from the public ranges below, using a seed that only exists after both of you reveal your nonces. Estimating them from what you can observe is part of the task. In practice runs each seed gets a fresh draw (or use `--params-seed N` to fix one).

| Asset | Parameter | Range (uniform) |
|---|---|---|
| SHELLS | volatility | 0.3 – 0.8 |
| SHELLS | long-run mean | 97 – 103 |
| SHELLS | reversion speed (per unit time) | 0.05 – 0.2 |
| CORAL | volatility | 0.4 – 1.0 |

*These ranges are proposed; both players must agree them before committing.*

- Each asset is a **separate exchange** with its own book, cash and risk limits. Cash doesn't move between them.
- Tick = 1 on both. That's ~1% of the price on SHELLS but ~0.5% on CORAL.

## Market setup (per asset)
- 20 NoiseTrader, 3 InformedTrader (they see the true value with noise σ = 2) and 4 LiquidityProvider, all with default parameters.
- 20,000 events, `time_step = 0.1`.
- On each event, every asset's market moves once (the hidden value updates and one local acts). Then each contestant is activated with probability **1/28**, which works out to about 715 activations per run. **When you're activated, you see and can trade both assets.**
- Exchange rules are unchanged: price-time priority, fills at the resting order's price, no fees, synchronous execution, the risk checks in order (quantity ≤ 100, position incl. open orders ≤ limit, notional, cash, 10% price collar).
- There are no private signals this round.

## Your bot
File: `bots/<name>_round1.py`

```python
import trading_core as tc
from referee.bot_api import ChallengeBot

class Bot(ChallengeBot):
    def __init__(self, legs, seed):
        super().__init__(legs, seed)     # self.legs = {"SHELLS": Leg, "CORAL": Leg}; self._rng
        ...
    def on_step(self, timestamp: int) -> None:
        for asset, leg in self.legs.items():
            market = leg.get_market_snapshot(timestamp)
            ...
```

Each `Leg` has the usual Agent methods: `get_market_snapshot`, `get_portfolio`, `get_exposure`, `get_active_orders`, `submit_limit_order`, `submit_market_order`, `cancel_order`, `cancel_all_orders`, plus `leg.asset` and `leg.position_limit`.

## Scoring
- Run PnL = Σ over assets of `cash − 100,000 + position × F_final(asset)`.
- 10 official seeds, derived from both players' revealed nonces (see Submission). Winning a seed is worth 1 point, a tie 0.5 each.
- **A crash or an over-budget bot loses the seed.** The budget is a mean `on_step` time ≤ 2 ms and a maximum ≤ 50 ms. The maximum ignores your first activation (warm-up). If a bot is over budget, the seed is run again (results are identical; only timings change) and the bot forfeits only if it is over budget both times.
- More points wins the round. If points are tied, the higher mean PnL wins.

## Submission (commit-then-reveal)
1. Finish your bot and run `python -m referee.commit --name <name> --round 1 bots/<name>_round1.py`. The first time, this creates a secret nonce in `nonces/round1_<name>.txt` (git-ignored). Keep it secret.
2. Paste the printed `{"bot": ..., "nonce": ...}` entry under your name in `commitments/round1.json` and push **only that file**.
3. Once both commitments are in, push your bot file.
4. Once both bots are pushed, put your nonce under your name in `reveals/round1.json` and push it.
5. Read the other bot (`python -m referee.audit bots/<other>_round1.py` lists anything suspicious), then run:
   `python -m referee.run --round 1 --bot samya=bots/samya_round1.py --bot ansh=bots/ansh_round1.py --commitments commitments/round1.json --reveals reveals/round1.json --record results/round1 --json results/round1/result.json`

The seeds and the model parameters come from both nonces, so neither can be known until both bots are fixed. Save bot files with LF line endings (the repo's `.gitattributes` enforces this; `commit.py` refuses CRLF files).

## Rules
- Trade only through `self.legs`. No touching the simulators, other agents or hidden values.
- Use only `self._rng` for randomness. No clocks, files or network access.
- Practise on any seeds you like (`--seeds 20 --seed-start 100`). The official seeds can't be known in advance.

## Questions to think about (no answers here)
1. Where is the fair value of SHELLS, and of CORAL? Should you estimate them the same way?
2. The locals quote about ±2 wide. What happens to your fills, and to your adverse selection, if you quote 1 tick inside them?
3. A position limit of 200 counts your open orders. How should your quotes change as your inventory grows?
4. The insiders hit stale quotes. What does a **markout** of your fills tell you, and how would you measure it from `results/round1`?
5. Should you be equally aggressive on both assets, given CORAL's tick is half as large relative to its price?

## Baselines to beat in practice
- `bots/example_bot.py` does nothing and scores 0.
- A naive quoter that joins the best bid and best ask on both assets (5 lots, re-quoting every activation) earned about +10,400 per run on average over practice seeds 0–2 with drawn parameters (+8,700 to +11,900), split roughly evenly between SHELLS and CORAL. Beating that consistently across seeds is a good first target.
