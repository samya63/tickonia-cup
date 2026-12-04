# TradingSims Cup: general rules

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
