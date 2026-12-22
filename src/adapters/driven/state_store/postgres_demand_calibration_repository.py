"""Single-Mode PostgreSQL 16 WORM Isotonic Calibration Map Repository (`042`).

Coordinates (`RULE-03`):
- [Row 2: WORM Audit Vault x Col 1: PostgreSQL 16 `FORCE RLS` Append-Only Adapter]
- Is It a Sidecar?: NO (persists and queries signed pure-integer PAVA calibration maps
  over `migrations/042` `demand_isotonic_calibration_maps`).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
import json
import re
from typing import Any
from uuid import UUID

from src.adapters.driven.db.pg_pool import (
    tenant_scoped_read_tx,
    tenant_scoped_tx,
)
from src.core.ports.driven.demand_uat_and_calibration_ports import (
    DemandCalibrationRepositoryPort,
)
from src.core.shared_kernel.demand_pava_calibration_contracts import (
    ExactBpsCalibrationKnot,
    ExactBpsIsotonicCalibrationMap,
    compute_calibration_map_jcs_sha256,
)
from src.core.shared_kernel.worm_ledger import canonicalize_jcs_bytes

_HEX_64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)

_SELECT_CAL_MAP_COLS = """
    calibration_map_id, tenant_id, model_slot_name, model_weight_epoch,
    cohort_provenance_kind, ring0_thresholds_bps, knots_jcs_json,
    sample_count, ece_pre_bps, ece_post_bps, brier_pre_bps, brier_post_bps,
    calibration_gate_passed, trim(calibration_map_sha256),
    calibration_cohort_manifest_blob_uri, notary_key_id,
    notary_key_role_scope, trim(notary_ed25519_sig_hex), created_at_utc
"""


def _ensure_utc_datetime(raw: Any) -> datetime:
    if isinstance(raw, datetime):
        return raw.replace(tzinfo=timezone.utc) if raw.tzinfo is None else raw
    parsed = datetime.fromisoformat(str(raw))
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed


def _deserialize_knots(raw_knots: Any) -> tuple[ExactBpsCalibrationKnot, ...]:
    parsed = json.loads(raw_knots) if isinstance(raw_knots, str) else raw_knots
    knots: list[ExactBpsCalibrationKnot] = []
    for entry in parsed:
        if isinstance(entry, Mapping):
            knots.append(
                ExactBpsCalibrationKnot(
                    raw_min_bps=int(entry["raw_min_bps"]),
                    raw_max_bps=int(entry["raw_max_bps"]),
                    calibrated_bps=int(entry["calibrated_bps"]),
                    sample_count=int(entry["sample_count"]),
                )
            )
        else:
            knots.append(
                ExactBpsCalibrationKnot(
                    raw_min_bps=int(entry[0]),
                    raw_max_bps=int(entry[1]),
                    calibrated_bps=int(entry[2]),
                    sample_count=int(entry[3]),
                )
            )
    return tuple(knots)


def _row_to_calibration_map(row: tuple[Any, ...]) -> ExactBpsIsotonicCalibrationMap:
    thresholds_raw = row[5]
    thresholds = (int(thresholds_raw[0]), int(thresholds_raw[1]), int(thresholds_raw[2]))
    return ExactBpsIsotonicCalibrationMap(
        calibration_map_id=UUID(str(row[0])),
        tenant_id=UUID(str(row[1])),
        model_slot_name=str(row[2]),
        model_weight_epoch=str(row[3]),
        cohort_provenance_kind=str(row[4]),
        ring0_thresholds_bps=thresholds,
        knots=_deserialize_knots(row[6]),
        sample_count=int(row[7]),
        ece_pre_bps=int(row[8]),
        ece_post_bps=int(row[9]),
        brier_pre_bps=int(row[10]),
        brier_post_bps=int(row[11]),
        calibration_gate_passed=bool(row[12]),
        calibration_map_sha256=str(row[13]).strip().lower(),
        calibration_cohort_manifest_blob_uri=str(row[14]) if row[14] is not None else None,
        notary_key_id=str(row[15]),
        notary_key_role_scope=str(row[16]),
        notary_ed25519_sig_hex=str(row[17]).strip().lower(),
        created_at_utc=_ensure_utc_datetime(row[18]),
    )


class PostgresDemandCalibrationRepository(DemandCalibrationRepositoryPort):
    """Single-mode PostgreSQL 16 WORM repository over `demand_isotonic_calibration_maps`."""

    def __init__(self, pool: Any) -> None:
        if pool is None:
            raise RuntimeError("PG_POOL_REQUIRED_SINGLE_MODE")
        self._pool = pool

    async def get_calibration_map_by_sha256_ro_async(
        self,
        *,
        tenant_id: UUID,
        calibration_map_sha256: str,
    ) -> ExactBpsIsotonicCalibrationMap | None:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_CALIBRATION_READ")
        clean_sha = calibration_map_sha256.strip().lower()
        if not _HEX_64_RE.fullmatch(clean_sha):
            raise ValueError("CALIBRATION_MAP_SHA256_INVALID")

        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    SELECT {_SELECT_CAL_MAP_COLS}
                      FROM public.demand_isotonic_calibration_maps
                     WHERE tenant_id = %s
                       AND calibration_map_sha256 = %s
                     LIMIT 1
                    """,
                    (str(tenant_id), clean_sha),
                )
                row = await cur.fetchone()
                if row is None:
                    return None
                return _row_to_calibration_map(row)

    async def get_latest_active_calibration_map_ro_async(
        self,
        *,
        tenant_id: UUID,
        model_slot_name: str,
        model_weight_epoch: str,
    ) -> ExactBpsIsotonicCalibrationMap | None:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_CALIBRATION_READ")

        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    SELECT {_SELECT_CAL_MAP_COLS}
                      FROM public.demand_isotonic_calibration_maps
                     WHERE tenant_id = %s
                       AND model_slot_name = %s
                       AND model_weight_epoch = %s
                       AND calibration_gate_passed = TRUE
                     ORDER BY created_at_utc DESC
                     LIMIT 1
                    """,
                    (str(tenant_id), model_slot_name, model_weight_epoch),
                )
                row = await cur.fetchone()
                if row is None:
                    return None
                return _row_to_calibration_map(row)

    async def persist_calibration_map_worm_async(
        self,
        *,
        calibration_map: ExactBpsIsotonicCalibrationMap,
    ) -> ExactBpsIsotonicCalibrationMap:
        if calibration_map.tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_CALIBRATION_WRITE")
        expected_sha = compute_calibration_map_jcs_sha256(
            calibration_map.knots,
            ring0_thresholds_bps=calibration_map.ring0_thresholds_bps,
        )
        if expected_sha != calibration_map.calibration_map_sha256:
            raise ValueError("CALIBRATION_MAP_JCS_DIGEST_MISMATCH")

        knots_json = canonicalize_jcs_bytes(
            [
                [k.raw_min_bps, k.raw_max_bps, k.calibrated_bps, k.sample_count]
                for k in calibration_map.knots
            ]
        ).decode("utf-8")

        async with tenant_scoped_tx(self._pool, calibration_map.tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    INSERT INTO public.demand_isotonic_calibration_maps (
                        calibration_map_id, tenant_id, model_slot_name, model_weight_epoch,
                        cohort_provenance_kind, ring0_thresholds_bps, knots_jcs_json,
                        sample_count, ece_pre_bps, ece_post_bps, brier_pre_bps, brier_post_bps,
                        calibration_gate_passed, calibration_map_sha256,
                        calibration_cohort_manifest_blob_uri, notary_key_id,
                        notary_key_role_scope, notary_ed25519_sig_hex, created_at_utc
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s::integer[], %s::jsonb,
                        %s, %s, %s, %s, %s,
                        %s, %s,
                        %s, %s,
                        %s, %s, %s
                    )
                    RETURNING {_SELECT_CAL_MAP_COLS}
                    """,
                    (
                        str(calibration_map.calibration_map_id),
                        str(calibration_map.tenant_id),
                        calibration_map.model_slot_name,
                        calibration_map.model_weight_epoch,
                        calibration_map.cohort_provenance_kind,
                        list(calibration_map.ring0_thresholds_bps),
                        knots_json,
                        int(calibration_map.sample_count),
                        int(calibration_map.ece_pre_bps),
                        int(calibration_map.ece_post_bps),
                        int(calibration_map.brier_pre_bps),
                        int(calibration_map.brier_post_bps),
                        bool(calibration_map.calibration_gate_passed),
                        calibration_map.calibration_map_sha256,
                        calibration_map.calibration_cohort_manifest_blob_uri,
                        calibration_map.notary_key_id,
                        calibration_map.notary_key_role_scope,
                        calibration_map.notary_ed25519_sig_hex,
                        calibration_map.created_at_utc,
                    ),
                )
                row = await cur.fetchone()
                if row is None:
                    raise RuntimeError("CALIBRATION_MAP_WORM_INSERT_FAILED")
                return _row_to_calibration_map(row)

    async def list_calibration_maps_ro_async(
        self,
        *,
        tenant_id: UUID,
    ) -> tuple[ExactBpsIsotonicCalibrationMap, ...]:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_CALIBRATION_READ")
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    SELECT {_SELECT_CAL_MAP_COLS}
                      FROM public.demand_isotonic_calibration_maps
                     WHERE tenant_id = %s
                     ORDER BY created_at_utc DESC
                     LIMIT 100
                    """,
                    (str(tenant_id),),
                )
                rows = await cur.fetchall()
                return tuple(_row_to_calibration_map(r) for r in rows)

    async def load_exogenous_calibration_samples_ro_async(
        self,
        *,
        tenant_id: UUID,
        model_slot_name: str,
        model_weight_epoch: str,
        cohort_provenance_kind: str,
        calibration_cohort_manifest_blob_uri: str | None,
    ) -> tuple[tuple[int, int], ...]:
        """Refuses: this store holds no calibration samples for a model slot (decided 2026-12-17).

        It used to return the tenant's latest `demand_uat_evaluation_runs` scores for every
        request. A run scores the whole pipeline; it is not tied to a model slot, weight epoch
        or cohort, so a map fitted on those rows says nothing about the slot it is then applied
        to. Fit from a cohort manifest instead.
        """
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_CALIBRATION_READ")
        raise ValueError(
            "CALIBRATION_SAMPLES_NOT_SLOT_SPECIFIC: no stored calibration samples exist for "
            f"slot={model_slot_name!r}, weight_epoch={model_weight_epoch!r}, "
            f"cohort={cohort_provenance_kind!r}. Supply a calibration cohort manifest."
        )


__all__ = ["PostgresDemandCalibrationRepository"]
