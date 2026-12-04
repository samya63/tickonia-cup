"""Make your commitment for a round: a hash of your bot plus a hash of a secret nonce.

    python -m referee.commit --name samya --round 1 bots/samya_round1.py

The first run creates a random nonce in nonces/round<N>_<name>.txt (git-ignored;
keep it secret until both bots are pushed). Later runs reuse it, so you can
re-hash an edited bot without changing your nonce. Paste the printed entry
under your name in commitments/round<N>.json and push only that file.

Why a nonce: the official seeds and the hidden model parameters are derived from
both nonces. Whoever commits second can't predict them, so there is nothing to
gain by tweaking a bot file until its hash gives favourable seeds.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import secrets
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def nonce_path(round_no: int, name: str) -> Path:
    return REPO_ROOT / "nonces" / f"round{round_no}_{name}.txt"


def load_or_create_nonce(round_no: int, name: str) -> tuple[str, bool]:
    path = nonce_path(round_no, name)
    if path.exists():
        return path.read_text().strip(), False
    path.parent.mkdir(exist_ok=True)
    nonce = secrets.token_hex(32)
    path.write_text(nonce + "\n")
    return nonce, True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Print your commitment for a round")
    ap.add_argument("--name", required=True)
    ap.add_argument("--round", type=int, required=True)
    ap.add_argument("bot", type=Path)
    args = ap.parse_args(argv)

    data = args.bot.read_bytes()
    if b"\r\n" in data:
        raise SystemExit(f"{args.bot} has Windows (CRLF) line endings; save it with LF so the hash "
                         "matches the file git pushes")
    nonce, created = load_or_create_nonce(args.round, args.name)
    entry = {args.name: {"bot": sha256_hex(data), "nonce": sha256_hex(nonce.encode())}}
    print(("Created" if created else "Reusing") + f" nonce {nonce_path(args.round, args.name)} "
          "(keep it secret until both bots are pushed)")
    print(f"Put this in commitments/round{args.round}.json:")
    print(json.dumps(entry, indent=2)[1:-1].strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
