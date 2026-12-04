"""Print the SHA-256 commitment of a bot file.

    python -m referee.commit bots/samya_round1.py
Put the hash in commitments/roundN.json under your name, push, and only push
the bot file itself once both hashes are in.
"""
import hashlib
import sys
from pathlib import Path

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m referee.commit <bot file>")
    print(hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest())
