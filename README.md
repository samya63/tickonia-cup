# TradingSims: Samya vs Ansh

A Prosperity-style bot-vs-bot challenge on the [TradingSystem](https://github.com/samya63/TradingSystem) engine, pinned at `v0.3.0`.

- Overall rules and round plan: `rules/README.md`
- Current round: `rules/round1.md`
- **Bot writer's manual:** `docs/TradingSims-Bot-Manual.pdf` (source: `docs/manual.md`): everything you need to write, test and submit a bot

## Setup (WSL/Linux)
```sh
git clone --recurse-submodules https://github.com/samya63/tickonia-cup
cd tickonia-cup
./build.sh                         # builds trading_core and runs a 500-event smoke test
. .venv/bin/activate
python -m unittest discover -s tests   # referee tests
```
The `engine` submodule is pinned to TradingSystem `v0.3.0` (`5075422`). If `git status` ever shows `engine` as modified, don't commit it.
To use an existing TradingSystem build instead of the submodule, set `TRADINGSIM_ENGINE=/path/to/TradingSystem` (and optionally `TRADINGSIM_BUILD=/path/to/dir/with/trading_core.so`).

## Layout
| Path | What |
|---|---|
| `referee/bot_api.py` | `ChallengeBot` (what your bot subclasses) and `Leg` (one account per asset) |
| `referee/market.py` | Runs one seed: one MarketSimulator per asset in lockstep, plus contestants |
| `referee/fundamentals.py` | Hidden-value models: correlated shocks across assets, regime switches |
| `referee/rounds.py` | Round definitions with public parameter ranges (add new rounds here) |
| `referee/run.py` | CLI: practice and official matches, scoring, report |
| `referee/commit.py` | Makes your commitment: bot hash + hash of a secret nonce |
| `referee/audit.py` | Flags suspicious code in a bot (imports, private attributes) |
| `tests/` | Referee tests |
| `bots/` | Bots (pushed only after both commitments are in) |
| `commitments/` | `roundN.json`: `{name: {"bot": sha256, "nonce": sha256}}` |
| `reveals/` | `roundN.json`: `{name: nonce}`, pushed after both bots |
| `nonces/` | Your local secret nonces (git-ignored) |
| `results/` | Exported per-contestant data (CSV ignored by git) |

## Practice
```sh
python -m referee.run --round 1 --bot me=bots/my_bot.py --bot dummy=bots/example_bot.py --seeds 5
python -m referee.run ... --record results/practice   # per-asset CSVs of your own view
python -m referee.run ... --params-seed 5              # same drawn parameters on every seed
```
Each practice seed draws its own model parameters from the round's ranges; they are printed after the run.

## How multi-asset works
Each asset has its own exchange (book, cash and risk limits), so there is no shared margin. On each global event, every asset's market moves once, then each bot is activated with probability `p` and can trade all its assets. Assets can be made to co-move through `RoundConfig.correlation`, and an asset can switch regime mid-run through its `regimes` schedule.
