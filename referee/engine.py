"""Locate the pinned TradingSystem engine and put it on sys.path.

Resolution order:
  1. $TRADINGSIM_ENGINE (path to a TradingSystem checkout)
  2. <repo>/engine (the git submodule)
Native module directory: $TRADINGSIM_BUILD, else <engine>/build/python.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def setup_engine_path() -> Path:
    engine = Path(os.environ.get("TRADINGSIM_ENGINE", REPO_ROOT / "engine")).resolve()
    build = Path(os.environ.get("TRADINGSIM_BUILD", engine / "build" / "python")).resolve()
    if not (engine / "python" / "simulator").is_dir():
        raise SystemExit(
            f"Engine not found at {engine}. Run `git submodule update --init` "
            "or set TRADINGSIM_ENGINE to a TradingSystem checkout."
        )
    for path in (str(build), str(engine / "python")):
        if path not in sys.path:
            sys.path.insert(0, path)
    try:
        import trading_core  # noqa: F401
    except ImportError as error:
        raise SystemExit(
            f"Could not import trading_core from {build} ({error}). Run ./build.sh first."
        ) from error
    return engine


setup_engine_path()
