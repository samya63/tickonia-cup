"""Flag code in a bot that may break the rules. It only warns; you two decide.

    python -m referee.audit bots/ansh_round1.py

Looks for imports outside an allow-list (gc, inspect, sys, time, random, os ...
can reach hidden state, fake the timer or add unseeded randomness) and for
private attributes (`x._name`) on anything except `self`. Read every warning
in context: some are harmless.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ALLOWED_MODULES = {
    "__future__", "trading_core", "referee.bot_api", "math", "collections",
    "collections.abc", "dataclasses", "typing", "enum", "statistics", "bisect",
    "heapq", "itertools", "functools",
}
# Names that are dangerous even without an import.
SUSPECT_NAMES = {"__import__", "eval", "exec", "compile", "globals", "vars", "getattr",
                 "setattr", "open", "__builtins__", "__subclasses__", "__dict__"}


def audit(source: str, filename: str = "<bot>") -> list[str]:
    tree = ast.parse(source, filename)
    warnings: list[str] = []

    def warn(node: ast.AST, msg: str) -> None:
        warnings.append(f"{filename}:{getattr(node, 'lineno', '?')}: {msg}")

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name not in ALLOWED_MODULES:
                    warn(node, f"import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            module = "." * node.level + (node.module or "")
            if module not in ALLOWED_MODULES:
                warn(node, f"from {module} import ...")
        elif isinstance(node, ast.Attribute):
            if node.attr == "__init__":
                continue
            if node.attr.startswith("__") and node.attr.endswith("__"):
                warn(node, f"dunder attribute .{node.attr}")
            elif node.attr.startswith("_") and not (
                    isinstance(node.value, ast.Name) and node.value.id == "self"):
                warn(node, f"private attribute .{node.attr} on {ast.unparse(node.value)}")
        elif isinstance(node, ast.Name) and node.id in SUSPECT_NAMES:
            warn(node, f"uses {node.id}")
    return warnings


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args:
        raise SystemExit("usage: python -m referee.audit <bot file> [...]")
    total = 0
    for name in args:
        found = audit(Path(name).read_text(), name)
        total += len(found)
        print("\n".join(found) if found else f"{name}: no warnings")
    return 1 if total else 0


if __name__ == "__main__":
    raise SystemExit(main())
