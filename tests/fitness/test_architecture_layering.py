"""Layering rules of the codebase, checked from the source text (stdlib only, no imports run).

Run from the repository root:

    python3 -m unittest discover -s tests/fitness -p "test_architecture_layering.py" -v

The layers, lowest first. A module may import its own layer and any layer listed before it,
and nothing after it:

    kernel.root     src/core/shared_kernel/*.py        shared by both sides
    kernel.supply   src/core/shared_kernel/supply/     catalog-side contracts
    kernel.demand   src/core/shared_kernel/demand/     quotation-side contracts
    systems         src/core/systems/
    contexts        src/core/contexts/
    ports           src/core/ports/
    use_cases       src/core/use_cases/
    driven          src/adapters/driven/
    driving         src/adapters/driving/
    bootstrap       src/bootstrap/

Extra rules: `kernel.supply` and `kernel.demand` never import each other, `driven` and
`driving` never import each other, a bounded context never imports another bounded context,
and nothing under `src/core` imports a third-party package.
"""

from __future__ import annotations

import ast
import sys
import unittest
from collections.abc import Iterator
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"

LAYER_ORDER: tuple[str, ...] = (
    "kernel.root",
    "kernel.supply",
    "kernel.demand",
    "systems",
    "contexts",
    "ports",
    "use_cases",
    "driven",
    "driving",
    "bootstrap",
)
_RANK = {name: i for i, name in enumerate(LAYER_ORDER)}

# Pairs that the ordering alone would allow but that are forbidden (importer, imported).
FORBIDDEN_SIDEWAYS: frozenset[tuple[str, str]] = frozenset(
    {
        ("kernel.demand", "kernel.supply"),
        ("driving", "driven"),
    }
)

# Upward imports that exist today and are tolerated. Each entry is
# (importing file relative to the repository root, imported module). Do not add to this list:
# fix the import instead. Remove an entry when its import is gone.
KNOWN_EXCEPTIONS: frozenset[tuple[str, str]] = frozenset(
    {
        # A driven adapter that reaches up into two private use-case helpers.
        (
            "src/adapters/driven/catalog_compiler/brochure_slice_extractor_adapter.py",
            "src.core.use_cases.catalog_stewardship._normative_pack_hydrator",
        ),
        (
            "src/adapters/driven/catalog_compiler/brochure_slice_extractor_adapter.py",
            "src.core.use_cases.catalog_stewardship._safety_ir_lowering",
        ),
    }
)


def _layer_of_module(dotted: str) -> str | None:
    parts = dotted.split(".")
    if parts[:3] == ["src", "core", "shared_kernel"]:
        if len(parts) > 3 and parts[3] in ("supply", "demand"):
            return f"kernel.{parts[3]}"
        return "kernel.root"
    if parts[:2] == ["src", "core"] and len(parts) > 2 and parts[2] in _RANK:
        return parts[2]
    if parts[:2] == ["src", "adapters"] and len(parts) > 2 and parts[2] in _RANK:
        return parts[2]
    if parts[:2] == ["src", "bootstrap"]:
        return "bootstrap"
    return None


def _python_files() -> Iterator[Path]:
    for path in sorted(SRC.rglob("*.py")):
        if "__pycache__" not in path.parts:
            yield path


def _module_name(path: Path) -> str:
    rel = path.relative_to(REPO_ROOT).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _imports(path: Path) -> Iterator[tuple[int, str]]:
    """Every absolute module name imported anywhere in the file, with its line number."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                yield node.lineno, "<relative>"
            elif node.module:
                yield node.lineno, node.module
                # `from src.core.shared_kernel import supply_x` imports a submodule.
                for alias in node.names:
                    yield node.lineno, f"{node.module}.{alias.name}"


def _is_allowed(importer_layer: str, imported_layer: str, rel_file: str, imported: str) -> bool:
    if any(rel_file == f and (imported == m or imported.startswith(m + ".")) for f, m in KNOWN_EXCEPTIONS):
        return True
    if (importer_layer, imported_layer) in FORBIDDEN_SIDEWAYS:
        return False
    if importer_layer == "driving" and imported_layer == "bootstrap":
        # Web and worker entry points build their dependencies through the composition root.
        return True
    return _RANK[imported_layer] <= _RANK[importer_layer]


class LayeringRules(unittest.TestCase):
    def test_no_module_imports_a_higher_layer(self) -> None:
        violations: list[str] = []
        for path in _python_files():
            importer_layer = _layer_of_module(_module_name(path))
            if importer_layer is None:
                continue
            rel_file = path.relative_to(REPO_ROOT).as_posix()
            for lineno, imported in _imports(path):
                imported_layer = _layer_of_module(imported)
                if imported_layer is None:
                    continue
                if not _is_allowed(importer_layer, imported_layer, rel_file, imported):
                    violations.append(
                        f"{rel_file}:{lineno} ({importer_layer}) imports {imported} ({imported_layer})"
                    )
        self.assertEqual([], sorted(set(violations)), "\n" + "\n".join(sorted(set(violations))))

    def test_core_uses_no_relative_imports(self) -> None:
        # Relative imports would hide a module's layer from the check above.
        offenders = [
            f"{path.relative_to(REPO_ROOT).as_posix()}:{lineno}"
            for path in _python_files()
            if (SRC / "core") in path.parents
            for lineno, imported in _imports(path)
            if imported == "<relative>"
        ]
        self.assertEqual([], offenders)

    def test_core_imports_only_the_standard_library(self) -> None:
        offenders: list[str] = []
        for path in _python_files():
            if (SRC / "core") not in path.parents:
                continue
            for lineno, imported in _imports(path):
                top = imported.split(".")[0]
                if top in ("src", "<relative>", "__future__") or top in sys.stdlib_module_names:
                    continue
                offenders.append(f"{path.relative_to(REPO_ROOT).as_posix()}:{lineno} imports {imported}")
        self.assertEqual([], offenders, "\n" + "\n".join(offenders))

    def test_bounded_contexts_do_not_import_each_other(self) -> None:
        offenders: list[str] = []
        contexts_dir = SRC / "core" / "contexts"
        for path in _python_files():
            if contexts_dir not in path.parents or path.parent == contexts_dir:
                # Files directly in contexts/ (its package `__init__`) belong to no context.
                continue
            own = path.relative_to(contexts_dir).parts[0]
            for lineno, imported in _imports(path):
                parts = imported.split(".")
                if parts[:3] == ["src", "core", "contexts"] and len(parts) > 3 and parts[3] != own:
                    offenders.append(
                        f"{path.relative_to(REPO_ROOT).as_posix()}:{lineno} ({own}) imports {imported}"
                    )
        self.assertEqual([], offenders, "\n" + "\n".join(offenders))

    def test_kernel_root_holds_only_modules_shared_by_both_sides(self) -> None:
        # A new `supply_*` contract belongs in shared_kernel/supply, a `demand_*` one in
        # shared_kernel/demand. The one exception is used by both sides.
        shared_by_both_sides = {"demand_pava_calibration_contracts.py"}
        misplaced = sorted(
            p.name
            for p in (SRC / "core" / "shared_kernel").glob("*.py")
            if p.name.startswith(("supply_", "demand_")) and p.name not in shared_by_both_sides
        )
        self.assertEqual([], misplaced)

    def test_every_side_contract_module_is_listed_in_its_package(self) -> None:
        # The kernel root's own `__init__` has never listed every root module, so only the
        # two side packages are held to this.
        for package in ("supply", "demand"):
            pkg_dir = SRC / "core" / "shared_kernel" / package
            init_tree = ast.parse((pkg_dir / "__init__.py").read_text(encoding="utf-8"))
            dotted = "src.core.shared_kernel" + (f".{package}" if package else "")
            # Listed either as a module (`from <package> import mod`) or by importing names
            # from it (`from <package>.mod import Name`).
            listed: set[str] = set()
            for node in init_tree.body:
                if not isinstance(node, ast.ImportFrom) or not node.module:
                    continue
                if node.module == dotted:
                    listed.update(alias.name for alias in node.names)
                elif node.module.startswith(dotted + "."):
                    listed.add(node.module[len(dotted) + 1 :].split(".")[0])
            present = {p.stem for p in pkg_dir.glob("*.py") if p.name != "__init__.py"}
            self.assertEqual(present, listed, f"{dotted}/__init__.py is out of step with its files")

    def test_bootstrap_modules_import_each_other_in_one_direction(self) -> None:
        # shared_wiring <- canary_jobs <- worker_runtimes <- container. `container.py` is the
        # only module that may import all the others; none of them imports it back.
        order = ("shared_wiring", "canary_jobs", "worker_runtimes", "container")
        offenders: list[str] = []
        for i, name in enumerate(order):
            path = SRC / "bootstrap" / f"{name}.py"
            for lineno, imported in _imports(path):
                parts = imported.split(".")
                if parts[:2] == ["src", "bootstrap"] and len(parts) > 2 and parts[2] in order:
                    if order.index(parts[2]) > i:
                        offenders.append(f"src/bootstrap/{name}.py:{lineno} imports {imported}")
        self.assertEqual([], sorted(set(offenders)), "\n" + "\n".join(sorted(set(offenders))))


if __name__ == "__main__":
    unittest.main()
