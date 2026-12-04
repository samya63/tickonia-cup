"""Referee tests. Run from the repo root:  python -m unittest discover -s tests -v"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import tempfile
import time
import unittest
from pathlib import Path

from referee import engine  # noqa: F401  (sets sys.path)

import trading_core as tc

from referee.audit import audit
from referee.bot_api import ChallengeBot
from referee.fundamentals import BusDriven, Regime, ShockBus
from referee.market import run_seed
from referee.rounds import ROUNDS, Range, draw_regimes
from referee.run import (main, official_params_seed, official_seeds, run_timed_seed,
                         verify_official)

ROUND1 = ROUNDS[1]
SHORT = dataclasses.replace(ROUND1, events=600)
EVERY_EVENT = dataclasses.replace(ROUND1, events=300, bot_activation_prob=1.0)


class Joiner(ChallengeBot):
    """Joins the best bid and ask with 5 lots on every asset, re-quoting each activation."""

    def on_step(self, timestamp: int) -> None:
        for leg in self.legs.values():
            leg.cancel_all_orders()
            m = leg.get_market_snapshot(timestamp)
            if m.best_bid is not None:
                leg.submit_limit_order(tc.Side.BUY, m.best_bid, 5, timestamp)
            if m.best_ask is not None:
                leg.submit_limit_order(tc.Side.SELL, m.best_ask, 5, timestamp)


class Idle(ChallengeBot):
    def on_step(self, timestamp: int) -> None:
        return None


class SlowFirst(ChallengeBot):
    def __init__(self, legs, seed):
        super().__init__(legs, seed)
        self.calls = 0

    def on_step(self, timestamp: int) -> None:
        self.calls += 1
        if self.calls == 1:
            time.sleep(0.06)


class SlowOften(SlowFirst):
    def on_step(self, timestamp: int) -> None:
        self.calls += 1
        if self.calls % 100 == 0:
            time.sleep(0.06)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class TestParameters(unittest.TestCase):
    def test_draw_is_reproducible_and_in_range(self):
        a, b = draw_regimes(ROUND1, 7), draw_regimes(ROUND1, 7)
        self.assertEqual(a, b)
        self.assertNotEqual(a, draw_regimes(ROUND1, 8))
        for asset in ROUND1.assets:
            for (start, spec), (start2, reg) in zip(asset.regimes, a[asset.name]):
                self.assertEqual(start, start2)
                for f in ("volatility", "mean", "speed", "drift"):
                    p, v = getattr(spec, f), getattr(reg, f)
                    if isinstance(p, Range):
                        self.assertTrue(p.lo <= v <= p.hi, (asset.name, f, v))
                    else:
                        self.assertEqual(p, v)

    def test_regime_starts_at_its_event(self):
        # rw with drift 1/unit time from event 1, then flat from event 5; dt = 1.
        bus = ShockBus(["X"], None, seed=0)
        model = BusDriven("X", bus, 100.0, [(1, Regime("rw", 0.0, drift=1.0)),
                                            (5, Regime("rw", 0.0))])
        values = [model.step(1.0) for _ in range(8)]
        self.assertEqual(values, [101, 102, 103, 104, 104, 104, 104, 104])

    def test_bad_schedules_raise_value_error(self):
        bus = ShockBus(["X"], None, seed=0)
        for regimes in ([], [(0, Regime("rw", 1.0))], [(1, Regime("rw", 1.0)), (1, Regime("rw", 1.0))]):
            with self.assertRaises(ValueError):
                BusDriven("X", bus, 100.0, regimes)


class TestOfficial(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.bots = {}
        for name in ("samya", "ansh"):
            path = self.tmp / f"{name}.py"
            path.write_text(f"# {name}\n")
            self.bots[name] = path
        self.reveals = {"samya": "a" * 64, "ansh": "b" * 64}
        self.commitments = {n: {"bot": sha(p.read_bytes()), "nonce": sha(self.reveals[n].encode())}
                            for n, p in self.bots.items()}

    def test_valid_commitments_pass(self):
        verify_official(self.commitments, self.reveals, self.bots)

    def test_changed_bot_or_nonce_or_missing_reveal_fails(self):
        self.bots["ansh"].write_text("# ansh \n")
        with self.assertRaises(SystemExit):
            verify_official(self.commitments, self.reveals, self.bots)
        self.bots["ansh"].write_text("# ansh\n")
        with self.assertRaises(SystemExit):
            verify_official(self.commitments, {**self.reveals, "samya": "c" * 64}, self.bots)
        with self.assertRaises(SystemExit):
            verify_official(self.commitments, {"samya": self.reveals["samya"]}, self.bots)

    def test_seeds_and_params_depend_on_both_nonces(self):
        s = official_seeds(1, self.reveals, 10)
        self.assertEqual(s, official_seeds(1, dict(reversed(list(self.reveals.items()))), 10))
        self.assertEqual(len(set(s)), 10)
        other = {**self.reveals, "ansh": "d" * 64}
        self.assertNotEqual(s, official_seeds(1, other, 10))
        self.assertNotEqual(official_params_seed(1, self.reveals), official_params_seed(1, other))

    def test_official_needs_reveals(self):
        cpath = self.tmp / "c.json"
        cpath.write_text(json.dumps(self.commitments))
        with self.assertRaises(SystemExit):
            main(["--round", "1", "--bot", f"samya={self.bots['samya']}",
                  "--bot", f"ansh={self.bots['ansh']}", "--commitments", str(cpath)])


class TestMatch(unittest.TestCase):
    def test_deterministic_and_trades(self):
        regimes = draw_regimes(SHORT, 3)
        bots = {"a": Joiner, "b": Idle}
        r1 = run_seed(SHORT, bots, 3, regimes)
        r2 = run_seed(SHORT, bots, 3, regimes)
        self.assertEqual([r.pnl for r in r1], [r.pnl for r in r2])
        joiner = r1[0]
        self.assertGreater(joiner.orders_sent, 0)
        self.assertIsNone(joiner.crashed)
        for asset, pos in joiner.final_position.items():
            self.assertGreaterEqual(joiner.max_abs_position.get(asset, 0), abs(pos))

    def test_legs_know_their_position_limit(self):
        seen = {}

        class Peek(ChallengeBot):
            def on_step(self, timestamp):
                seen.update({a: leg.position_limit for a, leg in self.legs.items()})

        run_seed(EVERY_EVENT, {"a": Peek, "b": Idle}, 0, draw_regimes(EVERY_EVENT, 0), events=5)
        self.assertEqual(seen, {"SHELLS": 200, "CORAL": 200})

    def test_slow_first_activation_is_not_flagged(self):
        regimes = draw_regimes(EVERY_EVENT, 0)
        results, _ = run_timed_seed(EVERY_EVENT, {"a": SlowFirst, "b": Idle}, 0, regimes, None, None)
        self.assertFalse(results["a"].over_budget)

    def test_repeatedly_slow_bot_is_flagged_after_rerun(self):
        regimes = draw_regimes(EVERY_EVENT, 0)
        results, note = run_timed_seed(EVERY_EVENT, {"a": SlowOften, "b": Idle}, 0, regimes, None, None)
        self.assertTrue(results["a"].over_budget)
        self.assertFalse(results["b"].over_budget)
        self.assertIn("rerun", note)


class TestAudit(unittest.TestCase):
    def test_flags_and_passes(self):
        bad = "import gc\nimport time\nclass Bot:\n    def f(self, leg):\n        return leg._gateway\n"
        found = "\n".join(audit(bad))
        for needle in ("import gc", "import time", "._gateway"):
            self.assertIn(needle, found)
        good = Path(__file__).resolve().parent.parent / "bots" / "example_bot.py"
        self.assertEqual(audit(good.read_text()), [])


if __name__ == "__main__":
    unittest.main()
