"""Every source file belongs to exactly one business module in docs/module_map.toml (stdlib only).

Run from the repository root:

    python3 -m unittest discover -s tests/fitness -p "test_module_map.py" -v

The map lists, per module, folders (ending in "/", meaning everything under them) and single files.
A file belongs to the most specific entry that matches it. The test fails when:

- a file under src/ or web/src/ matches no entry (a new file was added without placing it);
- the same entry is listed under two modules;
- an entry matches no file (a file or folder was moved or deleted and the map was not updated).

`__init__.py` files and `web/src` files that are not .ts/.tsx are not checked.
"""

from __future__ import annotations

import tomllib
import unittest
from collections.abc import Iterator
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
MAP_PATH = REPO_ROOT / "docs" / "module_map.toml"


def load_entries() -> dict[str, str]:
    """Returns entry -> module for every src and web entry in the map."""
    data = tomllib.loads(MAP_PATH.read_text(encoding="utf-8"))
    entries: dict[str, str] = {}
    duplicates: list[str] = []
    for module, spec in data.items():
        for entry in [*spec.get("src", []), *spec.get("web", [])]:
            if entry in entries:
                duplicates.append(f"{entry} ({entries[entry]}, {module})")
            entries[entry] = module
    if duplicates:
        raise AssertionError("Entries listed under more than one module:\n  " + "\n  ".join(duplicates))
    return entries


def iter_source_files() -> Iterator[str]:
    for path in (REPO_ROOT / "src").rglob("*.py"):
        if path.name != "__init__.py":
            yield path.relative_to(REPO_ROOT).as_posix()
    for path in (REPO_ROOT / "web" / "src").rglob("*"):
        if path.suffix in (".ts", ".tsx"):
            yield path.relative_to(REPO_ROOT).as_posix()


def owning_entry(rel_path: str, entries: dict[str, str]) -> str | None:
    matches = [e for e in entries if rel_path == e or (e.endswith("/") and rel_path.startswith(e))]
    return max(matches, key=len) if matches else None


class ModuleMapTest(unittest.TestCase):
    def test_every_file_has_one_module_and_every_entry_is_used(self) -> None:
        entries = load_entries()
        unplaced: list[str] = []
        used: set[str] = set()
        for rel_path in sorted(iter_source_files()):
            entry = owning_entry(rel_path, entries)
            if entry is None:
                unplaced.append(rel_path)
            else:
                used.add(entry)
        stale = sorted(set(entries) - used)
        problems = []
        if unplaced:
            problems.append("Files in no module (add them to docs/module_map.toml):\n  " + "\n  ".join(unplaced))
        if stale:
            problems.append("Entries that match no file (update docs/module_map.toml):\n  " + "\n  ".join(stale))
        self.assertFalse(problems, "\n\n".join(problems))

    def test_every_module_is_described_in_modules_doc(self) -> None:
        data = tomllib.loads(MAP_PATH.read_text(encoding="utf-8"))
        doc = (REPO_ROOT / "docs" / "modules.md").read_text(encoding="utf-8")
        missing = [f"{key} ({spec['title']})" for key, spec in data.items() if f"`{key}`" not in doc]
        self.assertFalse(missing, "Modules missing from docs/modules.md: " + ", ".join(missing))


if __name__ == "__main__":
    unittest.main()
