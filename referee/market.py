"""Run one seed of a round: N lockstep single-asset markets plus two contestant bots.

Per global event t:
  1. the shock bus draws this event's shocks;
  2. every asset's MarketSimulator steps once (moves F, one background agent acts);
  3. each contestant, in a seeded random order, is activated with probability p.
     Before activation it receives private signals on assets that have them.
"""
from __future__ import annotations

import gc
import math
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from random import Random

from . import engine  # noqa: F401

import trading_core as tc
from agents import InformedTrader, LiquidityProvider, NoiseTrader
from simulator import MarketRecorder, MarketSimulator, RecorderConfig, SimulatorConfig

from .bot_api import ChallengeBot, Leg
from .fundamentals import BusDriven, Regime, ShockBus
from .rounds import RoundConfig

_POPULATION = {"NoiseTrader": NoiseTrader, "InformedTrader": InformedTrader,
               "LiquidityProvider": LiquidityProvider}
LEG_WEIGHT = 2.0 ** -40          # legs are never meaningfully scheduled
MEAN_BUDGET_S = 0.002
MAX_BUDGET_S = 0.050


@dataclass
class ContestantResult:
    name: str
    pnl: dict[str, float] = field(default_factory=dict)
    final_position: dict[str, int] = field(default_factory=dict)
    max_abs_position: dict[str, int] = field(default_factory=dict)
    risk_rejects: int = 0
    orders_sent: int = 0
    activations: int = 0
    mean_step_ms: float = 0.0
    max_step_ms: float = 0.0
    crashed: str | None = None
    over_budget: bool = False

    @property
    def total_pnl(self) -> float:
        return sum(self.pnl.values())

    @property
    def forfeited(self) -> bool:
        return self.crashed is not None or self.over_budget


@dataclass
class _Contestant:
    name: str
    trader_id: int
    bot: ChallengeBot | None
    legs: dict[str, Leg]
    result: ContestantResult
    step_times: list[float] = field(default_factory=list)


def run_seed(cfg: RoundConfig, bot_classes: dict[str, type], seed: int,
             regimes: dict[str, list[tuple[int, Regime]]],
             record_dir: Path | None = None, events: int | None = None) -> list[ContestantResult]:
    """Run one seed with concrete regimes (see rounds.draw_regimes). Deterministic
    in (cfg, bots, seed, regimes); only the step timings vary between runs."""
    gc.collect()
    rng = Random(f"referee:{cfg.number}:{seed}")
    names = list(bot_classes)
    ids = [1001, 1002]
    rng.shuffle(ids)

    bus = ShockBus([a.name for a in cfg.assets], cfg.correlation, rng.getrandbits(63))
    sims: dict[str, MarketSimulator] = {}
    recorders: dict[str, MarketRecorder] = {}
    contestants = [_Contestant(n, ids[i], None, {}, ContestantResult(n)) for i, n in enumerate(names)]

    for asset in cfg.assets:
        limits = tc.RiskLimits()
        limits.max_long_position = asset.position_limit
        limits.max_short_position = asset.position_limit
        sim_seed = rng.getrandbits(63)
        sim = MarketSimulator(
            SimulatorConfig(seed=sim_seed, time_step=cfg.time_step,
                            initial_reference_price=asset.initial_price, risk_limits=limits),
            lambda s, a=asset: BusDriven(a.name, bus, a.initial_price, regimes[a.name], seed=s),
        )
        if record_dir is not None:
            recorders[asset.name] = MarketRecorder(RecorderConfig())
            recorders[asset.name].attach(sim)
        tid = 1
        for cls_name, count in asset.population.items():
            kwargs = ({"reference_price": asset.initial_price}
                      if cls_name in ("NoiseTrader", "LiquidityProvider") else None)
            for _ in range(count):
                sim.add_agent(tid, _POPULATION[cls_name], asset.initial_cash, agent_kwargs=kwargs)
                tid += 1
        for c in contestants:
            c.legs[asset.name] = sim.add_agent(
                c.trader_id, Leg, asset.initial_cash,
                agent_kwargs={"asset": asset.name, "position_limit": asset.position_limit},
                activation_weight=LEG_WEIGHT,
            )
        sim.start()
        sims[asset.name] = sim

    for c in contestants:
        try:
            c.bot = bot_classes[c.name](c.legs, rng.getrandbits(63))
        except Exception:
            c.result.crashed = "constructor: " + traceback.format_exc(limit=3)

    signal_rngs = {(c.name, a.name): Random(rng.getrandbits(63)) for c in contestants for a in cfg.assets}
    n_events = cfg.events if events is None else events

    for t in range(1, n_events + 1):
        bus.advance()
        for sim in sims.values():
            sim.step()
        order = contestants[:]
        rng.shuffle(order)
        for c in order:
            if rng.random() >= cfg.bot_activation_prob or c.result.crashed or c.bot is None:
                continue
            _activate(c, cfg, sims, signal_rngs, t)
        for c in contestants:  # every event: resting orders can fill whenever a local acts
            for name, leg in c.legs.items():
                pos = abs(leg.get_portfolio().position)
                if pos > c.result.max_abs_position.get(name, 0):
                    c.result.max_abs_position[name] = pos

    for c in contestants:
        r = c.result
        for asset in cfg.assets:
            p = sims[asset.name].get_portfolio(c.trader_id)
            f = sims[asset.name].fundamental_value
            r.pnl[asset.name] = p.cash - p.initial_cash + p.position * f
            r.final_position[asset.name] = p.position
            leg = c.legs[asset.name]
            r.risk_rejects += leg.risk_rejects
            r.orders_sent += leg.orders_sent
        if c.step_times:
            # The max ignores the first activation, which carries one-off warm-up costs.
            timed_max = max(c.step_times[1:], default=0.0)
            r.mean_step_ms = 1000 * sum(c.step_times) / len(c.step_times)
            r.max_step_ms = 1000 * timed_max
            r.over_budget = (sum(c.step_times) / len(c.step_times) > MEAN_BUDGET_S
                             or timed_max > MAX_BUDGET_S)
        r.activations = len(c.step_times)

    if record_dir is not None:
        for asset_name, recorder in recorders.items():
            recorder.detach()
            for c in contestants:
                recorder.export_trader(record_dir / f"seed{seed}" / c.name / asset_name, c.trader_id)
    return [c.result for c in contestants]


def _activate(c: _Contestant, cfg: RoundConfig, sims: dict[str, MarketSimulator],
              signal_rngs: dict[tuple[str, str], Random], t: int) -> None:
    start = time.perf_counter()
    try:
        for asset in cfg.assets:
            if asset.signal_sigma is not None:
                f = sims[asset.name].fundamental_value
                signal = f + asset.signal_sigma * signal_rngs[(c.name, asset.name)].gauss(0.0, 1.0)
                if math.isfinite(signal):
                    c.bot.receive_signal(asset.name, signal, t)
        c.bot.on_step(t)
    except Exception:
        c.result.crashed = f"event {t}: " + traceback.format_exc(limit=5)
    finally:
        c.step_times.append(time.perf_counter() - start)
