"""Builds the application container from stub ports and prints a snapshot of its wiring as JSON.

Run by `test_container_wiring_snapshot.py`, one process per scenario, because building a
container sets process-wide state. Usage:

    python tests/fitness/container_wiring_probe.py <sync|async> <all|no_use_cases|none>

The snapshot maps each attribute path of the container (three levels deep) to what is wired
there: `<port_key>` for an injected stub, otherwise the class name. `#n` numbers distinct
objects, so two paths that share one object show the same number.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
os.chdir(REPO_ROOT)
os.environ["APP_ENV"] = "local"

import src.bootstrap.container as container_module  # noqa: E402

_USE_CASE_KEY_MARKERS = ("use_case", "_uc", "_service", "_svc", "_orchestrator", "_coordinator")


class _Stub(MagicMock):
    """A stand-in for one injected port, named after the key it is injected under."""


def _injectable_port_keys() -> list[str]:
    source = (REPO_ROOT / "src" / "bootstrap" / "container.py").read_text(encoding="utf-8")
    keys: set[str] = set(re.findall(r'ports\.get\(\s*"([a-z0-9_]+)"', source))
    for group in re.findall(r'_pick_injected\(\s*ports,\s*((?:"[a-z0-9_]+",?\s*)+)\)', source):
        keys.update(re.findall(r'"([a-z0-9_]+)"', group))
    return sorted(keys)


def _make_ports(scenario: str) -> dict[str, object]:
    ports: dict[str, object] = {}
    for key in _injectable_port_keys():
        if scenario == "none":
            continue
        if scenario == "no_use_cases" and any(m in key for m in _USE_CASE_KEY_MARKERS):
            continue
        ports[key] = _Stub(name=f"PORT:{key}")
    return ports


def _attributes(obj: object) -> dict[str, object]:
    found: dict[str, object] = dict(vars(obj)) if hasattr(obj, "__dict__") else {}
    for cls in type(obj).__mro__:
        for slot in getattr(cls, "__slots__", ()):
            if isinstance(slot, str) and hasattr(obj, slot):
                found.setdefault(slot, getattr(obj, slot))
    return found


def _snapshot(container: object, max_depth: int = 3) -> dict[str, str]:
    out: dict[str, str] = {}
    object_numbers: dict[int, int] = {}
    keep_alive: list[object] = []

    def describe(value: object) -> str:
        if isinstance(value, _Stub):
            # Injected stubs are named `PORT:<key>`; an attribute read off one is named
            # `PORT:<key>.<attribute>`.
            return f"<{value._extract_mock_name().removeprefix('PORT:')}>"
        if value is None or isinstance(value, bool):
            return repr(value)
        if isinstance(value, (int, str, bytes, float)):
            return type(value).__name__
        if isinstance(value, (list, tuple, set, frozenset, dict)):
            return f"{type(value).__name__}[{len(value)}]"
        if isinstance(value, (types.FunctionType, types.MethodType, types.BuiltinFunctionType)):
            return f"callable:{getattr(value, '__qualname__', type(value).__name__)}"
        keep_alive.append(value)
        number = object_numbers.setdefault(id(value), len(object_numbers) + 1)
        return f"{type(value).__name__}#{number}"

    def walk(path: str, value: object, depth: int, seen: frozenset[int]) -> None:
        out[path] = describe(value)
        if isinstance(value, (_Stub, type)) or depth >= max_depth or id(value) in seen:
            return
        if not type(value).__module__.startswith("src."):
            return
        for name, child in sorted(_attributes(value).items()):
            walk(f"{path}.{name}", child, depth + 1, seen | {id(value)})

    for name, value in sorted(_attributes(container).items()):
        walk(name, value, 0, frozenset())
    return out


def main() -> None:
    mode, scenario = sys.argv[1], sys.argv[2]
    settings = types.SimpleNamespace(
        app_env="local", auth_mode="LOCAL_EPHEMERAL_OIDC", entra_tenant_id="", entra_client_id=""
    )
    ports = _make_ports(scenario)
    if mode == "sync":
        built = container_module.build_application_container_from_ports(ports, settings=settings)
    else:
        pool = _Stub(name="PORT:pg_pool")
        built = asyncio.run(
            container_module.build_application_container(settings, pg_pool=pool, injected_ports=ports)
        )
    sys.stdout.write("WIRING_SNAPSHOT_JSON:" + json.dumps(_snapshot(built), sort_keys=True))


if __name__ == "__main__":
    main()
