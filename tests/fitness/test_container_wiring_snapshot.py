"""Pins what the two container builders wire to what, so `src/bootstrap/container.py` can be
restructured without changing the result.

Each scenario builds the container from stub ports in its own process and compares the wiring
snapshot with the stored one in `tests/fitness/snapshots/`. Needs the project's dependencies.

    python -m unittest discover -s tests/fitness -p "test_container_wiring_snapshot.py" -v

When the wiring is meant to change, regenerate the stored snapshots and review the diff:

    UPDATE_WIRING_SNAPSHOTS=1 python -m unittest discover -s tests/fitness -p "test_container_wiring_snapshot.py"
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
SNAPSHOT_DIR = HERE / "snapshots"
MARKER = "WIRING_SNAPSHOT_JSON:"

SCENARIOS: tuple[tuple[str, str], ...] = tuple(
    (mode, scenario) for mode in ("sync", "async") for scenario in ("all", "no_use_cases", "none")
)


def _run_probe(mode: str, scenario: str) -> dict[str, str]:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    done = subprocess.run(
        [sys.executable, str(HERE / "container_wiring_probe.py"), mode, scenario],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    if done.returncode != 0 or MARKER not in done.stdout:
        raise AssertionError(
            f"probe {mode}/{scenario} failed (exit {done.returncode}):\n{done.stderr[-3000:]}"
        )
    return json.loads(done.stdout.split(MARKER, 1)[1])


class ContainerWiringSnapshot(unittest.TestCase):
    maxDiff = None

    def test_wiring_matches_stored_snapshots(self) -> None:
        update = os.environ.get("UPDATE_WIRING_SNAPSHOTS") == "1"
        for mode, scenario in SCENARIOS:
            with self.subTest(mode=mode, scenario=scenario):
                actual = _run_probe(mode, scenario)
                path = SNAPSHOT_DIR / f"container_wiring_{mode}_{scenario}.json"
                if update:
                    path.write_text(json.dumps(actual, indent=1, sort_keys=True) + "\n", encoding="utf-8")
                    continue
                self.assertTrue(path.exists(), f"missing stored snapshot {path.name}")
                expected = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(expected, actual)


if __name__ == "__main__":
    unittest.main()
