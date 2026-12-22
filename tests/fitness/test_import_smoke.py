"""Imports every module under `src/` and `sidecars/`, so a moved or renamed module that still
has a stale import somewhere fails here instead of at runtime.

Needs the project's dependencies installed. Run from the repository root:

    python -m unittest discover -s tests/fitness -p "test_import_smoke.py" -v
"""

from __future__ import annotations

import importlib
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _all_module_names() -> list[str]:
    names: set[str] = set()
    for base in ("src", "sidecars"):
        for path in (REPO_ROOT / base).rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            parts = list(path.relative_to(REPO_ROOT).with_suffix("").parts)
            if parts[-1] == "__init__":
                parts.pop()
            names.add(".".join(parts))
    return sorted(names)


class ImportSmoke(unittest.TestCase):
    def test_every_module_imports(self) -> None:
        failures: list[str] = []
        for name in _all_module_names():
            try:
                importlib.import_module(name)
            except BaseException as exc:  # noqa: BLE001 - report every failure, of any kind
                failures.append(f"{name}: {type(exc).__name__}: {exc}")
        self.assertEqual([], failures, "\n" + "\n".join(failures))


if __name__ == "__main__":
    unittest.main()
