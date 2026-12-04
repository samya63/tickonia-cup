#!/usr/bin/env bash
# Build the pinned engine's Python module into engine/build/python.
# Needs: git, build-essential, cmake, python3, python3-dev, python3-venv (run in WSL/Linux).
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -f engine/CMakeLists.txt ]; then
  git submodule update --init
fi

python3 -m venv .venv
. .venv/bin/activate
python -m pip install -q -r engine/requirements-build.txt

cmake -S engine -B engine/build/python -DCMAKE_BUILD_TYPE=Release \
  -DTRADING_BUILD_PYTHON=ON -DPython_EXECUTABLE="$(command -v python)"
cmake --build engine/build/python --parallel

python -m referee.run --round 1 --bot a=bots/example_bot.py --bot b=bots/example_bot.py \
  --seeds 1 --events 500
echo "Build OK. Activate with: . .venv/bin/activate"
