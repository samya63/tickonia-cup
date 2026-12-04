"""Referee CLI.

Practice (any seeds you like):
    python -m referee.run --round 1 --bot samya=bots/samya_round1.py --bot ansh=bots/ansh_round1.py

Official match (seeds derived from both commitments, so nobody knows them in advance):
    python -m referee.run --round 1 --bot samya=bots/samya_round1.py --bot ansh=bots/ansh_round1.py \
        --commitments commitments/round1.json --record results/round1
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
from .rounds import ROUNDS


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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


def official_seeds(round_no: int, commitments: dict[str, str], n: int) -> list[int]:
    key = ":".join(f"{k}={commitments[k]}" for k in sorted(commitments))
    return [int(hashlib.sha256(f"{round_no}:{key}:{i}".encode()).hexdigest()[:15], 16) for i in range(n)]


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
        if args.events is not None:
            raise SystemExit("--events is not allowed in official mode")
        commitments = json.loads(args.commitments.read_text())
        for name, path in paths.items():
            if commitments.get(name) != file_sha256(path):
                raise SystemExit(f"{name}: {path} does not match its commitment")
        seeds = official_seeds(cfg.number, commitments, args.seeds)
        mode = "OFFICIAL"
    else:
        seeds = list(range(args.seed_start, args.seed_start + args.seeds))
        mode = "practice"

    classes = {name: load_bot(name, path) for name, path in paths.items()}
    a_name, b_name = list(classes)
    print(f"Round {cfg.number}: {cfg.title} [{mode}]  assets={[x.name for x in cfg.assets]}  "
          f"events={args.events or cfg.events}\n")

    points = {a_name: 0.0, b_name: 0.0}
    all_rows: list[dict] = []
    pnls: dict[str, list[float]] = {a_name: [], b_name: []}
    for seed in seeds:
        results = {r.name: r for r in run_seed(cfg, classes, seed, args.record, args.events)}
        pa, pb = seed_points(results[a_name], results[b_name])
        points[a_name] += pa
        points[b_name] += pb
        print(f"seed {seed}")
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

    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps({"round": cfg.number, "mode": mode, "seeds": seeds,
                                         "points": points, "winner": winner, "rows": all_rows},
                                        indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
