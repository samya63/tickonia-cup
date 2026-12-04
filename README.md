# TradingSims: Samya vs Ansh

A Prosperity-style bot-vs-bot challenge on the [TradingSystem](https://github.com/samya63/TradingSystem) engine, pinned at `v0.3.0`.

- Overall rules and round plan: `rules/README.md`
- Current round: `rules/round1.md`

## Setup (WSL/Linux)
```sh
git submodule add https://github.com/samya63/TradingSystem.git engine   # once, by the repo owner
cd engine && git checkout v0.3.0 && cd ..
./build.sh                         # builds trading_core and runs a 500-event smoke test
. .venv/bin/activate
```
To use an existing TradingSystem build instead of the submodule, set `TRADINGSIM_ENGINE=/path/to/TradingSystem` (and optionally `TRADINGSIM_BUILD=/path/to/dir/with/trading_core.so`).

## Layout
| Path | What |
|---|---|
| `referee/bot_api.py` | `ChallengeBot` (what your bot subclasses) and `Leg` (one account per asset) |
| `referee/market.py` | Runs one seed: one MarketSimulator per asset in lockstep, plus contestants |
| `referee/fundamentals.py` | Hidden-value models: correlated shocks across assets, regime switches |
| `referee/rounds.py` | Round definitions (add new rounds here) |
| `referee/run.py` | CLI: practice and official matches, scoring, report |
| `referee/commit.py` | Prints a bot file's SHA-256 for commit-then-reveal |
| `bots/` | Bots (pushed only after both commitments are in) |
| `commitments/` | `roundN.json`: `{name: sha256}` |
| `results/` | Exported per-contestant data (CSV ignored by git) |

## Practice
```sh
python -m referee.run --round 1 --bot me=bots/my_bot.py --bot dummy=bots/example_bot.py --seeds 5
python -m referee.run ... --record results/practice   # per-asset CSVs of your own view
```

## How multi-asset works
Each asset has its own exchange (book, cash and risk limits), so there is no shared margin. On each global event, every asset's market moves once, then each bot is activated with probability `p` and can trade all its assets. Assets can be made to co-move through `RoundConfig.correlation`, and an asset can switch regime mid-run through its `regimes` schedule.
