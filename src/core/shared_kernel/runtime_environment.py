"""Ring 0 Shared Kernel Canonical Runtime Environment Evaluator (`0` I/O, `0` `os`, `0` `Any`).

Single authoritative functional-core predicate determining whether a workload is
executing inside a cloud/production runtime or an explicit non-cloud development/test
environment:
1. Checks workload-complete cloud runtime markers (`CLOUD_ENV_MARKERS`) FIRST; any
   non-empty marker unconditionally forces cloud mode (`True`), regardless of `APP_ENV`.
2. Evaluates `app_env_override` (if provided) or `env_map.get("APP_ENV", "")` via exact
   lowercase membership against `NON_CLOUD_APP_ENVS` (zero prefix/substring escapes).
3. Fails closed (`True`) when `APP_ENV` is unset, empty, whitespace-only, or unknown.

Outer-shell adapters, workers, sidecars, and behavioral doubles pass `os.environ` (or a
test mapping) into `evaluate_is_cloud_environment(...)` without duplicating marker tuples
or allowlist sets.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

CLOUD_ENV_MARKERS: Final[tuple[str, ...]] = (
    "CONTAINER_APP_NAME",
    "CONTAINER_APP_JOB_NAME",
    "KUBERNETES_SERVICE_HOST",
    "WEBSITE_SITE_NAME",
)

NON_CLOUD_APP_ENVS: Final[frozenset[str]] = frozenset(
    {
        "local",
        "dev",
        "development",
        "local_stage1",
        "stage1_local",
        "stage1_docker",
        "test",
        "testing",
        "pytest",
        "ci",
    }
)


def evaluate_is_cloud_environment(
    env_map: Mapping[str, str],
    *,
    app_env_override: str | None = None,
) -> bool:
    """Pure fail-closed default-cloud predicate (`0` `os` imports, exact membership only).

    Cloud runtime markers are evaluated FIRST and cannot be overridden by `APP_ENV=local`
    or any `app_env_override`. Empty, unset, or unrecognized environment names fail closed
    to `True`. Only exact lowercase members of `NON_CLOUD_APP_ENVS` return `False`.
    """
    for marker in CLOUD_ENV_MARKERS:
        raw_marker = env_map.get(marker, "")
        if isinstance(raw_marker, str) and raw_marker.strip():
            return True
    raw_env = app_env_override if app_env_override is not None else env_map.get("APP_ENV", "")
    effective = raw_env.strip().lower() if isinstance(raw_env, str) else ""
    if not effective:
        return True
    return effective not in NON_CLOUD_APP_ENVS


__all__: tuple[str, ...] = (
    "CLOUD_ENV_MARKERS",
    "NON_CLOUD_APP_ENVS",
    "evaluate_is_cloud_environment",
)
