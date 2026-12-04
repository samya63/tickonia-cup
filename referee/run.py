"""Referee CLI.

Practice (any seeds you like):
    python -m referee.run --round 1 --bot samya=bots/samya_round1.py --bot ansh=bots/ansh_round1.py

Official match (seeds and model parameters derived from both revealed nonces):
    python -m referee.run --round 1 --bot samya=bots/samya_round1.py --bot ansh=bots/ansh_round1.py \
        --commitments commitments/round1.json --reveals reveals/round1.json --record results/round1

Practice draws fresh model parameters for every seed (from the ranges in rounds.py);
--params-seed N fixes one draw for all seeds instead.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import statistics
import sys
from pathlib import Path

from . import engine  # noqa: F401

from .bot_api import ChallengeBot
from .market import ContestantResult, run_seed
from .rounds import ROUNDS, RoundConfig, draw_regimes


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_official(commitments: dict, reveals: dict, paths: dict[str, Path]) -> None:
    """Exit unless every bot file and every nonce matches its commitment."""
    for name, path in paths.items():
        entry = commitments.get(name)
        if not isinstance(entry, dict) or not entry.get("bot") or not entry.get("nonce"):
            raise SystemExit(f"{name}: no complete commitment (need 'bot' and 'nonce' hashes)")
        if file_sha256(path) != entry["bot"]:
            raise SystemExit(f"{name}: {path} does not match its commitment")
        nonce = reveals.get(name)
        if not isinstance(nonce, str) or not nonce:
            raise SystemExit(f"{name}: nonce not revealed yet")
        if hashlib.sha256(nonce.encode()).hexdigest() != entry["nonce"]:
            raise SystemExit(f"{name}: revealed nonce does not match its commitment")


def load_bot(name: str, path: Path) -> type:
    spec = importlib.util.spec_from_file_location(f"contestant_{name}", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    bot = getattr(module, "Bot", None)
    if not (isinstance(bot, type) and issubclass(bot, ChallengeBot)):
        raise SystemExit(f"{path} must define `class Bot(ChallengeBot)`")
    return bot


def _nonce_key(reveals: dict[str, str]) -> str:
    return ":".join(f"{k}={reveals[k]}" for k in sorted(reveals))


def official_seeds(round_no: int, reveals: dict[str, str], n: int) -> list[int]:
    """Seeds from both revealed nonces: unknowable until both players reveal."""
    key = _nonce_key(reveals)
    return [int(hashlib.sha256(f"seed:{round_no}:{key}:{i}".encode()).hexdigest()[:15], 16)
            for i in range(n)]


def official_params_seed(round_no: int, reveals: dict[str, str]) -> str:
    return hashlib.sha256(f"params:{round_no}:{_nonce_key(reveals)}".encode()).hexdigest()


def run_timed_seed(cfg: RoundConfig, classes: dict[str, type], seed: int, regimes, record, events):
    """Run a seed; if a bot is over the time budget, run it once more and forfeit only if
    it is over budget both times. The rerun must reproduce the PnL exactly."""
    results = {r.name: r for r in run_seed(cfg, classes, seed, regimes, record, events)}
    if not any(r.over_budget and not r.crashed for r in results.values()):
        return results, None
    rerun = {r.name: r for r in run_seed(cfg, classes, seed, regimes, None, events)}
    for name, r in results.items():
        if r.pnl != rerun[name].pnl:
            raise SystemExit(f"seed {seed}: rerun PnL differs for {name}: the run is not "
                             "deterministic (a bot using randomness other than self._rng?)")
    note = []
    for name, r in results.items():
        if r.over_budget:
            note.append(f"{name} over budget ({r.mean_step_ms:.2f}/{r.max_step_ms:.1f}ms), rerun "
                        f"{rerun[name].mean_step_ms:.2f}/{rerun[name].max_step_ms:.1f}ms")
            r.over_budget = rerun[name].over_budget
    return results, "; ".join(note)


def describe_regimes(cfg: RoundConfig, regimes) -> list[str]:
    lines = []
    for asset in cfg.assets:
        for start, reg in regimes[asset.name]:
            if reg.kind == "mr":
                lines.append(f"  {asset.name} from event {start}: mean-reverting, volatility "
                             f"{reg.volatility:.3f}, mean {reg.mean:.2f}, speed {reg.speed:.3f}")
            else:
                lines.append(f"  {asset.name} from event {start}: random walk, volatility "
                             f"{reg.volatility:.3f}, drift {reg.drift:.3f}")
    return lines


def seed_points(a: ContestantResult, b: ContestantResult) -> tuple[float, float]:
    if a.forfeited or b.forfeited:
        if a.forfeited and b.forfeited:
            return 0.5, 0.5
        return (0.0, 1.0) if a.forfeited else (1.0, 0.0)
    if abs(a.total_pnl - b.total_pnl) < 1e-9:
        return 0.5, 0.5
    return (1.0, 0.0) if a.total_pnl > b.total_pnl else (0.0, 1.0)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="TradingSims referee")
    ap.add_argument("--round", type=int, required=True)
    ap.add_argument("--bot", action="append", required=True, metavar="NAME=PATH",
                    help="exactly two, e.g. --bot samya=bots/samya_round1.py")
    ap.add_argument("--seeds", type=int, default=10, help="number of seeds")
    ap.add_argument("--seed-start", type=int, default=0, help="practice: first seed")
    ap.add_argument("--commitments", type=Path, help="official mode: commitments JSON")
    ap.add_argument("--reveals", type=Path, help="official mode: revealed nonces JSON")
    ap.add_argument("--params-seed", type=int, help="practice: one parameter draw for all seeds")
    ap.add_argument("--events", type=int, help="override event count (practice only)")
    ap.add_argument("--record", type=Path, help="export each contestant's view here")
    ap.add_argument("--json", type=Path, help="write the results as JSON")
    args = ap.parse_args(argv)

    if args.round not in ROUNDS:
        raise SystemExit(f"unknown round {args.round}; have {sorted(ROUNDS)}")
    cfg = ROUNDS[args.round]
    pairs = [b.split("=", 1) for b in args.bot]
    if len(pairs) != 2 or any(len(p) != 2 for p in pairs) or pairs[0][0] == pairs[1][0]:
        raise SystemExit("give exactly two --bot NAME=PATH with different names")
    paths = {name: Path(path) for name, path in pairs}

    if args.commitments:
        if args.events is not None or args.params_seed is not None:
            raise SystemExit("--events and --params-seed are not allowed in official mode")
        if args.reveals is None:
            raise SystemExit("official mode needs --reveals (both nonces)")
        commitments = json.loads(args.commitments.read_text())
        reveals = {k: v for k, v in json.loads(args.reveals.read_text()).items() if k in paths}
        verify_official(commitments, reveals, paths)
        seeds = official_seeds(cfg.number, reveals, args.seeds)
        official_regimes = draw_regimes(cfg, official_params_seed(cfg.number, reveals))
        regimes_for = lambda seed: official_regimes  # noqa: E731  one draw for the whole match
        mode = "OFFICIAL"
    else:
        if args.reveals is not None:
            raise SystemExit("--reveals needs --commitments")
        seeds = list(range(args.seed_start, args.seed_start + args.seeds))
        if args.params_seed is not None:
            fixed = draw_regimes(cfg, args.params_seed)
            regimes_for = lambda seed: fixed  # noqa: E731
        else:
            regimes_for = lambda seed: draw_regimes(cfg, seed)  # noqa: E731
        mode = "practice"

    classes = {name: load_bot(name, path) for name, path in paths.items()}
    a_name, b_name = list(classes)
    print(f"Round {cfg.number}: {cfg.title} [{mode}]  assets={[x.name for x in cfg.assets]}  "
          f"events={args.events or cfg.events}\n")

    points = {a_name: 0.0, b_name: 0.0}
    all_rows: list[dict] = []
    pnls: dict[str, list[float]] = {a_name: [], b_name: []}
    drawn: dict[int, list[str]] = {}
    for seed in seeds:
        regimes = regimes_for(seed)
        drawn[seed] = describe_regimes(cfg, regimes)
        results, rerun_note = run_timed_seed(cfg, classes, seed, regimes, args.record, args.events)
        pa, pb = seed_points(results[a_name], results[b_name])
        points[a_name] += pa
        points[b_name] += pb
        print(f"seed {seed}")
        if rerun_note:
            print(f"  timing rerun: {rerun_note}")
        for name, pt in ((a_name, pa), (b_name, pb)):
            r = results[name]
            pnls[name].append(r.total_pnl)
            per_asset = "  ".join(
                f"{k}: pnl {r.pnl[k]:9.1f} pos {r.final_position[k]:5d} max|pos| {r.max_abs_position.get(k, 0):4d}"
                for k in r.pnl)
            flag = " CRASH" if r.crashed else (" OVER-BUDGET" if r.over_budget else "")
            print(f"  {name:<10} total {r.total_pnl:10.1f}  {per_asset}  orders {r.orders_sent} "
                  f"rejects {r.risk_rejects} acts {r.activations} step {r.mean_step_ms:.2f}/"
                  f"{r.max_step_ms:.1f}ms  pts {pt}{flag}")
            if r.crashed:
                print("    " + r.crashed.strip().replace("\n", "\n    "))
            all_rows.append({"seed": seed, "points": pt, **r.__dict__, "total_pnl": r.total_pnl})

    print("\n=== Result ===")
    for name in (a_name, b_name):
        xs = pnls[name]
        sd = statistics.pstdev(xs) if len(xs) > 1 else 0.0
        print(f"{name:<10} points {points[name]:4.1f}  mean PnL {statistics.mean(xs):9.1f}  "
              f"sd {sd:8.1f}  mean/sd {statistics.mean(xs) / sd if sd else float('nan'):6.2f}")
    if points[a_name] != points[b_name]:
        winner = max(points, key=points.get)
    else:
        ma, mb = statistics.mean(pnls[a_name]), statistics.mean(pnls[b_name])
        winner = a_name if ma > mb else b_name if mb > ma else "tie"
        print("(points tied: decided by mean PnL)")
    print(f"Round winner: {winner}")

    print("\nModel parameters drawn:")
    distinct = {tuple(v) for v in drawn.values()}
    if len(distinct) == 1:
        print("\n".join(next(iter(distinct))))
    else:
        for seed, lines in drawn.items():
            print(f" seed {seed}:\n" + "\n".join(lines))

    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps({"round": cfg.number, "mode": mode, "seeds": seeds,
                                         "points": points, "winner": winner, "rows": all_rows,
                                         "parameters": {str(k): v for k, v in drawn.items()}},
                                        indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
