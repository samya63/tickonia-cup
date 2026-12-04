---
title: "TradingSims Cup: The Bot Writer's Manual"
subtitle: "Everything you need to write, test and submit a bot for tickonia-cup"
date: "Repo commit 0cf6cea · engine TradingSystem v0.3.0 · 5 December 2026"
---

# Part 1. Quick start

## What you're building

You write **one Python class**, `Bot`, in `bots/<name>_round<k>.py`. The referee runs it inside simulated markets (one exchange per asset) full of automated local traders. Each time your bot is *activated* (about 1 event in 28), `on_step` is called and you can read every asset's order book and place or cancel orders. At the end, your PnL on each asset is `cash − 100,000 + position × true value`, summed over assets. Over 10 seeds, the bot that makes more money on more seeds wins the round.

## Five-minute start

```sh
# 1. Get the repo and build the engine (WSL/Linux)
cd ~
git clone --recurse-submodules https://github.com/samya63/tickonia-cup.git
cd tickonia-cup
bash build.sh
. .venv/bin/activate
python -m unittest discover -s tests          # should say OK

# 2. Start your bot from the example
cp bots/example_bot.py bots/<name>_round1.py

# 3. Run it against the do-nothing example on 20 seeds
python -m referee.run --round 1 --bot me=bots/<name>_round1.py \
    --bot dummy=bots/example_bot.py --seeds 20 --seed-start 100
```

## A safe starting skeleton

This bot doesn't trade yet, but it shows the guards every bot needs: an empty book side, `None` fields, the position limit (which counts your open orders) and rejected orders.

```python
from __future__ import annotations

import trading_core as tc
from referee.bot_api import ChallengeBot

SIZE = 5


class Bot(ChallengeBot):
    def __init__(self, legs, seed):
        super().__init__(legs, seed)          # self.legs, self._rng
        self.last_mid: dict[str, float | None] = {a: None for a in self.assets}

    def on_step(self, timestamp: int) -> None:
        for asset, leg in self.legs.items():
            m = leg.get_market_snapshot(timestamp)
            if m.best_bid is None or m.best_ask is None:
                continue                      # one side of the book is empty
            self.last_mid[asset] = m.mid_price

            leg.cancel_all_orders()           # start each activation clean
            pos = leg.get_portfolio().position
            room_buy = leg.position_limit - pos     # no open orders left now
            room_sell = leg.position_limit + pos

            bid = m.best_bid                  # TODO: your pricing logic (Python ints)
            ask = m.best_ask
            if room_buy > 0:
                r = leg.submit_limit_order(tc.Side.BUY, bid, min(SIZE, room_buy), timestamp)
                if not r.accepted:
                    pass                      # r.risk_reject_reason says why
            if room_sell > 0:
                leg.submit_limit_order(tc.Side.SELL, ask, min(SIZE, room_sell), timestamp)
```

## Checklist before you commit

1. Profitable against `example_bot.py` across **20+ seeds**, not one.
2. No `CRASH`, no `OVER-BUDGET`; `rejects` low and understood.
3. `max|pos|` well inside ±200 on every seed.
4. `python -m referee.audit bots/<name>_round1.py` shows no warnings.
5. Saved with LF line endings; nothing but `trading_core`, `referee.bot_api` and the standard maths modules imported.
6. Then follow the **Submission** steps in the Round 1 rules (commit → push bot → reveal nonce → run).



# Part 2. General rules

Best of 5 rounds. Round 5 counts double. Each round has its own `rules/roundN.md`, released when that round starts.

## Applies to every round
- Engine: TradingSystem `v0.3.0` (submodule). It is not changed during the match.
- Multi-asset: each asset is its own exchange (book, cash, risk limits). PnL is summed across assets.
- Run PnL = Σ_assets `cash − initial_cash + position × F_final`.
- 10 official seeds per round, and the round's hidden model parameters, derived from both players' secret nonces (commit-then-reveal; see each round's Submission section).
- A seed win is worth 1 point and a tie 0.5 each. A crash or exceeding the time budget (mean ≤ 2 ms, max ≤ 50 ms per `on_step`) loses the seed. The first activation is excluded from the max, and an over-budget seed is re-run once: the bot forfeits only if it is over budget both times.
- More points wins the round. If points are tied, the higher mean PnL wins.
- Trade only through `self.legs`. Use only `self._rng` for randomness. No clocks, files or network access, and no reaching into hidden state (`gc`, `inspect`, `sys`, private `_attributes` of legs or the referee). Don't read the opponent's bot before both commitments are pushed.
- Before an official run, each player reads the other's bot; `python -m referee.audit <bot>` flags suspicious code. A deliberate breach loses the round.
- You may rewrite your bot completely between rounds.

## Planned rounds (details released round by round)
1. **Calm Waters:** market making on a stable asset and a wandering one.
2. **The Current:** an unknown drift; trend vs. noise.
3. **Whispers:** noisy private signals (σ = 3).
4. **Fog:** a hidden regime switch mid-run.
5. **Open Ocean:** a mix of everything, with correlated assets (pairs).


# Part 3. Round 1: Calm Waters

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


# Part 4. Reference manual

## 1. Overview

```
tickonia-cup/
  engine/        TradingSystem v0.3.0 (git submodule, commit 5075422): C++ exchange + Python simulator
  referee/       Runs matches: multi-asset markets, two contestant bots, scoring
  bots/          Bot files (one class `Bot` per file)
  rules/         General rules + one file per round
  commitments/   roundN.json: each player's bot hash + nonce hash
  reveals/       roundN.json: each player's nonce, pushed after both bots
  nonces/        Your own secret nonces (git-ignored, never pushed until reveal)
  tests/         Referee tests
  results/       Exported data from recorded runs
  build.sh       Builds the engine and runs a smoke test
```

**How a run works (one seed):**

1. The referee draws the round's hidden model parameters from public ranges (see §6).
2. For every asset (e.g. SHELLS, CORAL) the referee creates one independent `MarketSimulator`: its own order book, hidden value `F(t)`, and background traders (20 NoiseTrader, 3 InformedTrader, 4 LiquidityProvider).
3. Each contestant gets one account ("Leg") per asset, with its own cash and risk limits.
4. On every global event `t = 1, 2, …, N`:
   - a shared shock is drawn (so assets can be correlated in later rounds);
   - every asset's market steps once: `F` moves and one background trader acts;
   - each contestant, in random order, is activated with probability `p` (1/28 in Round 1). An activated bot can read and trade **all** its assets.
5. At the end: PnL per asset = `cash − initial_cash + position × F_final`; the bot's total is the sum.

Everything is seeded, so the same bot files, seed and parameters give identical results.


## 2. Setup

```sh
# once
cd ~
git clone --recurse-submodules https://github.com/samya63/tickonia-cup.git
cd tickonia-cup
bash build.sh
python -m unittest discover -s tests   # referee tests; should say OK

# every session
cd ~/tickonia-cup && . .venv/bin/activate
git pull
```

Prefer working inside WSL (`~/...`). Under `/mnt/c/...` or OneDrive, builds are slow and sync can change files. If you do work there, save bots with LF line endings (the repo's `.gitattributes` enforces this, and `referee.commit` refuses CRLF files).

If `git status` ever shows `engine` as modified, don't commit it: that would move the engine off `v0.3.0`.

Environment overrides (optional):

| Variable | Meaning | Default |
|---|---|---|
| `TRADINGSIM_ENGINE` | Path to a TradingSystem checkout | `./engine` |
| `TRADINGSIM_BUILD` | Folder containing `trading_core*.so` | `<engine>/build/python` |


## 3. Writing a bot

### 3.1 Skeleton

File `bots/<name>_round<k>.py`, exactly one class called `Bot`:

```python
from __future__ import annotations

import trading_core as tc
from referee.bot_api import ChallengeBot


class Bot(ChallengeBot):
    def __init__(self, legs, seed):
        super().__init__(legs, seed)          # sets self.legs and self._rng
        # your state lives here, e.g.
        self.ewma: dict[str, float | None] = {a: None for a in self.assets}

    def on_step(self, timestamp: int) -> None:
        for asset, leg in self.legs.items():
            m = leg.get_market_snapshot(timestamp)
            if m.best_bid is None or m.best_ask is None:
                continue
            # decide, then trade through `leg`

    # optional, signal rounds only
    def receive_signal(self, asset: str, signal: float, timestamp: int) -> None:
        pass
```

### 3.2 `ChallengeBot` (referee/bot_api.py)

| Member | Description |
|---|---|
| `__init__(legs, seed)` | Always call `super().__init__(legs, seed)` first. The constructor takes no other arguments, so hard-code parameters as constants. |
| `self.legs: dict[str, Leg]` | One trading account per asset, keyed by asset name (`"SHELLS"`, `"CORAL"`). |
| `self.assets: tuple[str, ...]` | The asset names, in round order. |
| `self._rng: random.Random` | Your **only** allowed source of randomness (seeded). |
| `on_step(timestamp)` | **Required.** Called when you are activated. `timestamp` is the global event number. |
| `receive_signal(asset, signal, timestamp)` | Called just before `on_step` in signal rounds, with `F(t) + σZ` for each asset that has a signal. Default ignores it. It may never be called. |

### 3.3 `Leg`: your account on one asset

A `Leg` is an engine `Agent`. All the methods below act on that asset's exchange only.

| Method | Returns | Notes |
|---|---|---|
| `get_market_snapshot(timestamp, depth=5)` | `MarketSnapshot` | Public book state right now |
| `get_portfolio()` | `PortfolioSnapshot` | Your cash, position, PnL on this asset |
| `get_exposure()` | `ExposureSnapshot` | Your open-order exposure |
| `get_active_orders()` | `list[OrderSnapshot]` | Your resting orders (unspecified order) |
| `get_order(order_id)` | `OrderSnapshot` or `None` | One of your orders |
| `submit_limit_order(side, price, qty, timestamp)` | `ExecutionReport` | Rests if not marketable |
| `submit_market_order(side, qty, timestamp)` | `ExecutionReport` | Sweeps levels; unfilled rest is cancelled |
| `cancel_order(order_id)` | `CancelResult` | |
| `cancel_all_orders()` | `list[CancelResult]` | |
| `record_diagnostic(name, value)` | `None` | Finite float; saved to `diagnostics.csv` when recording |
| `get_trader_id()` | `int` | |
| `leg.asset` | `str` | Asset name |
| `leg.position_limit` | `int` | Max \|position + same-side open orders\| (200 in Round 1) |
| `leg.orders_sent`, `leg.risk_rejects` | `int` | Counters the referee reports |

Always pass the `timestamp` you received in `on_step`. Prices and quantities must be Python `int`s.

### 3.4 Data types (read-only snapshots; fetch fresh ones each time)

**`MarketSnapshot`**

- `best_bid`, `best_ask`, `spread`, `last_trade_price`: `int | None`
- `mid_price`: `float | None` (only when both sides exist)
- `imbalance`: `float | None` = (bid vol − ask vol) / total over the returned levels, in [−1, 1]
- `bids`, `asks`: `list[PriceLevel]`, best first; each has `.price`, `.quantity`
- `timestamp`

**`PortfolioSnapshot`**: `initial_cash`, `cash`, `position` (signed), `average_entry_price`, `realized_pnl`

**`ExposureSnapshot`**: `outstanding_buy_quantity`, `outstanding_sell_quantity`, `reserved_cash`, `active_order_count`

**`ExecutionReport`**: `order_id`, `accepted`, `status`, `filled_quantity`, `remaining_quantity`, `reject_reason`, `risk_reject_reason`, `fills` (each `.price`, `.quantity`, `.timestamp`). Accepted ≠ filled.

**`OrderSnapshot`**: `.order` (`.id`, `.side`, `.price`, `.quantity`, `.remaining_quantity`, `.status`, `.type`, `.timestamp`, `.filled_quantity`), `is_active`, `average_execution_price`, `reserved_cash`. The order ID is `snap.order.id`.

**Enums** (`import trading_core as tc`)

- `tc.Side.BUY`, `tc.Side.SELL`
- `tc.OrderStatus.NEW / ACCEPTED / RESTING / PARTIALLY_FILLED / FILLED / CANCELLED / REJECTED`
- `tc.RiskRejectReason.NONE / ORDER_QUANTITY_LIMIT / LONG_POSITION_LIMIT / SHORT_POSITION_LIMIT / ORDER_NOTIONAL_LIMIT / INSUFFICIENT_CASH / PRICE_COLLAR_VIOLATION / …`

### 3.5 Exchange mechanics you must design around

- **Integer ticks.** Tick = 1. That's ~1% of the price at 100 and ~0.5% at 200.
- **Price-time priority.** Trades happen at the **resting** order's price. Self-trades are allowed.
- **No fees, no latency.** The book you read is exactly what your order meets in the same activation.
- **No fill callbacks.** Others trade against your resting orders between your activations. Poll `get_portfolio()` / `get_active_orders()` on your next activation to see what happened.
- **Limited public data.** No trade tape, volumes or trader identities. Keep any history (EWMA, volatility, returns) yourself.
- **Risk checks**, in order. The first failure rejects (`report.accepted == False`); a rejection is not an exception.
  1. `qty ≤ max_order_quantity` (100)
  2. `position + outstanding_buys + qty ≤ position_limit` (and symmetrically for sells). **Open orders count.**
  3. `qty ≤ max_order_notional / risk_price` (100,000)
  4. Cash (buys only): `qty ≤ (cash − reserved_cash) / risk_price`
  5. Price collar (limit orders): `|price − ref| / ref ≤ 10%`, where ref = last trade price, else the initial price
- **Separate accounts.** Each asset has its own cash and limits; cash can't move between assets.

### 3.6 Bot rules

- Trade only through `self.legs`. Don't touch simulators, other agents, `F(t)`, or `referee` internals.
- No reaching into hidden state: no `gc`, `inspect`, `sys`, and no private `_attributes` of legs or the referee (your own `self._…` is fine).
- Randomness only from `self._rng`. No clocks, file or network I/O.
- Time budget per `on_step`: mean ≤ 2 ms and max ≤ 50 ms. Your **first** activation is excluded from the max (warm-up). If you're over budget, the seed is re-run once (results are identical; only timings change) and you forfeit the seed only if you're over budget both times.
- An uncaught exception loses the seed. Guard against `None` fields, empty book sides and rejections.
- Before an official run, each player reads the other's bot; `python -m referee.audit <bot>` flags suspicious code (§4.4). A deliberate breach loses the round.

### 3.7 Common patterns

```python
# position and open orders on one asset
p = leg.get_portfolio(); e = leg.get_exposure()
room_to_buy  = leg.position_limit - p.position - e.outstanding_buy_quantity
room_to_sell = leg.position_limit + p.position - e.outstanding_sell_quantity

# refresh quotes each activation (simple, but loses queue priority)
leg.cancel_all_orders()

# check what you got back
r = leg.submit_limit_order(tc.Side.BUY, price, qty, timestamp)
if not r.accepted:
    ...  # r.risk_reject_reason tells you why
```


## 4. Referee CLI

### 4.1 Run a match: `python -m referee.run`

| Flag | Meaning |
|---|---|
| `--round K` | Round number (required) |
| `--bot NAME=PATH` | Exactly two, with different names |
| `--seeds N` | Number of seeds (default 10) |
| `--seed-start S` | Practice: first seed (default 0) |
| `--events N` | Practice: shorter runs (not allowed in official mode) |
| `--params-seed N` | Practice: use one parameter draw for every seed (default: a fresh draw per seed) |
| `--commitments FILE` | Official mode: checks bot and nonce hashes |
| `--reveals FILE` | Official mode (required with `--commitments`): the revealed nonces; seeds and parameters are derived from them |
| `--record DIR` | Export each contestant's view per seed and asset |
| `--json FILE` | Write all results (including the drawn parameters) as JSON |

Examples:

```sh
# quick smoke test
python -m referee.run --round 1 --bot a=bots/example_bot.py --bot b=bots/example_bot.py --seeds 1 --events 500

# practice vs the dummy bot on 20 fresh seeds (each with its own parameter draw)
python -m referee.run --round 1 --bot samya=bots/samya_round1.py --bot dummy=bots/example_bot.py \
    --seeds 20 --seed-start 100

# same parameters on every seed, to compare seeds fairly
python -m referee.run --round 1 --bot samya=bots/samya_round1.py --bot dummy=bots/example_bot.py \
    --seeds 10 --params-seed 5

# practice with data export
python -m referee.run --round 1 --bot samya=bots/samya_round1.py --bot dummy=bots/example_bot.py \
    --seeds 3 --record results/practice --json results/practice/result.json

# official match
python -m referee.run --round 1 --bot samya=bots/samya_round1.py --bot ansh=bots/ansh_round1.py \
    --commitments commitments/round1.json --reveals reveals/round1.json \
    --record results/round1 --json results/round1/result.json
```

### 4.2 Reading the output

```
seed 0
  samya   total  8582.9  SHELLS: pnl 4353.4 pos 50 max|pos| 77  CORAL: ...  orders 2942 rejects 0 acts 736 step 0.03/0.2ms  pts 1.0
```

| Field | Meaning |
|---|---|
| `total` | Run PnL summed over assets |
| `pnl` / `pos` | Per-asset marked PnL and final position |
| max\|pos\| | Largest absolute position seen (checked every event) |
| `orders` / `rejects` | Orders you sent / how many were rejected |
| `acts` | How many times you were activated |
| `step a/b ms` | Mean / max `on_step` time (max excludes the first activation) |
| `pts` | Points for this seed (1, 0.5 or 0) |
| `timing rerun: …` | A bot was over budget, so the seed was re-run; both timings shown |
| `CRASH` / `OVER-BUDGET` | Forfeited seed (a traceback follows a crash) |

The summary shows points, mean PnL, sd, and mean/sd (a Sharpe-like ratio across seeds). The round winner is decided by points, then by mean PnL; if both are equal it's a tie. **After** the results, the run prints the model parameters that were drawn (one set for an official match, or one per seed in practice).

### 4.3 Commitments: `python -m referee.commit --name NAME --round K FILE`

Your commitment has two parts: the SHA-256 of your bot file, and the SHA-256 of a secret random **nonce**. The first run creates the nonce in `nonces/round<K>_<name>.txt` (git-ignored); later runs reuse it, so you can re-hash an edited bot without changing your nonce.

The procedure:
1. `python -m referee.commit --name samya --round 1 bots/samya_round1.py`
2. Paste the printed `{"bot": …, "nonce": …}` entry under your name in `commitments/round1.json`. Commit and push **only that file**.
3. When both commitments are in, push your bot file.
4. When both bots are pushed, put your nonce (the contents of your `nonces/…` file) under your name in `reveals/round1.json` and push it.
5. Read the other bot (and run `referee.audit` on it), then run the official match.

The official seeds and the hidden parameters are derived from **both nonces**. Neither player knows the other's nonce until both bots are fixed, so nobody can predict the seeds or tweak their file to get favourable ones.

Any edit to the bot after committing changes its hash, and the referee will refuse to run it. A nonce that doesn't match its hash is refused too.

### 4.4 Audit: `python -m referee.audit FILE [FILE …]`

Lists imports outside an allow-list (`trading_core`, `referee.bot_api`, `math`, `collections`, `dataclasses`, `typing`, `enum`, `statistics`, `bisect`, `heapq`, `itertools`, `functools`, `__future__`), private attributes on anything except `self`, dunder attributes, and names like `getattr`, `eval`, `open`. It only warns: read each warning in context and decide together.

### 4.5 Tests

`python -m unittest discover -s tests` runs the referee tests (parameter draws, regime timing, commit-reveal checks, determinism, timing rule, audit). Run them after any change to `referee/`.


## 5. Recorded data (`--record DIR`)

Layout: `DIR/seed<S>/<name>/<ASSET>/`. These are one contestant's own view: the public market, anonymised trades, and its own orders.

| File | Contents |
|---|---|
| `market.csv` | Every 10 events: best bid/ask, midpoint, spread, last trade, depth, imbalance |
| `executions.csv` | Trades (anonymised except your own side) |
| `portfolios.csv` | Your cash, position and PnL over time |
| `diagnostics.csv` | Whatever you logged with `record_diagnostic` |
| `config.json`, `summary.json` | Run metadata |

Analyse it with pandas:

```python
import pandas as pd
m = pd.read_csv("results/practice/seed0/samya/SHELLS/market.csv")
m.plot(x="event_index", y="midpoint")
```


## 6. Rounds and configuration

Rounds are defined in `referee/rounds.py`.

**`RoundConfig`**: `number`, `title`, `assets: list[AssetConfig]`, `events` (20,000), `time_step` (0.1), `bot_activation_prob` (1/28), `correlation` (matrix between the assets' shocks, or `None`).

**`AssetConfig`**: `name`, `initial_price`, `regimes`, `position_limit` (200), `initial_cash` (100,000), `signal_sigma` (`None` = no signal), `population` (a count of each background agent type).

**`RegimeSpec`** (`rounds.py`): `kind` = `"mr"` (mean-reverting: `mean`, `speed`) or `"rw"` (random walk: `drift`), plus `volatility`. Any numeric field can be a fixed number or a **`Range(lo, hi)`**. An asset's `regimes` is a list of `(start_event, RegimeSpec)`, which allows hidden regime switches.

**Hidden parameters.** The referee draws every `Range` uniformly, once per match, into a concrete `Regime` (`fundamentals.py`) using `draw_regimes(cfg, params_seed)`:
- **Official:** `params_seed` comes from both revealed nonces, so nobody (including whoever wrote the round) knows the values until after both bots are locked. One draw is used for all 10 seeds.
- **Practice:** each seed gets its own draw (`params_seed = seed`), or one fixed draw with `--params-seed N`.

The ranges are public and listed in each round's rules; the drawn values are printed only after the run. Estimate them from market data.

**Regime timing.** Events are numbered from 1. A regime with `start_event = k` drives the update of event `k` and every later event until the next regime starts, so the first regime must start at 1. A switch to an `mr` regime with `mean=None` anchors at the value reached after event `k−1`.

Per-step update with `dt = time_step` and shock `z ~ N(0,1)`:
- mr: `F ← F + speed·dt·(mean − F) + volatility·√dt·z`
- rw: `F ← F + drift·dt + volatility·√dt·z`
- `F` is floored at 1.


## 7. Background population (who you trade against)

| Agent | Behaviour | What it means for you |
|---|---|---|
| **NoiseTrader** | Each activation, at random: market buy/sell, limit buy/sell up to 5 ticks behind the best price, cancel, or idle. Size 1–10. | Uninformed flow; the source of spread profit |
| **InformedTrader** | Sees `F + N(0, 2²)`; trades at market if the edge is > 2 ticks. Size 1–10, capped at the best level. | Adverse selection: picks off stale quotes |
| **LiquidityProvider** | Each activation: cancels everything, quotes bid `floor(r−2)` / ask `ceil(r+2)` around `r = public fair value − 0.1·position`, 10 lots, inventory limit 50. | Sets the typical ~4-tick spread; your competition for passive flow |


## 8. Troubleshooting

| Symptom | Fix |
|---|---|
| `Could not import trading_core` | Run `bash build.sh`, and activate `.venv` |
| `Engine not found` | `git submodule update --init` |
| `must define class Bot(ChallengeBot)` | The class must be named `Bot` and subclass `ChallengeBot` |
| `does not match its commitment` | The bot changed after hashing; re-hash and re-commit |
| `revealed nonce does not match` | Copy your nonce exactly from `nonces/round<K>_<name>.txt` |
| `official mode needs --reveals` | Both nonces must be revealed before the official run |
| `has Windows (CRLF) line endings` | Save the bot with LF line endings, then re-hash |
| Push rejected: "would publish a private email" | `git config --global user.email "<id>+<user>@users.noreply.github.com"` (from github.com/settings/emails), then `git commit --amend --reset-author --no-edit` |
| Lots of `rejects` | Check `risk_reject_reason`: usually the position limit (open orders count!) or the price collar |
| Build is very slow | You're under `/mnt/c` or OneDrive; work in `~/` |

