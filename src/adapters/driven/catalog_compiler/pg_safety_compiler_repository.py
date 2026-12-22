"""Pure PostgreSQL 16 Driven Repository for Safety Standards, Divisors, Certificates & Lowered ASTs (`011..015.sql`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 5: System of Compliance x Col 1: Pure PG16 RLS Repository]
- Is It a Sidecar?: NO (`0` sidecars, `0` dual-mode pool branches, `0` in-memory state dicts).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from decimal import Decimal
import hashlib
import json
import logging
from typing import Any
from uuid import UUID, uuid4

from src.adapters.driven.db.pg_pool import (
    require_pg_pool,
    tenant_scoped_read_tx,
    tenant_scoped_tx,
)
from src.core.contexts.catalog_stewardship.safety_engineering.connection_clearance_evaluator import (
    ClearancePolicyDefaults,
    CompiledClearanceMatrixAST,
    FamilyInsertionClearanceSpec,
    InsertionDirectionKind,
    MountingTopologyKind,
)
from src.core.contexts.catalog_stewardship.safety_engineering.corrosion_evaluator import (
    BoundaryShieldRule,
    ChemicalSpeciesNode,
    CompiledCorrosionMatrixAST,
    CorrosionAuthorityTier,
    CorrosionVerdictState,
    GuardedMaterialUpgradeEdge,
    IsocorrosionEnvelopeBand,
    PermeationBarrierPolicy,
    ResolvedWettedComponentBinding,
)
from src.core.contexts.catalog_stewardship.safety_engineering.pt_envelope_evaluator import (
    CompiledFamilyPTEnvelopeAST,
    CurveInterpolationMode,
    DeclarativeModifierRule,
    LoweredSlotThermalConstraint,
    LoweredStepEnvelopeCell,
    NormativeDeratingCurve,
    NormativePTKnot,
    PressureBasisKind,
    ThermalZoneKind,
)
from src.core.contexts.catalog_stewardship.safety_engineering.statutory_cert_evaluator import (
    AtmosphereMediumKind,
    CompiledStatutoryHypergraphAST,
    EquipmentIgnitionClass,
    StatutoryCertificateRecord,
    StatutoryGrantHyperedgeAST,
    StatutoryPosetRuleset,
)
from src.core.contexts.catalog_stewardship.ingestion.spatial_anchors import (
    NormalizedBBoxBps,
    PdfAnchorKind,
    PdfSpatialAnchorRecord,
)
from src.core.ports.driven.catalog_domain_repository_ports import (
    HydrotestDivisorQueueItem,
    SafetyCompilerRepositoryPort,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import GovernanceWormNotaryPort
from src.core.shared_kernel.catalog_studio_signing_contracts import (
    REQUIRED_STUDIO_NOTARY_KEY_ROLE_SCOPE,
    assert_non_forged_ed25519_sig_hex,
)
from src.core.shared_kernel.primitives import JsonObject

logger = logging.getLogger(__name__)
_REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE: str = REQUIRED_STUDIO_NOTARY_KEY_ROLE_SCOPE


def _now_utc_iso() -> str:
    return datetime.now(UTC).isoformat()


def _canonical_jcs_bytes(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def _sha256_json(obj: Any) -> str:
    return hashlib.sha256(_canonical_jcs_bytes(obj)).hexdigest()


class PostgresSafetyCompilerRepositoryAdapter(SafetyCompilerRepositoryPort):
    """Pure PostgreSQL 16 implementation of `SafetyCompilerRepositoryPort` (`011..015.sql`)."""

    def __init__(
        self,
        pg_pool: Any,
        *,
        blob_vault: Any | None = None,
        worm_notary: GovernanceWormNotaryPort | None = None,
    ) -> None:
        self._pool = require_pg_pool(pg_pool, owner="PostgresSafetyCompilerRepositoryAdapter")
        self._blob_vault = blob_vault
        self._worm_notary = worm_notary
        self._last_wal_lsn: str | None = None

    async def _sign_workbench_governance_payload(
        self,
        cur: Any,
        *,
        tenant_id: UUID,
        payload: Mapping[str, Any],
        field_label: str,
    ) -> tuple[str, str, str]:
        """Signs canonical RFC-8785 JCS payload with real active `WORKBENCH_GOVERNANCE` Ed25519 notary (`Q-DS-52`)."""
        if self._worm_notary is None:
            raise PermissionError("WORKBENCH_GOVERNANCE_NOTARY_REQUIRED")
        if str(self._worm_notary.key_role_scope).strip().upper() != _REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE:
            raise PermissionError(
                f"INVALID_NOTARY_KEY_ROLE_SCOPE: expected {_REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE}"
            )

        payload_bytes = _canonical_jcs_bytes(payload)
        payload_sha = hashlib.sha256(payload_bytes).hexdigest()
        notary_key_id, pub_hex, raw_sig_hex = self._worm_notary.sign_jcs_payload_raw(payload_bytes)
        sig_hex = assert_non_forged_ed25519_sig_hex(raw_sig_hex, field_label=field_label)

        await cur.execute(
            """
            INSERT INTO notary_public_keys (
                key_id, tenant_id, algorithm, public_key_hex, is_active, key_role_scope
            )
            VALUES (%s, %s, 'Ed25519', %s, TRUE, %s)
            ON CONFLICT (key_id) DO NOTHING
            """,
            (notary_key_id, tenant_id, pub_hex, _REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE),
        )
        await cur.execute(
            """
            SELECT is_active, retired_at_utc, compromised_revoked_at_utc, key_role_scope
              FROM notary_public_keys
             WHERE key_id = %s
               AND tenant_id = %s
             LIMIT 1
            """,
            (notary_key_id, tenant_id),
        )
        key_row = await cur.fetchone()
        if (
            key_row is None
            or not bool(key_row[0])
            or key_row[1] is not None
            or key_row[2] is not None
            or str(key_row[3] or "").strip().upper() != _REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE
        ):
            raise PermissionError("WORKBENCH_GOVERNANCE_NOTARY_KEY_INACTIVE_OR_REVOKED")

        return (sig_hex, notary_key_id, payload_sha)

    async def load_ratified_pack_codes(
        self,
        tenant_id: UUID,
    ) -> dict[str, JsonObject]:
        out: dict[str, JsonObject] = {}
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT DISTINCT pack_code, ratified_by_oid, worm_governance_event_id, ratified_at_utc
                      FROM supply_normative_pt_curves
                     WHERE tenant_id = %s AND worm_governance_event_id IS NOT NULL
                    """,
                    (tenant_id,),
                )
                for p_code, r_oid, w_id, r_at in await cur.fetchall():
                    out[str(p_code)] = {
                        "pack_code": str(p_code),
                        "ratified_by_oid": str(r_oid) if r_oid else "",
                        "worm_governance_event_id": str(w_id) if w_id else "",
                        "ratified_at_utc": r_at.isoformat() if hasattr(r_at, "isoformat") else str(r_at or ""),
                    }
                await cur.execute(
                    """
                    SELECT source_code, ratified_by_entra_oid, worm_governance_event_id, ratified_at_utc
                      FROM supply_normative_corrosion_sources
                     WHERE tenant_id = %s
                    """,
                    (tenant_id,),
                )
                for s_code, r_oid, w_id, r_at in await cur.fetchall():
                    out[str(s_code)] = {
                        "pack_code": str(s_code),
                        "ratified_by_oid": str(r_oid) if r_oid else "",
                        "worm_governance_event_id": str(w_id) if w_id else "",
                        "ratified_at_utc": r_at.isoformat() if hasattr(r_at, "isoformat") else str(r_at or ""),
                    }
                await cur.execute(
                    "SELECT COUNT(*) FROM supply_normative_flange_drillings WHERE tenant_id = %s",
                    (tenant_id,),
                )
                flange_cnt = int((await cur.fetchone() or (0,))[0])
                await cur.execute(
                    "SELECT COUNT(*) FROM supply_statutory_kg_nodes WHERE tenant_id = %s",
                    (tenant_id,),
                )
                kg_cnt = int((await cur.fetchone() or (0,))[0])
                if flange_cnt > 0:
                    out.setdefault(
                        "PACK_FLANGE_PIPE_THREAD_GEOMETRY_2024",
                        {"pack_code": "PACK_FLANGE_PIPE_THREAD_GEOMETRY_2024"},
                    )
                    out.setdefault(
                        "DIMENSIONAL_AND_THREAD_STANDARDS",
                        {"pack_code": "DIMENSIONAL_AND_THREAD_STANDARDS"},
                    )
                if kg_cnt > 0:
                    out.setdefault(
                        "PACK_STATUTORY_IEC60079_IBR_2024",
                        {"pack_code": "PACK_STATUTORY_IEC60079_IBR_2024"},
                    )
                    out.setdefault(
                        "STATUTORY_EX_AND_BOILER_POSET",
                        {"pack_code": "STATUTORY_EX_AND_BOILER_POSET"},
                    )
        return out

    async def save_ratified_packs(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        actor_display: str,
        pack_records: Sequence[JsonObject],
        rationale: str,
    ) -> JsonObject:
        from src.adapters.driven.security.pg_worm_notary_adapter import (
            PostgresWormGovernanceNotaryAdapter,
        )
        from src.core.shared_kernel.worm_ledger import (
            WormGovernanceEventType,
            WormGovernancePinInput,
        )

        ratified_codes: list[str] = []
        prepared_packs: list[tuple[JsonObject, str, str, UUID, str | None, WormGovernancePinInput | None]] = []
        for rec in pack_records:
            p_code = str(rec.get("pack_code", "NORMATIVE_SAFETY_PACK"))
            ratified_codes.append(p_code)
            d_sha = str(rec.get("dataset_sha256") or _sha256_json(rec))
            worm_evt_str = str(rec.get("worm_governance_event_id") or "")
            supplied_sig = rec.get("ed25519_ratification_sig")
            if len(worm_evt_str) == 36 and isinstance(supplied_sig, str) and supplied_sig.strip():
                sig_verified = assert_non_forged_ed25519_sig_hex(
                    supplied_sig.strip().lower(),
                    field_label="ed25519_ratification_sig",
                )
                prepared_packs.append((rec, p_code, d_sha, UUID(worm_evt_str), sig_verified, None))
            else:
                if self._worm_notary is None:
                    raise PermissionError("WORKBENCH_GOVERNANCE_NOTARY_REQUIRED")
                worm_uuid = uuid4()
                pin_in = WormGovernancePinInput(
                    event_id=worm_uuid,
                    tenant_id=tenant_id,
                    event_type=WormGovernanceEventType.GOVERNANCE_PIN_VERIFIED,
                    file_sha256=d_sha if len(d_sha) == 64 else _sha256_json({"pack": p_code, "sha": d_sha}),
                    entra_tid=tenant_id,
                    entra_oid=actor_oid,
                    actor_display_snapshot=(actor_display or str(actor_oid)).strip()[:120] or str(actor_oid),
                    roles_exercised=("SAFETY_APPROVER",),
                    token_uti=f"pack-ratify:{p_code}:{worm_uuid}",
                    auth_mode="ENTRA_OIDC_V2",
                    reason_code="NORMATIVE_PACK_RATIFIED",
                    decision_payload={
                        "tenant_id": str(tenant_id),
                        "pack_code": p_code,
                        "dataset_sha256": d_sha,
                        "actor_oid": str(actor_oid),
                        "rationale": rationale,
                    },
                )
                if isinstance(self._worm_notary, PostgresWormGovernanceNotaryAdapter):
                    prepared_packs.append((rec, p_code, d_sha, worm_uuid, None, pin_in))
                else:
                    pin_row = await self._worm_notary.append_signed_governance_pin(pin_in)
                    prepared_packs.append(
                        (rec, p_code, d_sha, worm_uuid, pin_row.notary_ed25519_sig_hex, None)
                    )

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                for rec, p_code, d_sha, worm_uuid, pre_sig, pending_pin_in in prepared_packs:
                    if pre_sig is not None:
                        sig_hex = pre_sig
                    else:
                        assert pending_pin_in is not None and isinstance(
                            self._worm_notary, PostgresWormGovernanceNotaryAdapter
                        )
                        pin_row = await self._worm_notary.append_signed_governance_pin_in_cur(
                            cur, pending_pin_in
                        )
                        sig_hex = pin_row.notary_ed25519_sig_hex
                    citation = str(rec.get("bibliographic_citation") or p_code)

                    raw_pt_curves = rec.get("pt_curves")
                    pt_curve_seq = (
                        list(raw_pt_curves.values())
                        if isinstance(raw_pt_curves, Mapping)
                        else (raw_pt_curves if isinstance(raw_pt_curves, Sequence) else ())
                    )
                    for pt_c in pt_curve_seq:
                        if not isinstance(pt_c, Mapping):
                            continue
                        await cur.execute(
                            """
                            INSERT INTO supply_normative_pt_curves (
                                curve_id, tenant_id, pack_code, standard_code,
                                rating_class_key, material_group_key, interpolation_mode,
                                min_test_to_mawp_divisor, p_min_bar_g, t_min_c, t_max_c,
                                knots_temp_press_json, dataset_sha256, bibliographic_citation,
                                ratified_by_oid, worm_governance_event_id, ed25519_ratification_sig,
                                ratified_at_utc
                            )
                            VALUES (
                                %s, %s, %s, %s,
                                %s, %s, %s,
                                %s, %s, %s, %s,
                                %s::jsonb, %s, %s,
                                %s, %s, %s,
                                NOW()
                            )
                            ON CONFLICT (tenant_id, standard_code, rating_class_key, material_group_key)
                            DO UPDATE SET
                                ratified_by_oid          = EXCLUDED.ratified_by_oid,
                                worm_governance_event_id = EXCLUDED.worm_governance_event_id,
                                ed25519_ratification_sig = EXCLUDED.ed25519_ratification_sig,
                                ratified_at_utc          = NOW()
                            """,
                            (
                                uuid4(),
                                tenant_id,
                                p_code,
                                str(pt_c.get("standard_code", "ASME_B16_5")),
                                str(pt_c.get("rating_class_key", "150")),
                                str(pt_c.get("material_group_key", "2.2")),
                                str(pt_c.get("interpolation_mode", "PIECEWISE_LINEAR")),
                                Decimal(str(pt_c.get("min_test_to_mawp_divisor", "1.5"))),
                                Decimal(str(pt_c.get("p_min_bar_g", "-1.0"))),
                                Decimal(str(pt_c.get("t_min_c", "-29"))),
                                Decimal(str(pt_c.get("t_max_c", "400"))),
                                json.dumps(pt_c.get("knots", []), default=str),
                                d_sha,
                                citation,
                                actor_oid,
                                worm_uuid,
                                sig_hex,
                            ),
                        )

                    raw_chem_sp = rec.get("chemical_species")
                    chem_sp_seq = (
                        list(raw_chem_sp.values())
                        if isinstance(raw_chem_sp, Mapping)
                        else (raw_chem_sp if isinstance(raw_chem_sp, Sequence) else ())
                    )
                    for sp in chem_sp_seq:
                        if not isinstance(sp, Mapping):
                            continue
                        await cur.execute(
                            """
                            INSERT INTO supply_chemical_species (
                                tenant_id, species_id, canonical_name, cas_registry_number,
                                chemistry_regime_flags
                            )
                            VALUES (%s, %s, %s, %s, %s)
                            ON CONFLICT (tenant_id, species_id) DO UPDATE SET
                                chemistry_regime_flags = EXCLUDED.chemistry_regime_flags
                            """,
                            (
                                tenant_id,
                                str(sp.get("species_id", "WATER")),
                                str(sp.get("canonical_name", "Water")),
                                str(sp.get("cas_registry_number") or "") or None,
                                list(sp.get("chemistry_regime_flags") or []),
                            ),
                        )

                    if rec.get("isocorrosion_bands"):
                        await cur.execute(
                            """
                            INSERT INTO supply_normative_corrosion_sources (
                                normative_source_id, tenant_id, source_code, bibliographic_citation,
                                dataset_sha256, ratified_by_entra_tid, ratified_by_entra_oid,
                                ratified_role, worm_governance_event_id, ed25519_ratification_sig
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, 'SAFETY_APPROVER', %s, %s)
                            ON CONFLICT (tenant_id, source_code, dataset_sha256) DO UPDATE SET
                                ratified_by_entra_oid    = EXCLUDED.ratified_by_entra_oid,
                                worm_governance_event_id = EXCLUDED.worm_governance_event_id,
                                ed25519_ratification_sig = EXCLUDED.ed25519_ratification_sig,
                                ratified_at_utc          = NOW()
                            RETURNING normative_source_id
                            """,
                            (uuid4(), tenant_id, p_code, citation, d_sha, tenant_id, actor_oid, worm_uuid, sig_hex),
                        )
                        ns_row = await cur.fetchone()
                        ns_id = ns_row[0] if ns_row else uuid4()
                        for band in rec.get("isocorrosion_bands", ()) if isinstance(rec.get("isocorrosion_bands"), Sequence) else ():
                            if not isinstance(band, Mapping):
                                continue
                            await cur.execute(
                                """
                                INSERT INTO supply_normative_isocorrosion_bands (
                                    band_id, tenant_id, normative_source_id, species_id,
                                    material_code, conc_min_pct, conc_max_pct, t_min_c, t_max_c,
                                    max_halide_ppm, max_h2s_partial_kpa, verdict_state,
                                    degradation_mechanism, guard_code, section_citation_ref
                                )
                                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                                ON CONFLICT (band_id) DO NOTHING
                                """,
                                (
                                    uuid4(),
                                    tenant_id,
                                    ns_id,
                                    str(band.get("species_id", "WATER")),
                                    str(band.get("material_code", "SS316L")),
                                    Decimal(str(band.get("conc_min_pct", "0"))),
                                    Decimal(str(band.get("conc_max_pct", "100"))),
                                    Decimal(str(band.get("t_min_c", "0"))),
                                    Decimal(str(band.get("t_max_c", "100"))),
                                    Decimal(str(band["max_halide_ppm"])) if band.get("max_halide_ppm") is not None else None,
                                    Decimal(str(band["max_h2s_partial_kpa"])) if band.get("max_h2s_partial_kpa") is not None else None,
                                    str(band.get("verdict_state", "ADMISSIBLE_RATE_A")),
                                    str(band.get("degradation_mechanism") or "") or None,
                                    str(band.get("guard_code") or "") or None,
                                    str(band.get("section_citation_ref") or citation),
                                ),
                            )

                    for up_e in rec.get("upgrade_edges", ()) if isinstance(rec.get("upgrade_edges"), Sequence) else ():
                        if not isinstance(up_e, Mapping):
                            continue
                        await cur.execute(
                            """
                            INSERT INTO supply_guarded_material_upgrade_edges (
                                upgrade_edge_id, tenant_id, wetted_role, from_material_code,
                                to_material_code, allowed_regime_flags, forbidden_regime_flags,
                                step_cost_proxy_rank
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (tenant_id, wetted_role, from_material_code, to_material_code)
                            DO NOTHING
                            """,
                            (
                                uuid4(),
                                tenant_id,
                                str(up_e.get("wetted_role", "CHAMBER_OR_BODY")),
                                str(up_e.get("from_material_code", "SS304")),
                                str(up_e.get("to_material_code", "SS316L")),
                                list(up_e.get("allowed_regime_flags") or []),
                                list(up_e.get("forbidden_regime_flags") or []),
                                int(up_e.get("step_cost_proxy_rank", 1)),
                            ),
                        )

                    for fl in rec.get("flange_drillings", ()) if isinstance(rec.get("flange_drillings"), Sequence) else ():
                        if not isinstance(fl, Mapping):
                            continue
                        await cur.execute(
                            """
                            INSERT INTO supply_normative_flange_drillings (
                                flange_drilling_id, tenant_id, norm_standard, nominal_dn,
                                nps_label, rating_or_table_code, default_facing, flange_od_mm,
                                pcd_mm, bolt_count, bolt_hole_dia_mm, flange_thickness_mm,
                                raised_face_height_mm, rtj_ring_number, standard_citation
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (tenant_id, norm_standard, nominal_dn, rating_or_table_code, default_facing)
                            DO NOTHING
                            """,
                            (
                                uuid4(),
                                tenant_id,
                                str(fl.get("norm_standard", "ASME_B16_5")),
                                int(fl.get("nominal_dn", 25)),
                                str(fl.get("nps_label", "1")),
                                str(fl.get("rating_or_table_code", "150")),
                                str(fl.get("default_facing", "RF")),
                                Decimal(str(fl.get("flange_od_mm", "110"))),
                                Decimal(str(fl.get("pcd_mm", "79.4"))),
                                int(fl.get("bolt_count", 4)),
                                Decimal(str(fl.get("bolt_hole_dia_mm", "15.9"))),
                                Decimal(str(fl.get("flange_thickness_mm", "14.2"))),
                                Decimal(str(fl.get("raised_face_height_mm", "2.0"))),
                                str(fl.get("rtj_ring_number") or "") or None,
                                str(fl.get("standard_citation") or citation),
                            ),
                        )

                    for ps in rec.get("pipe_schedules", ()) if isinstance(rec.get("pipe_schedules"), Sequence) else ():
                        if not isinstance(ps, Mapping):
                            continue
                        await cur.execute(
                            """
                            INSERT INTO supply_normative_pipe_schedules (
                                pipe_schedule_id, tenant_id, pipe_standard, nominal_dn,
                                nps_label, schedule_code, pipe_od_mm, wall_thickness_mm, standard_citation
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (tenant_id, pipe_standard, nominal_dn, schedule_code)
                            DO NOTHING
                            """,
                            (
                                uuid4(),
                                tenant_id,
                                str(ps.get("pipe_standard", "ASME_B36_10M")),
                                int(ps.get("nominal_dn", 50)),
                                str(ps.get("nps_label", "2")),
                                str(ps.get("schedule_code", "SCH_40")),
                                Decimal(str(ps.get("pipe_od_mm", "60.3"))),
                                Decimal(str(ps.get("wall_thickness_mm", "3.91"))),
                                str(ps.get("standard_citation") or citation),
                            ),
                        )

                    for ts in rec.get("thread_specs", ()) if isinstance(rec.get("thread_specs"), Sequence) else ():
                        if not isinstance(ts, Mapping):
                            continue
                        await cur.execute(
                            """
                            INSERT INTO supply_normative_thread_specs (
                                thread_spec_id, tenant_id, thread_standard, size_code,
                                nominal_dn, is_tapered, flank_angle_deg, tpi_or_pitch_mm,
                                major_od_mm, minor_clear_id_mm, standard_citation
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (tenant_id, thread_standard, size_code)
                            DO NOTHING
                            """,
                            (
                                uuid4(),
                                tenant_id,
                                str(ts.get("thread_standard", "ASME_B1_20_1_NPT")),
                                str(ts.get("size_code", "1/2_NPT")),
                                int(ts.get("nominal_dn", 15)),
                                bool(ts.get("is_tapered", True)),
                                Decimal(str(ts.get("flank_angle_deg", "60"))),
                                Decimal(str(ts.get("tpi_or_pitch_mm", "14"))),
                                Decimal(str(ts.get("major_od_mm", "21.34"))),
                                Decimal(str(ts.get("minor_clear_id_mm", "17.8"))),
                                str(ts.get("standard_citation") or citation),
                            ),
                        )

                    for kn in rec.get("kg_nodes", ()) if isinstance(rec.get("kg_nodes"), Sequence) else ():
                        if not isinstance(kn, Mapping):
                            continue
                        await cur.execute(
                            """
                            INSERT INTO supply_statutory_kg_nodes (
                                tenant_id, kg_node_id, node_kind, display_label,
                                net_surface_temp_ceiling_c, dominance_rank
                            )
                            VALUES (%s, %s, %s, %s, %s, %s)
                            ON CONFLICT (tenant_id, kg_node_id) DO NOTHING
                            """,
                            (
                                tenant_id,
                                str(kn.get("kg_node_id", "ATEX_ZONE_1")),
                                str(kn.get("node_kind", "JURISDICTION_REGIME")),
                                str(kn.get("display_label", "ATEX Zone 1")),
                                Decimal(str(kn["net_surface_temp_ceiling_c"])) if kn.get("net_surface_temp_ceiling_c") is not None else None,
                                int(kn.get("dominance_rank") or 1),
                            ),
                        )

                    for ke in rec.get("kg_edges", ()) if isinstance(rec.get("kg_edges"), Sequence) else ():
                        if not isinstance(ke, Mapping):
                            continue
                        await cur.execute(
                            """
                            INSERT INTO supply_statutory_kg_edges (
                                kg_edge_id, tenant_id, source_node_id, edge_predicate,
                                target_node_id, standard_or_anchor_ref
                            )
                            VALUES (%s, %s, %s, %s, %s, %s)
                            ON CONFLICT (tenant_id, source_node_id, edge_predicate, target_node_id)
                            DO NOTHING
                            """,
                            (
                                uuid4(),
                                tenant_id,
                                str(ke.get("source_node_id", "")),
                                str(ke.get("edge_predicate", "SUBSUMES")),
                                str(ke.get("target_node_id", "")),
                                str(ke.get("standard_or_anchor_ref") or citation),
                            ),
                        )

                idemp_key = _sha256_json({"tenant_id": str(tenant_id), "packs": ratified_codes, "rationale": rationale})
                await cur.execute(
                    """
                    INSERT INTO supply_transactional_outbox (
                        event_id, tenant_id, event_type, event_idempotency_key,
                        target_family_code, family_epoch, payload_json
                    )
                    VALUES (%s, %s, 'NORMATIVE_PACK_RATIFIED', %s, '*', 1, %s::jsonb)
                    ON CONFLICT (tenant_id, event_idempotency_key) DO NOTHING
                    """,
                    (
                        uuid4(),
                        tenant_id,
                        idemp_key,
                        json.dumps({"ratified_packs": ratified_codes, "rationale": rationale}),
                    ),
                )
                await cur.execute("SELECT public.supply_post_dml_wal_lsn()")
                lsn_row = await cur.fetchone()
                self._last_wal_lsn = str(lsn_row[0]) if (lsn_row and lsn_row[0] is not None) else None
        return {"ratified_packs": ratified_codes, "ratified_at_utc": _now_utc_iso()}

    async def load_hydrotest_divisor_pins(
        self,
        tenant_id: UUID,
    ) -> dict[tuple[str, str], JsonObject]:
        out: dict[tuple[str, str], JsonObject] = {}
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT overlay_id, target_family_code, scope_tuple_key,
                           trim(premise_bbox_sha256), test_to_mawp_divisor,
                           override_p_max_bar_g, override_t_max_c,
                           ratified_by_steward_oid, steward_pin_id, rationale
                      FROM v_supply_physics_steward_overlays
                     WHERE tenant_id = %s
                       AND lifecycle_state = 'ACTIVE'
                       AND rebase_state = 'ACTIVE_CLEAN'
                    """,
                    (tenant_id,),
                )
                for (
                    ov_id,
                    fam_c,
                    scope_k,
                    prem_sha,
                    div_v,
                    ov_p,
                    ov_t,
                    st_oid,
                    pin_id,
                    rat,
                ) in await cur.fetchall():
                    key = (str(fam_c), str(scope_k or "DEFAULT"))
                    out[key] = {
                        "overlay_id": str(ov_id),
                        "family_code": str(fam_c),
                        "scope_tuple_key": str(scope_k or "DEFAULT"),
                        "premise_bbox_sha256": str(prem_sha or ""),
                        "test_to_mawp_divisor": str(div_v) if div_v is not None else None,
                        "override_p_max_bar_g": str(ov_p) if ov_p is not None else None,
                        "override_t_max_c": str(ov_t) if ov_t is not None else None,
                        "ratified_by_steward_oid": str(st_oid) if st_oid else "",
                        "steward_pin_id": str(pin_id) if pin_id else "",
                        "rationale": str(rat or ""),
                    }
        return out

    async def upsert_hydrotest_divisor_pin(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        family_code: str,
        scope_tuple_key: str,
        test_to_mawp_divisor: Decimal,
        premise_bbox_sha256: str,
        rationale: str,
        override_p_max_bar_g: Decimal | None = None,
    ) -> JsonObject:
        fam_u = family_code.strip().upper()
        target_path = f"hydrotest_divisor:{scope_tuple_key}"
        overlay_id = uuid4()
        pin_id = uuid4()
        payload = {
            "scope_tuple_key": scope_tuple_key,
            "test_to_mawp_divisor": str(test_to_mawp_divisor),
            "override_p_max_bar_g": str(override_p_max_bar_g) if override_p_max_bar_g is not None else None,
        }
        prem_sha = (premise_bbox_sha256 or _sha256_json({"family": fam_u, "scope": scope_tuple_key}))[:64].ljust(64, "0")
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                sig_hex, _notary_key_id, _p_sha = await self._sign_workbench_governance_payload(
                    cur,
                    tenant_id=tenant_id,
                    payload={
                        "tenant_id": str(tenant_id),
                        "overlay_id": str(overlay_id),
                        "family_code": fam_u,
                        "target_field_path": target_path,
                        "actor_oid": str(actor_oid),
                        "premise_bbox_sha256": prem_sha,
                        "rationale": rationale,
                        **payload,
                    },
                    field_label="notary_ed25519_sig_hex",
                )
                await cur.execute(
                    """
                    UPDATE supply_steward_curation_overlays
                       SET lifecycle_state = 'SUPERSEDED_BY_NEWER_OVERLAY',
                           rebase_state = 'SUPERSEDED_BY_NEWER_OVERLAY',
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND family_code = %s
                       AND variant_partition_key = 'ROOT'
                       AND authority_domain = 't_physics'
                       AND target_field_path = %s
                       AND lifecycle_state = 'ACTIVE'
                    """,
                    (tenant_id, fam_u, target_path),
                )
                await cur.execute(
                    """
                    INSERT INTO supply_steward_curation_overlays (
                        overlay_id, tenant_id, family_code, variant_partition_key,
                        authority_domain, overlay_domain, premise_mode, target_field_path,
                        premise_bbox_sha256, overlay_value_json, test_to_mawp_divisor,
                        override_p_max_bar_g, is_safety_widening_or_bound,
                        steward_oid, steward_pin_id, roles_exercised,
                        notary_ed25519_sig_hex, rationale
                    )
                    VALUES (
                        %s, %s, %s, 'ROOT',
                        't_physics', 'PHYSICS_DIVISOR_AND_BOUND_PIN', 'EXACT_BBOX_DIGEST', %s,
                        %s, %s::jsonb, %s,
                        %s, TRUE,
                        %s, %s, %s,
                        %s, %s
                    )
                    """,
                    (
                        overlay_id,
                        tenant_id,
                        fam_u,
                        target_path,
                        prem_sha,
                        json.dumps(payload),
                        test_to_mawp_divisor,
                        override_p_max_bar_g,
                        actor_oid,
                        pin_id,
                        ["SAFETY_APPROVER"],
                        sig_hex,
                        rationale,
                    ),
                )
                idemp_key = _sha256_json({"overlay_id": str(overlay_id), "family": fam_u})
                await cur.execute(
                    """
                    INSERT INTO supply_transactional_outbox (
                        event_id, tenant_id, event_type, event_idempotency_key,
                        target_family_code, family_epoch, payload_json
                    )
                    VALUES (%s, %s, 'STEWARD_POLICY_OR_OVERLAY_PINNED', %s, %s, 1, %s::jsonb)
                    ON CONFLICT (tenant_id, event_idempotency_key) DO NOTHING
                    """,
                    (uuid4(), tenant_id, idemp_key, fam_u, json.dumps(payload)),
                )
                await cur.execute("SELECT public.supply_post_dml_wal_lsn()")
                lsn_row = await cur.fetchone()
                self._last_wal_lsn = str(lsn_row[0]) if (lsn_row and lsn_row[0] is not None) else None
        return {
            "overlay_id": str(overlay_id),
            "family_code": fam_u,
            "scope_tuple_key": scope_tuple_key,
            "test_to_mawp_divisor": str(test_to_mawp_divisor),
            "premise_bbox_sha256": prem_sha,
            "rationale": rationale,
        }

    async def load_physics_conflict_resolutions(
        self,
        tenant_id: UUID,
    ) -> dict[str, JsonObject]:
        out: dict[str, JsonObject] = {}
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT overlay_id, family_code, target_field_path,
                           trim(premise_bbox_sha256), override_t_max_c,
                           steward_oid, steward_pin_id, rationale
                      FROM supply_steward_curation_overlays
                     WHERE tenant_id = %s
                       AND overlay_domain = 'SEMILATTICE_FIELD_PIN'
                       AND authority_domain = 't_physics'
                       AND override_t_max_c IS NOT NULL
                       AND lifecycle_state = 'ACTIVE'
                       AND rebase_state = 'ACTIVE_CLEAN'
                    """,
                    (tenant_id,),
                )
                for ov_id, fam_c, f_path, prem_sha, ov_t, st_oid, pin_id, rat in await cur.fetchall():
                    key = str(f_path).removeprefix("conflict_ticket:")
                    out[key] = {
                        "overlay_id": str(ov_id),
                        "ticket_id": key,
                        "family_code": str(fam_c),
                        "premise_bbox_sha256": str(prem_sha or ""),
                        "chosen_t_max_c": str(ov_t) if ov_t is not None else None,
                        "steward_oid": str(st_oid) if st_oid else "",
                        "steward_pin_id": str(pin_id) if pin_id else "",
                        "rationale": str(rat or ""),
                    }
        return out

    async def upsert_physics_conflict_resolution(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        ticket_id: str,
        chosen_t_max_c: Decimal | None,
        rationale: str,
    ) -> JsonObject:
        overlay_id = uuid4()
        pin_id = uuid4()
        target_path = f"conflict_ticket:{ticket_id}"
        payload = {
            "ticket_id": ticket_id,
            "chosen_t_max_c": str(chosen_t_max_c) if chosen_t_max_c is not None else None,
            "rationale": rationale,
        }
        prem_sha = _sha256_json({"ticket_id": ticket_id})
        fam_code = ticket_id.split(":")[0].upper() if ":" in ticket_id else "GENERIC"
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                sig_hex, _notary_key_id, _p_sha = await self._sign_workbench_governance_payload(
                    cur,
                    tenant_id=tenant_id,
                    payload={
                        "tenant_id": str(tenant_id),
                        "overlay_id": str(overlay_id),
                        "family_code": fam_code,
                        "target_field_path": target_path,
                        "actor_oid": str(actor_oid),
                        **payload,
                    },
                    field_label="notary_ed25519_sig_hex",
                )
                await cur.execute(
                    """
                    UPDATE supply_steward_curation_overlays
                       SET lifecycle_state = 'SUPERSEDED_BY_NEWER_OVERLAY',
                           rebase_state = 'SUPERSEDED_BY_NEWER_OVERLAY',
                           updated_at_utc = NOW()
                     WHERE tenant_id = %s
                       AND family_code = %s
                       AND variant_partition_key = %s
                       AND authority_domain = %s
                       AND target_field_path = %s
                       AND lifecycle_state = 'ACTIVE'
                    """,
                    (tenant_id, fam_code, "ROOT", "t_physics", target_path),
                )
                await cur.execute(
                    """
                    INSERT INTO supply_steward_curation_overlays (
                        overlay_id, tenant_id, family_code, variant_partition_key,
                        authority_domain, overlay_domain, premise_mode, target_field_path,
                        premise_bbox_sha256, overlay_value_json, override_t_max_c,
                        is_safety_widening_or_bound, steward_oid, steward_pin_id,
                        roles_exercised, notary_ed25519_sig_hex, rationale
                    )
                    VALUES (
                        %s, %s, %s, %s,
                        %s, 'SEMILATTICE_FIELD_PIN', 'EXACT_BBOX_DIGEST', %s,
                        %s, %s::jsonb, %s,
                        TRUE, %s, %s,
                        %s, %s, %s
                    )
                    """,
                    (
                        overlay_id,
                        tenant_id,
                        fam_code,
                        "ROOT",
                        "t_physics",
                        target_path,
                        prem_sha,
                        json.dumps(payload),
                        chosen_t_max_c,
                        actor_oid,
                        pin_id,
                        ["SAFETY_APPROVER"],
                        sig_hex,
                        rationale,
                    ),
                )
                await cur.execute(
                    """
                    INSERT INTO supply_transactional_outbox (
                        event_id, tenant_id, event_type, event_idempotency_key,
                        target_family_code, family_epoch, payload_json
                    )
                    VALUES (%s, %s, 'STEWARD_POLICY_OR_OVERLAY_PINNED', %s, %s, 1, %s::jsonb)
                    ON CONFLICT (tenant_id, event_idempotency_key) DO NOTHING
                    """,
                    (uuid4(), tenant_id, _sha256_json({"overlay_id": str(overlay_id)}), fam_code, json.dumps(payload)),
                )
                await cur.execute("SELECT public.supply_post_dml_wal_lsn()")
                lsn_row = await cur.fetchone()
                self._last_wal_lsn = str(lsn_row[0]) if (lsn_row and lsn_row[0] is not None) else None
        return payload

    async def list_statutory_certificates(
        self,
        tenant_id: UUID,
    ) -> tuple[StatutoryCertificateRecord, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT cert_id, cert_number, jurisdiction_code, issuing_notified_body,
                           valid_from_date, valid_until_date, lifecycle_status, covered_families
                      FROM supply_statutory_cert_artifacts
                     WHERE tenant_id = %s
                     ORDER BY cert_number ASC
                    """,
                    (tenant_id,),
                )
                rows = await cur.fetchall()
        return tuple(
            StatutoryCertificateRecord(
                cert_id=str(r[0]),
                cert_number=str(r[1]),
                jurisdiction_code=str(r[2]),
                issuing_notified_body=str(r[3]),
                valid_from_date=r[4],
                valid_until_date=r[5],
                lifecycle_status=str(r[6]),
                covered_families=tuple(str(f) for f in (r[7] or ())),
            )
            for r in rows
        )

    async def upsert_statutory_certificate_record(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        certificate: StatutoryCertificateRecord,
    ) -> StatutoryCertificateRecord:
        from src.adapters.driven.security.pg_worm_notary_adapter import (
            PostgresWormGovernanceNotaryAdapter,
        )
        from src.core.shared_kernel.worm_ledger import (
            WormGovernanceEventType,
            WormGovernancePinInput,
        )

        if self._worm_notary is None:
            raise PermissionError("WORKBENCH_GOVERNANCE_NOTARY_REQUIRED")
        cert_uuid = UUID(str(certificate.cert_id)) if len(str(certificate.cert_id)) == 36 else uuid4()
        worm_event_id = uuid4()
        decision_payload = {
            "tenant_id": str(tenant_id),
            "cert_id": str(cert_uuid),
            "actor_oid": str(actor_oid),
            **certificate.to_dict(),
        }
        payload_sha = _sha256_json(decision_payload)
        cert_evt_type = (
            WormGovernanceEventType.STATUTORY_CERT_REVOKED
            if certificate.lifecycle_status != "ACTIVE"
            else WormGovernanceEventType.STATUTORY_CERT_RATIFIED
        )
        pin_in = WormGovernancePinInput(
            event_id=worm_event_id,
            tenant_id=tenant_id,
            event_type=cert_evt_type,
            file_sha256=payload_sha,
            entra_tid=tenant_id,
            entra_oid=actor_oid,
            actor_display_snapshot=str(actor_oid),
            roles_exercised=("SAFETY_APPROVER",),
            token_uti=f"cert-upsert:{cert_uuid}:{worm_event_id}",
            auth_mode="ENTRA_OIDC_V2",
            reason_code="STATUTORY_CERT_UPSERT",
            decision_payload=decision_payload,
        )
        pre_pin_row = (
            None
            if isinstance(self._worm_notary, PostgresWormGovernanceNotaryAdapter)
            else await self._worm_notary.append_signed_governance_pin(pin_in)
        )
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                pin_row = (
                    await self._worm_notary.append_signed_governance_pin_in_cur(cur, pin_in)
                    if isinstance(self._worm_notary, PostgresWormGovernanceNotaryAdapter)
                    else pre_pin_row
                )
                assert pin_row is not None
                sig_hex = assert_non_forged_ed25519_sig_hex(
                    pin_row.notary_ed25519_sig_hex,
                    field_label="ed25519_notary_sig",
                )
                await cur.execute(
                    """
                    INSERT INTO supply_statutory_kg_nodes (
                        tenant_id, kg_node_id, node_kind, display_label
                    )
                    VALUES (%s, %s, 'JURISDICTION_REGIME', %s)
                    ON CONFLICT (tenant_id, kg_node_id) DO NOTHING
                    """,
                    (tenant_id, certificate.jurisdiction_code, certificate.jurisdiction_code),
                )
                await cur.execute(
                    """
                    INSERT INTO supply_statutory_cert_artifacts (
                        cert_id, tenant_id, cert_number, jurisdiction_code,
                        issuing_notified_body, valid_from_date, valid_until_date,
                        lifecycle_status, covered_families, scope_summary,
                        approved_by_entra_oid, worm_governance_event_id, ed25519_notary_sig
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (tenant_id, jurisdiction_code, cert_number) DO UPDATE SET
                        issuing_notified_body    = EXCLUDED.issuing_notified_body,
                        valid_from_date          = EXCLUDED.valid_from_date,
                        valid_until_date         = EXCLUDED.valid_until_date,
                        lifecycle_status         = EXCLUDED.lifecycle_status,
                        covered_families         = EXCLUDED.covered_families,
                        scope_summary            = EXCLUDED.scope_summary,
                        approved_by_entra_oid    = EXCLUDED.approved_by_entra_oid,
                        worm_governance_event_id = EXCLUDED.worm_governance_event_id,
                        ed25519_notary_sig       = EXCLUDED.ed25519_notary_sig,
                        updated_at_utc           = NOW()
                    """,
                    (
                        cert_uuid,
                        tenant_id,
                        certificate.cert_number,
                        certificate.jurisdiction_code,
                        certificate.issuing_notified_body,
                        certificate.valid_from_date,
                        certificate.valid_until_date,
                        certificate.lifecycle_status,
                        list(certificate.covered_families),
                        f"{certificate.jurisdiction_code} {certificate.cert_number}",
                        actor_oid,
                        worm_event_id,
                        sig_hex,
                    ),
                )
                target_fam = certificate.covered_families[0] if certificate.covered_families else "*"
                await cur.execute(
                    """
                    INSERT INTO supply_transactional_outbox (
                        event_id, tenant_id, event_type, event_idempotency_key,
                        target_family_code, family_epoch, payload_json
                    )
                    VALUES (%s, %s, 'STATUTORY_CERT_CHANGED', %s, %s, 1, %s::jsonb)
                    ON CONFLICT (tenant_id, event_idempotency_key) DO NOTHING
                    """,
                    (
                        uuid4(),
                        tenant_id,
                        _sha256_json({"cert_id": str(cert_uuid), "status": certificate.lifecycle_status}),
                        target_fam,
                        json.dumps(certificate.to_dict(), default=str),
                    ),
                )
                await cur.execute("SELECT public.supply_post_dml_wal_lsn()")
                lsn_row = await cur.fetchone()
                self._last_wal_lsn = str(lsn_row[0]) if (lsn_row and lsn_row[0] is not None) else None
        return certificate

    async def _persist_family_safety_ir_tables_in_cur(
        self,
        cur: Any,
        *,
        tenant_id: UUID,
        build_id: UUID,
        family_code: str,
        variant_partition_key: str,
        pt_ast: CompiledFamilyPTEnvelopeAST,
        corr_ast: CompiledCorrosionMatrixAST,
        clear_ast: CompiledClearanceMatrixAST,
        stat_ast: CompiledStatutoryHypergraphAST,
    ) -> None:
        unit_sha = _sha256_json({"family": family_code, "variant": variant_partition_key})
        for cell in pt_ast.step_cells:
            p_bound_val = cell.p_max_bar_g if cell.p_max_bar_g is not None else cell.raw_hydrotest_bar_g
            hydro_meta: JsonObject = {}
            if cell.pressure_basis_kind is PressureBasisKind.HYDROSTATIC_TEST_ONLY:
                raw_bar = p_bound_val if p_bound_val is not None else Decimal("4.903325")
                kgf_val = (raw_bar / Decimal("0.980665")).quantize(Decimal("0.1"))
                rec_div = "2.000" if "POLYMER" in cell.scope_tuple_key.upper() else "1.500"
                hydro_meta = {
                    "raw_test_pressure_bar_g": str(raw_bar),
                    "raw_test_pressure_label": f"{kgf_val} kgf/cm2",
                    "recommended_min_divisor": rec_div,
                    "premise_bbox_sha256": _sha256_json(
                        {"family": family_code, "scope": cell.scope_tuple_key, "unit_sha": unit_sha}
                    ),
                }
            await cur.execute(
                """
                INSERT INTO supply_physics_ir_nodes (
                    ir_node_id, tenant_id, unit_sha256, target_family_code,
                    variant_partition_key, scope_tuple_key, service_regime,
                    pressure_basis_kind, thermal_zone, regime_forbidden,
                    p_min_bar_g, p_bound_bar_g, overpressure_hydro_bar_g,
                    t_min_c, t_max_c, min_sg_at_op_temp,
                    anchor_id, source_filename, source_page_number, bbox_bps_json,
                    hydrotest_queue_meta_json
                )
                VALUES (
                    %s, %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s, %s::jsonb,
                    %s::jsonb
                )
                ON CONFLICT (
                    tenant_id, target_family_code, variant_partition_key,
                    scope_tuple_key, service_regime, thermal_zone, unit_sha256
                ) DO UPDATE SET
                    pressure_basis_kind       = EXCLUDED.pressure_basis_kind,
                    regime_forbidden          = EXCLUDED.regime_forbidden,
                    p_min_bar_g               = EXCLUDED.p_min_bar_g,
                    p_bound_bar_g             = EXCLUDED.p_bound_bar_g,
                    overpressure_hydro_bar_g  = EXCLUDED.overpressure_hydro_bar_g,
                    t_min_c                   = EXCLUDED.t_min_c,
                    t_max_c                   = EXCLUDED.t_max_c,
                    hydrotest_queue_meta_json = EXCLUDED.hydrotest_queue_meta_json,
                    is_active_row             = TRUE
                """,
                (
                    uuid4(),
                    tenant_id,
                    unit_sha,
                    family_code,
                    variant_partition_key,
                    cell.scope_tuple_key,
                    cell.service_regime,
                    cell.pressure_basis_kind.value,
                    ThermalZoneKind.Z1_WETTED_PROCESS.value,
                    cell.regime_forbidden,
                    cell.p_min_bar_g,
                    p_bound_val,
                    cell.raw_hydrotest_bar_g,
                    cell.t_min_c,
                    cell.t_max_c,
                    cell.min_sg_at_op_temp,
                    cell.anchor_id or "anc-ir",
                    f"{family_code}.pdf",
                    1,
                    json.dumps({"x0_bps": 1000, "y0_bps": 1000, "x1_bps": 9000, "y1_bps": 2000}),
                    json.dumps(hydro_meta),
                ),
            )
        for mod_rule in pt_ast.modifier_rules:
            await cur.execute(
                """
                INSERT INTO supply_physics_ir_edges (
                    ir_edge_id, tenant_id, extraction_gen, unit_sha256,
                    from_family_code, variant_partition_key, slot_lexorank, option_token,
                    edge_kind, required_modifier_kind, modifier_regime_key, is_active_row
                ) VALUES (%s, %s, 1, %s, %s, %s, %s, %s, 'REQUIRES_SAFETY_MODIFIER', %s, %s, TRUE)
                ON CONFLICT (ir_edge_id) DO NOTHING
                """,
                (
                    uuid4(),
                    tenant_id,
                    unit_sha,
                    family_code,
                    variant_partition_key,
                    "0010",
                    mod_rule.modifier_code,
                    mod_rule.modifier_code,
                    mod_rule.regime_key,
                ),
            )
        for role_bind in corr_ast.default_role_bindings:
            await cur.execute(
                """
                INSERT INTO supply_family_wetted_role_maps (
                    role_map_id, tenant_id, family_code, variant_partition_key,
                    wetted_role, source_slot_lexorank, fixed_material_code,
                    shield_code, liner_thickness_mm, substrate_material_code
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (tenant_id, family_code, variant_partition_key, wetted_role) DO UPDATE SET
                    fixed_material_code = EXCLUDED.fixed_material_code,
                    shield_code = EXCLUDED.shield_code,
                    liner_thickness_mm = EXCLUDED.liner_thickness_mm,
                    substrate_material_code = EXCLUDED.substrate_material_code
                """,
                (
                    uuid4(),
                    tenant_id,
                    family_code,
                    variant_partition_key,
                    role_bind.wetted_role,
                    None,
                    role_bind.material_code,
                    role_bind.shield_code,
                    role_bind.liner_thickness_mm,
                    role_bind.substrate_material_code,
                ),
            )
        for band in corr_ast.bands[:10]:
            await cur.execute(
                """
                INSERT INTO supply_chemical_species (tenant_id, species_id, canonical_name)
                VALUES (%s, %s, %s)
                ON CONFLICT (tenant_id, species_id) DO NOTHING
                """,
                (tenant_id, band.species_id, band.species_id),
            )
            await cur.execute(
                """
                INSERT INTO supply_brochure_fluid_ir_claims (
                    claim_id, tenant_id, unit_sha256, slice_authority_tier,
                    family_code, variant_partition_key, species_id, wetted_role,
                    material_code, conc_min_pct, conc_max_pct, t_min_c, t_max_c,
                    claimed_verdict_state, widens_normative_t3_veto
                ) VALUES (
                    %s, %s, %s, 'TIER_C1',
                    %s, %s, %s, 'CHAMBER_OR_BODY',
                    %s, %s, %s, %s, %s,
                    %s, FALSE
                )
                ON CONFLICT (claim_id) DO NOTHING
                """,
                (
                    uuid4(),
                    tenant_id,
                    unit_sha,
                    family_code,
                    variant_partition_key,
                    band.species_id,
                    band.material_code,
                    band.conc_min_pct,
                    band.conc_max_pct,
                    band.t_min_c,
                    band.t_max_c,
                    band.verdict_state.value,
                ),
            )
        for ins_env in clear_ast.insertion_specs:
            await cur.execute(
                """
                INSERT INTO supply_family_insertion_envelopes (
                    insertion_envelope_id, tenant_id, family_code, variant_partition_key,
                    series_option_scope, wetted_option_scope, mounting_topology,
                    insertion_direction, rigid_insertion_od_mm, folded_insertion_od_mm,
                    min_radial_clearance_mm, max_nozzle_standoff_mm, min_fluid_sg_required,
                    tw_internal_bore_id_mm, external_chamber_siblings, unit_sha256
                ) VALUES (
                    %s, %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s
                )
                ON CONFLICT (tenant_id, family_code, variant_partition_key, series_option_scope, wetted_option_scope)
                DO UPDATE SET
                    mounting_topology = EXCLUDED.mounting_topology,
                    rigid_insertion_od_mm = EXCLUDED.rigid_insertion_od_mm,
                    min_radial_clearance_mm = EXCLUDED.min_radial_clearance_mm,
                    external_chamber_siblings = EXCLUDED.external_chamber_siblings
                """,
                (
                    uuid4(),
                    tenant_id,
                    family_code,
                    variant_partition_key,
                    ins_env.option_code,
                    "*",
                    ins_env.mounting_topology.value,
                    ins_env.insertion_direction.value,
                    ins_env.rigid_insertion_od_mm,
                    ins_env.folded_insertion_od_mm,
                    ins_env.min_radial_clearance_mm,
                    ins_env.max_nozzle_standoff_mm,
                    ins_env.min_fluid_sg_required,
                    ins_env.tw_internal_bore_id_mm,
                    list(ins_env.external_chamber_siblings),
                    unit_sha,
                ),
            )
        for gr in stat_ast.grants:
            await cur.execute(
                """
                INSERT INTO supply_statutory_kg_nodes (tenant_id, kg_node_id, node_kind, display_label)
                VALUES (%s, %s, 'JURISDICTION_REGIME', %s)
                ON CONFLICT (tenant_id, kg_node_id) DO NOTHING
                """,
                (tenant_id, gr.jurisdiction_code, gr.jurisdiction_code),
            )
            await cur.execute(
                """
                INSERT INTO supply_statutory_grant_hyperedges (
                    grant_hyperedge_id, tenant_id, evidence_tier, family_code,
                    variant_partition_key, equipment_ignition_class, jurisdiction_code,
                    atmosphere_medium, granted_epl_zone, granted_ignition_group,
                    granted_temp_class, protection_concept, cert_amb_min_c, cert_amb_max_c,
                    cert_process_neck_max_c, self_heating_rise_k, unit_sha256
                ) VALUES (
                    %s, %s, 'T2_BROCHURE_TEXT_CLAIM', %s,
                    %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s
                )
                ON CONFLICT (grant_hyperedge_id) DO NOTHING
                """,
                (
                    uuid4(),
                    tenant_id,
                    family_code,
                    variant_partition_key,
                    gr.equipment_ignition_class.value,
                    gr.jurisdiction_code,
                    gr.atmosphere_medium.value,
                    gr.granted_epl_zone,
                    gr.granted_ignition_group,
                    gr.granted_temp_class,
                    gr.protection_concept,
                    gr.cert_amb_min_c,
                    gr.cert_amb_max_c,
                    gr.cert_process_neck_max_c,
                    gr.self_heating_rise_k,
                    unit_sha,
                ),
            )

        for opt_tbl, opt_ast in (
            ("supply_compiled_wetted_vectors", corr_ast.to_dict()),
            ("supply_flange_dimensional_standards", {"insertion_specs": len(clear_ast.insertion_specs)}),
            ("supply_compiled_clearance_rules", clear_ast.to_dict()),
            ("supply_ex_gas_temp_lattices", stat_ast.to_dict()),
        ):
            await cur.execute("SELECT to_regclass(%s) IS NOT NULL", (f"public.{opt_tbl}",))
            if bool((await cur.fetchone() or (False,))[0]):
                await cur.execute(
                    f"""
                    INSERT INTO {opt_tbl} (tenant_id, build_id, family_code, payload_json)
                    VALUES (%s, %s, %s, %s::jsonb)
                    ON CONFLICT DO NOTHING
                    """,
                    (tenant_id, build_id, family_code, json.dumps(opt_ast, separators=(",", ":"), default=str)),
                )

    async def save_lowered_family_safety_asts(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None,
        pt_asts: Mapping[tuple[str, str], CompiledFamilyPTEnvelopeAST],
        corrosion_asts: Mapping[tuple[str, str], CompiledCorrosionMatrixAST],
        clearance_asts: Mapping[tuple[str, str], CompiledClearanceMatrixAST],
        statutory_asts: Mapping[tuple[str, str], CompiledStatutoryHypergraphAST],
    ) -> dict[str, int]:
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                eff_build_id = build_id
                if eff_build_id is None:
                    await cur.execute(
                        """
                        SELECT build_id
                          FROM supply_compilation_builds
                         WHERE tenant_id = %s AND build_state = 'DRAFT_ROLLING'
                         LIMIT 1
                        """,
                        (tenant_id,),
                    )
                    b_row = await cur.fetchone()
                    eff_build_id = UUID(str(b_row[0])) if b_row else uuid4()

                all_keys = sorted(
                    set(pt_asts.keys())
                    | set(corrosion_asts.keys())
                    | set(clearance_asts.keys())
                    | set(statutory_asts.keys())
                )
                for fam_c, part_k in all_keys:
                    if (fam_c, part_k) in pt_asts:
                        pt_obj = pt_asts[(fam_c, part_k)]
                        pt_dict = pt_obj.to_dict()
                        await cur.execute(
                            """
                            INSERT INTO supply_compiled_pt_envelope_asts (
                                tenant_id, build_id, family_code, variant_partition_key,
                                has_unpinned_hydrotest, ratified_curve_count,
                                lowered_envelope_ast_json, ast_sha256, compiled_at_utc
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s, NOW())
                            ON CONFLICT (tenant_id, build_id, family_code, variant_partition_key) DO UPDATE SET
                                has_unpinned_hydrotest    = EXCLUDED.has_unpinned_hydrotest,
                                ratified_curve_count      = EXCLUDED.ratified_curve_count,
                                lowered_envelope_ast_json = EXCLUDED.lowered_envelope_ast_json,
                                ast_sha256                = EXCLUDED.ast_sha256,
                                compiled_at_utc           = NOW()
                            """,
                            (
                                tenant_id,
                                eff_build_id,
                                fam_c,
                                part_k,
                                bool(pt_obj.unconverted_hydrotest_scopes),
                                len(pt_obj.referenced_curves),
                                json.dumps(pt_dict, default=str),
                                _sha256_json(pt_dict),
                            ),
                        )
                    if (fam_c, part_k) in corrosion_asts:
                        co_obj = corrosion_asts[(fam_c, part_k)]
                        co_dict = co_obj.to_dict()
                        await cur.execute(
                            """
                            INSERT INTO supply_compiled_corrosion_asts (
                                tenant_id, build_id, family_code, variant_partition_key,
                                ratified_source_count, lowered_corrosion_ast_json, ast_sha256, compiled_at_utc
                            )
                            VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s, NOW())
                            ON CONFLICT (tenant_id, build_id, family_code, variant_partition_key) DO UPDATE SET
                                ratified_source_count      = EXCLUDED.ratified_source_count,
                                lowered_corrosion_ast_json = EXCLUDED.lowered_corrosion_ast_json,
                                ast_sha256                 = EXCLUDED.ast_sha256,
                                compiled_at_utc            = NOW()
                            """,
                            (
                                tenant_id,
                                eff_build_id,
                                fam_c,
                                part_k,
                                1,
                                json.dumps(co_dict, default=str),
                                _sha256_json(co_dict),
                            ),
                        )
                    if (fam_c, part_k) in clearance_asts:
                        cl_obj = clearance_asts[(fam_c, part_k)]
                        cl_dict = cl_obj.to_dict()
                        await cur.execute(
                            """
                            INSERT INTO supply_compiled_clearance_asts (
                                tenant_id, build_id, family_code, variant_partition_key,
                                dt04_completeness_verified, lowered_clearance_ast_json, ast_sha256, compiled_at_utc
                            )
                            VALUES (%s, %s, %s, %s, TRUE, %s::jsonb, %s, NOW())
                            ON CONFLICT (tenant_id, build_id, family_code, variant_partition_key) DO UPDATE SET
                                lowered_clearance_ast_json = EXCLUDED.lowered_clearance_ast_json,
                                ast_sha256                 = EXCLUDED.ast_sha256,
                                compiled_at_utc            = NOW()
                            """,
                            (
                                tenant_id,
                                eff_build_id,
                                fam_c,
                                part_k,
                                json.dumps(cl_dict, default=str),
                                _sha256_json(cl_dict),
                            ),
                        )
                    if (fam_c, part_k) in statutory_asts:
                        st_obj = statutory_asts[(fam_c, part_k)]
                        st_dict = st_obj.to_dict()
                        await cur.execute(
                            """
                            INSERT INTO supply_compiled_statutory_asts (
                                tenant_id, build_id, family_code, variant_partition_key,
                                dt05_completeness_verified, lowered_statutory_ast_json, ast_sha256, compiled_at_utc
                            )
                            VALUES (%s, %s, %s, %s, TRUE, %s::jsonb, %s, NOW())
                            ON CONFLICT (tenant_id, build_id, family_code, variant_partition_key) DO UPDATE SET
                                lowered_statutory_ast_json = EXCLUDED.lowered_statutory_ast_json,
                                ast_sha256                 = EXCLUDED.ast_sha256,
                                compiled_at_utc            = NOW()
                            """,
                            (
                                tenant_id,
                                eff_build_id,
                                fam_c,
                                part_k,
                                json.dumps(st_dict, default=str),
                                _sha256_json(st_dict),
                            ),
                        )
                    if (
                        (fam_c, part_k) in pt_asts
                        and (fam_c, part_k) in corrosion_asts
                        and (fam_c, part_k) in clearance_asts
                        and (fam_c, part_k) in statutory_asts
                    ):
                        await self._persist_family_safety_ir_tables_in_cur(
                            cur,
                            tenant_id=tenant_id,
                            build_id=eff_build_id,
                            family_code=fam_c,
                            variant_partition_key=part_k,
                            pt_ast=pt_asts[(fam_c, part_k)],
                            corr_ast=corrosion_asts[(fam_c, part_k)],
                            clear_ast=clearance_asts[(fam_c, part_k)],
                            stat_ast=statutory_asts[(fam_c, part_k)],
                        )
        return {
            "pt_asts": len(pt_asts),
            "corrosion_asts": len(corrosion_asts),
            "clearance_asts": len(clearance_asts),
            "statutory_asts": len(statutory_asts),
        }

    async def save_hydrotest_queue_metadata(
        self,
        tenant_id: UUID,
        *,
        divisor_queue: Sequence[HydrotestDivisorQueueItem],
    ) -> None:
        if not divisor_queue:
            return
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                for item in divisor_queue:
                    unit_sha = _sha256_json({"family": item.family_code, "variant": item.variant_partition_key})
                    prov = dict(item.provenance or {})
                    meta: JsonObject = {
                        "raw_test_pressure_bar_g": str(item.printed_test_pressure_bar_g),
                        "raw_test_pressure_label": item.raw_test_pressure_label,
                        "recommended_min_divisor": str(item.normative_min_divisor),
                        "premise_bbox_sha256": item.premise_bbox_sha256,
                        "provenance": prov,
                    }
                    await cur.execute(
                        """
                        INSERT INTO supply_physics_ir_nodes (
                            ir_node_id, tenant_id, unit_sha256, target_family_code,
                            variant_partition_key, scope_tuple_key, service_regime,
                            pressure_basis_kind, thermal_zone, regime_forbidden,
                            p_min_bar_g, p_bound_bar_g, overpressure_hydro_bar_g,
                            t_min_c, t_max_c, min_sg_at_op_temp,
                            anchor_id, source_filename, source_page_number, bbox_bps_json,
                            hydrotest_queue_meta_json
                        )
                        VALUES (
                            %s, %s, %s, %s,
                            %s, %s, %s,
                            %s, %s, %s,
                            %s, %s, %s,
                            %s, %s, %s,
                            %s, %s, %s, %s::jsonb,
                            %s::jsonb
                        )
                        ON CONFLICT (
                            tenant_id, target_family_code, variant_partition_key,
                            scope_tuple_key, service_regime, thermal_zone, unit_sha256
                        ) DO UPDATE SET
                            p_bound_bar_g             = EXCLUDED.p_bound_bar_g,
                            overpressure_hydro_bar_g  = EXCLUDED.overpressure_hydro_bar_g,
                            anchor_id                 = EXCLUDED.anchor_id,
                            source_filename           = EXCLUDED.source_filename,
                            source_page_number        = EXCLUDED.source_page_number,
                            bbox_bps_json             = EXCLUDED.bbox_bps_json,
                            hydrotest_queue_meta_json = EXCLUDED.hydrotest_queue_meta_json,
                            is_active_row             = TRUE
                        """,
                        (
                            uuid4(),
                            tenant_id,
                            unit_sha,
                            item.family_code,
                            item.variant_partition_key,
                            item.scope_tuple_key,
                            "LIQUID_SERVICE",
                            PressureBasisKind.HYDROSTATIC_TEST_ONLY.value,
                            ThermalZoneKind.Z1_WETTED_PROCESS.value,
                            False,
                            Decimal("-1.013250"),
                            item.printed_test_pressure_bar_g,
                            item.printed_test_pressure_bar_g,
                            Decimal("0.00"),
                            Decimal("100.00"),
                            None,
                            str(prov.get("anchor_id") or "anc-hydro"),
                            str(prov.get("filename") or f"{item.family_code}.pdf"),
                            int(prov.get("page_number") or 1),
                            json.dumps(prov.get("bbox_bps") or {"x0_bps": 1000, "y0_bps": 1000, "x1_bps": 9000, "y1_bps": 2000}),
                            json.dumps(meta, default=str),
                        ),
                    )

    async def load_cold_hydrotest_divisor_queue(
        self,
        tenant_id: UUID,
        *,
        divisor_pins: Mapping[tuple[str, str], JsonObject] = {},
    ) -> tuple[HydrotestDivisorQueueItem, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT target_family_code, variant_partition_key, scope_tuple_key,
                           p_bound_bar_g, t_max_c, unit_sha256, anchor_id,
                           source_filename, source_page_number, bbox_bps_json,
                           hydrotest_queue_meta_json
                      FROM supply_physics_ir_nodes
                     WHERE tenant_id = %s AND pressure_basis_kind = 'HYDROSTATIC_TEST_ONLY'
                     ORDER BY target_family_code ASC, scope_tuple_key ASC
                    """,
                    (tenant_id,),
                )
                rows = await cur.fetchall()
        out: list[HydrotestDivisorQueueItem] = []
        for r in rows:
            fam_u = str(r[0]).strip().upper()
            part_k = str(r[1] or "ROOT").strip().upper()
            scope_k = str(r[2]).strip()
            if (fam_u, scope_k) in divisor_pins:
                continue
            raw_bar = Decimal(str(r[3] if r[3] is not None else "4.903325"))
            u_sha = str(r[5] or "")
            anc_id = str(r[6] or "anc-hydro")
            src_fn = str(r[7] or f"{fam_u}.pdf")
            src_pg = int(r[8] if r[8] is not None else 1)
            raw_bbox = r[9]
            bbox_obj = (
                json.loads(raw_bbox)
                if isinstance(raw_bbox, str) and raw_bbox.strip()
                else (dict(raw_bbox) if isinstance(raw_bbox, Mapping) else {})
            )
            raw_meta = r[10]
            meta_obj = (
                json.loads(raw_meta)
                if isinstance(raw_meta, str) and raw_meta.strip()
                else (dict(raw_meta) if isinstance(raw_meta, Mapping) else None)
            )
            if meta_obj:
                raw_lbl = str(meta_obj.get("raw_test_pressure_label") or "")
                rec_div_str = str(meta_obj.get("recommended_min_divisor") or "")
                prem_sha = str(meta_obj.get("premise_bbox_sha256") or "")
                prov_obj = meta_obj.get("provenance")
            else:
                raw_lbl = ""
                rec_div_str = ""
                prem_sha = ""
                prov_obj = None

            if not raw_lbl:
                kgf_val = (raw_bar / Decimal("0.980665")).quantize(Decimal("0.1"))
                raw_lbl = f"{kgf_val} kgf/cm2"
            rec_div = (
                Decimal(rec_div_str)
                if rec_div_str
                else (Decimal("2.000") if "POLYMER" in scope_k.upper() else Decimal("1.500"))
            )
            if len(prem_sha) != 64:
                prem_sha = _sha256_json({"family": fam_u, "scope": scope_k, "unit_sha": u_sha})
            eff_prov: JsonObject = (
                dict(prov_obj)
                if isinstance(prov_obj, Mapping) and prov_obj
                else {
                    "filename": src_fn,
                    "page_number": src_pg,
                    "anchor_id": anc_id,
                    "bbox_bps": bbox_obj,
                }
            )
            out.append(
                HydrotestDivisorQueueItem(
                    family_code=fam_u,
                    scope_tuple_key=scope_k,
                    printed_test_pressure_bar_g=raw_bar,
                    normative_min_divisor=rec_div,
                    pinned_divisor=None,
                    derived_mawp_bar_g=None,
                    status="AWAITING_SAFETY_PIN",
                    premise_bbox_sha256=prem_sha,
                    raw_test_pressure_label=raw_lbl,
                    provenance=eff_prov,
                    variant_partition_key=part_k,
                )
            )
        return tuple(out)

    async def load_family_source_anchors(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        variant_partition_key: str = "ROOT",
        source_slices: Sequence[JsonObject] = (),
    ) -> tuple[PdfSpatialAnchorRecord, ...]:
        import zstandard as zstd
        from src.adapters.driven.catalog_compiler.brochure_slice_extractor_adapter import (
            load_cached_pdf_anchors_for_local_slice,
        )

        fam_u = family_code.strip().upper()
        part_u = (variant_partition_key or "ROOT").strip().upper()
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT s.target_family_code, s.variant_partition_key,
                           s.artifact_id, s.unit_indices, a.original_filename
                      FROM supply_source_slices s
                      JOIN supply_source_artifacts a
                        ON a.tenant_id = s.tenant_id
                       AND a.artifact_id = s.artifact_id
                     WHERE s.tenant_id = %s
                       AND s.slice_status = 'ACTIVE'
                    """,
                    (tenant_id,),
                )
                slice_rows = await cur.fetchall()

                await cur.execute(
                    """
                    SELECT r.artifact_id, r.unit_index, c.anchors_blob_uri
                      FROM supply_artifact_unit_refs r
                      JOIN supply_page_extraction_cache c
                        ON c.tenant_id = r.tenant_id
                       AND c.unit_sha256 = r.unit_sha256
                     WHERE r.tenant_id = %s
                       AND r.is_active_ref = TRUE
                    """,
                    (tenant_id,),
                )
                unit_ref_rows = await cur.fetchall()

                await cur.execute(
                    """
                    SELECT artifact_id, anchor_id, block_lexorank, anchor_kind,
                           x0_bps, y0_bps, x1_bps, y1_bps, optical_conf_bps,
                           coord_payload, unit_index, unit_sha256
                      FROM supply_coordinate_anchors
                     WHERE tenant_id = %s
                    """,
                    (tenant_id,),
                )
                coord_rows = await cur.fetchall()

        matched_artifacts: set[str] = set()
        slice_filenames: list[tuple[str, tuple[int, ...]]] = []
        for s_fam, s_part, art_id, u_idx, orig_fn in slice_rows:
            if str(s_fam).strip().upper() == fam_u and str(s_part or "ROOT").strip().upper() == part_u:
                matched_artifacts.add(str(art_id))
                u_tup = tuple(int(x) for x in (u_idx or ())) if isinstance(u_idx, Sequence) and not isinstance(u_idx, (str, bytes)) else ()
                slice_filenames.append((str(orig_fn or ""), u_tup))

        sidecar_by_art_unit_lexo: dict[tuple[str, int, str], Mapping[str, Any]] = {}
        if self._blob_vault is not None and matched_artifacts:
            for art_id, u_idx, blob_uri in unit_ref_rows:
                if str(art_id) not in matched_artifacts or not blob_uri:
                    continue
                try:
                    uri_s = str(blob_uri).strip()
                    if uri_s.startswith("blob://"):
                        container_name, _, blob_name = uri_s[len("blob://") :].partition("/")
                    else:
                        container_name, _, blob_name = uri_s.partition("/")
                    if not container_name or not blob_name:
                        continue
                    raw_zst = await self._blob_vault.get_claim_check_bytes(
                        container_name=container_name,
                        blob_name=blob_name,
                        tenant_id=tenant_id,
                    )
                    decompressed = zstd.ZstdDecompressor().decompress(raw_zst)
                    parsed = json.loads(decompressed.decode("utf-8"))
                    for anc_d in parsed.get("anchors") or ():
                        if isinstance(anc_d, Mapping):
                            sidecar_by_art_unit_lexo[(str(art_id), int(u_idx), str(anc_d.get("block_lexorank") or ""))] = anc_d
                except Exception:
                    logger.warning(
                        "Failed loading spatial anchor sidecar blob '%s' for artifact '%s'",
                        blob_uri,
                        art_id,
                        exc_info=True,
                    )
                    continue

        out: list[PdfSpatialAnchorRecord] = []
        for (
            art_id,
            anc_id,
            lexo,
            a_kind,
            x0,
            y0,
            x1,
            y1,
            conf,
            c_payload,
            u_idx,
            u_sha,
        ) in coord_rows:
            if matched_artifacts and str(art_id) not in matched_artifacts:
                continue
            cp_dict = (
                json.loads(c_payload)
                if isinstance(c_payload, str) and c_payload.strip()
                else (dict(c_payload) if isinstance(c_payload, Mapping) else {})
            )
            sc = sidecar_by_art_unit_lexo.get((str(art_id), int(u_idx), str(lexo)), {})
            md_prev = str(sc.get("markdown_preview") or cp_dict.get("markdown_preview") or "")
            glyph_sha = str(sc.get("glyph_premise_sha256") or cp_dict.get("glyph_premise_sha256") or u_sha or ("a" * 64))
            raw_cells = sc.get("cells") or ()
            cells_tup = tuple(dict(c) for c in raw_cells if isinstance(c, Mapping))
            raw_kv = sc.get("borderless_kv_rows") or ()
            kv_tup = tuple((str(r[0]), str(r[1])) for r in raw_kv if isinstance(r, Sequence) and len(r) >= 2)
            out.append(
                PdfSpatialAnchorRecord(
                    anchor_id=str(anc_id),
                    block_lexorank=str(lexo),
                    anchor_kind=PdfAnchorKind(str(a_kind)),
                    bbox_bps=NormalizedBBoxBps(int(x0), int(y0), int(x1), int(y1)),
                    optical_conf_bps=int(conf),
                    content_angle_cdeg=0,
                    span_angle_cdeg=0,
                    markdown_preview=md_prev,
                    glyph_premise_sha256=glyph_sha,
                    unit_index=int(u_idx),
                    cells=cells_tup,
                    borderless_kv_rows=kv_tup,
                )
            )
        if out:
            return tuple(out)
        if not matched_artifacts:
            return ()

        for sl in source_slices:
            fname = str(sl.get("filename") or sl.get("original_filename") or "")
            raw_u = sl.get("unit_indices")
            u_tup = tuple(int(u) for u in raw_u) if isinstance(raw_u, Sequence) and not isinstance(raw_u, (str, bytes)) else ()
            if fname:
                out.extend(load_cached_pdf_anchors_for_local_slice(fname, unit_indices=u_tup))
        if not out:
            for fname, u_tup in slice_filenames:
                if fname:
                    out.extend(load_cached_pdf_anchors_for_local_slice(fname, unit_indices=u_tup))
        return tuple(out)

    async def load_lowered_family_safety_asts(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None = None,
    ) -> (
        tuple[
            dict[tuple[str, str], CompiledFamilyPTEnvelopeAST],
            dict[tuple[str, str], CompiledCorrosionMatrixAST],
            dict[tuple[str, str], CompiledClearanceMatrixAST],
            dict[tuple[str, str], CompiledStatutoryHypergraphAST],
        ]
        | None
    ):
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                eff_bid = build_id
                if eff_bid is None:
                    await cur.execute(
                        """
                        SELECT build_id
                          FROM supply_compilation_builds
                         WHERE tenant_id = %s AND build_state = 'DRAFT_ROLLING'
                         LIMIT 1
                        """,
                        (tenant_id,),
                    )
                    b_row = await cur.fetchone()
                    if b_row is None:
                        return None
                    eff_bid = UUID(str(b_row[0]))

                await cur.execute(
                    """
                    SELECT family_code, variant_partition_key, lowered_envelope_ast_json
                      FROM supply_compiled_pt_envelope_asts
                     WHERE tenant_id = %s AND build_id = %s
                     ORDER BY family_code ASC, variant_partition_key ASC
                    """,
                    (tenant_id, eff_bid),
                )
                pt_rows = await cur.fetchall()
                if not pt_rows:
                    return None

                await cur.execute(
                    """
                    SELECT family_code, variant_partition_key, lowered_corrosion_ast_json
                      FROM supply_compiled_corrosion_asts
                     WHERE tenant_id = %s AND build_id = %s
                    """,
                    (tenant_id, eff_bid),
                )
                co_rows = await cur.fetchall()

                await cur.execute(
                    """
                    SELECT family_code, variant_partition_key, lowered_clearance_ast_json
                      FROM supply_compiled_clearance_asts
                     WHERE tenant_id = %s AND build_id = %s
                    """,
                    (tenant_id, eff_bid),
                )
                cl_rows = await cur.fetchall()

                await cur.execute(
                    """
                    SELECT family_code, variant_partition_key, lowered_statutory_ast_json
                      FROM supply_compiled_statutory_asts
                     WHERE tenant_id = %s AND build_id = %s
                    """,
                    (tenant_id, eff_bid),
                )
                st_rows = await cur.fetchall()

        pt_out = {
            (str(r[0]), str(r[1])): _pt_ast_from_dict(r[2] if isinstance(r[2], Mapping) else json.loads(str(r[2])))
            for r in pt_rows
        }
        co_out = {
            (str(r[0]), str(r[1])): _corr_ast_from_dict(r[2] if isinstance(r[2], Mapping) else json.loads(str(r[2])))
            for r in co_rows
        }
        cl_out = {
            (str(r[0]), str(r[1])): _clear_ast_from_dict(r[2] if isinstance(r[2], Mapping) else json.loads(str(r[2])))
            for r in cl_rows
        }
        st_out = {
            (str(r[0]), str(r[1])): _stat_ast_from_dict(r[2] if isinstance(r[2], Mapping) else json.loads(str(r[2])))
            for r in st_rows
        }
        if not pt_out:
            return None
        return (pt_out, co_out, cl_out, st_out)


def _opt_dec(val: Any) -> Decimal | None:
    return Decimal(str(val)) if val is not None and str(val) != "" else None


def _pt_ast_from_dict(d: Mapping[str, Any]) -> CompiledFamilyPTEnvelopeAST:
    curves: dict[str, NormativeDeratingCurve] = {}
    for cid, c in (d.get("referenced_curves") or {}).items():
        if isinstance(c, Mapping):
            curves[str(cid)] = NormativeDeratingCurve(
                curve_id=str(c["curve_id"]),
                standard_code=str(c["standard_code"]),
                rating_class_key=str(c["rating_class_key"]),
                material_group_key=str(c["material_group_key"]),
                interpolation_mode=CurveInterpolationMode(str(c["interpolation_mode"])),
                p_min_bar_g=Decimal(str(c["p_min_bar_g"])),
                t_min_c=Decimal(str(c["t_min_c"])),
                t_max_c=Decimal(str(c["t_max_c"])),
                knots=tuple(
                    NormativePTKnot(Decimal(str(k["temp_c"])), Decimal(str(k["p_max_bar_g"])))
                    for k in (c.get("knots") or ())
                ),
                min_test_to_mawp_divisor=Decimal(str(c.get("min_test_to_mawp_divisor") or "1.500")),
                citation=str(c.get("citation") or ""),
            )
    return CompiledFamilyPTEnvelopeAST(
        family_code=str(d["family_code"]),
        variant_partition_key=str(d.get("variant_partition_key") or "ROOT"),
        step_cells=tuple(
            LoweredStepEnvelopeCell(
                scope_tuple_key=str(c["scope_tuple_key"]),
                service_regime=str(c["service_regime"]),
                pressure_basis_kind=PressureBasisKind(str(c["pressure_basis_kind"])),
                regime_forbidden=bool(c.get("regime_forbidden", False)),
                p_min_bar_g=Decimal(str(c["p_min_bar_g"])),
                p_max_bar_g=_opt_dec(c.get("p_max_bar_g")),
                t_min_c=Decimal(str(c["t_min_c"])),
                t_max_c=Decimal(str(c["t_max_c"])),
                min_sg_at_op_temp=_opt_dec(c.get("min_sg_at_op_temp")),
                delegated_curve_id=c.get("delegated_curve_id"),
                applied_divisor=_opt_dec(c.get("applied_divisor")),
                raw_hydrotest_bar_g=_opt_dec(c.get("raw_hydrotest_bar_g")),
                anchor_id=c.get("anchor_id"),
            )
            for c in (d.get("step_cells") or ())
        ),
        zone_constraints=tuple(
            LoweredSlotThermalConstraint(
                scope_tuple_key=str(z["scope_tuple_key"]),
                thermal_zone=ThermalZoneKind(str(z["thermal_zone"])),
                t_min_c=Decimal(str(z["t_min_c"])),
                t_max_c=Decimal(str(z["t_max_c"])),
                lifted_t_max_c_with_standoff=_opt_dec(z.get("lifted_t_max_c_with_standoff")),
            )
            for z in (d.get("zone_constraints") or ())
        ),
        referenced_curves=curves,
        modifier_rules=tuple(
            DeclarativeModifierRule(
                rule_id=str(m["rule_id"]),
                regime_key=str(m["regime_key"]),
                modifier_code=str(m["modifier_code"]),
                min_p_exclusive_bar_g=_opt_dec(m.get("min_p_exclusive_bar_g")),
                min_t_exclusive_c=_opt_dec(m.get("min_t_exclusive_c")),
                max_t_below_c=_opt_dec(m.get("max_t_below_c")),
                applicable_scopes=tuple(str(x) for x in (m.get("applicable_scopes") or ("*",))),
                forbidden_scopes=tuple(str(x) for x in (m.get("forbidden_scopes") or ())),
                rationale=str(m.get("rationale") or ""),
            )
            for m in (d.get("modifier_rules") or ())
        ),
        unconverted_hydrotest_scopes=tuple(str(x) for x in (d.get("unconverted_hydrotest_scopes") or ())),
    )


def _corr_ast_from_dict(d: Mapping[str, Any]) -> CompiledCorrosionMatrixAST:
    return CompiledCorrosionMatrixAST(
        family_code=str(d["family_code"]),
        variant_partition_key=str(d.get("variant_partition_key") or "ROOT"),
        species_catalog={
            str(k): ChemicalSpeciesNode(
                species_id=str(v["species_id"]),
                canonical_name=str(v["canonical_name"]),
                cas_registry_number=v.get("cas_registry_number"),
                regime_flags=frozenset(str(x) for x in (v.get("regime_flags") or ())),
            )
            for k, v in (d.get("species_catalog") or {}).items()
            if isinstance(v, Mapping)
        },
        bands=tuple(
            IsocorrosionEnvelopeBand(
                band_id=str(b["band_id"]),
                authority_tier=CorrosionAuthorityTier(str(b["authority_tier"])),
                species_id=str(b["species_id"]),
                material_code=str(b["material_code"]),
                conc_min_pct=Decimal(str(b["conc_min_pct"])),
                conc_max_pct=Decimal(str(b["conc_max_pct"])),
                t_min_c=Decimal(str(b["t_min_c"])),
                t_max_c=Decimal(str(b["t_max_c"])),
                verdict_state=CorrosionVerdictState(str(b["verdict_state"])),
                degradation_mechanism=str(b.get("degradation_mechanism") or ""),
                guard_code=str(b.get("guard_code") or "NONE"),
                max_halide_ppm=_opt_dec(b.get("max_halide_ppm")),
                max_h2s_partial_kpa=_opt_dec(b.get("max_h2s_partial_kpa")),
                citation_ref=str(b.get("citation_ref") or ""),
            )
            for b in (d.get("bands") or ())
        ),
        default_role_bindings=tuple(
            ResolvedWettedComponentBinding(
                wetted_role=str(r["wetted_role"]),
                material_code=str(r["material_code"]),
                shield_code=r.get("shield_code"),
                liner_thickness_mm=_opt_dec(r.get("liner_thickness_mm")),
                substrate_material_code=r.get("substrate_material_code"),
            )
            for r in (d.get("default_role_bindings") or ())
        ),
        upgrade_edges=tuple(
            GuardedMaterialUpgradeEdge(
                wetted_role=str(e["wetted_role"]),
                from_material_code=str(e["from_material_code"]),
                to_material_code=str(e["to_material_code"]),
                allowed_regime_flags=frozenset(str(x) for x in (e.get("allowed_regime_flags") or ())),
                forbidden_regime_flags=frozenset(str(x) for x in (e.get("forbidden_regime_flags") or ())),
                step_cost_proxy_rank=int(e.get("step_cost_proxy_rank", 1)),
            )
            for e in (d.get("upgrade_edges") or ())
        ),
        shield_rules={
            str(k): BoundaryShieldRule(
                shield_code=str(v["shield_code"]),
                substituted_material_code=str(v["substituted_material_code"]),
                bypassed_by_regime_tags=frozenset(str(x) for x in (v.get("bypassed_by_regime_tags") or ())),
                description=str(v.get("description") or ""),
            )
            for k, v in (d.get("shield_rules") or {}).items()
            if isinstance(v, Mapping)
        },
        permeation_policies=tuple(
            PermeationBarrierPolicy(
                policy_id=str(p["policy_id"]),
                permeating_regime_tag=str(p["permeating_regime_tag"]),
                lined_material_tags=frozenset(str(x) for x in (p.get("lined_material_tags") or ())),
                min_barrier_thickness_mm=Decimal(str(p["min_barrier_thickness_mm"])),
                onset_temp_c=Decimal(str(p["onset_temp_c"])),
                degradation_mechanism=str(p["degradation_mechanism"]),
                guard_code=str(p["guard_code"]),
            )
            for p in (d.get("permeation_policies") or ())
        ),
        ratified_t3_sources=tuple(str(x) for x in (d.get("ratified_t3_sources") or ())),
    )


def _clear_ast_from_dict(d: Mapping[str, Any]) -> CompiledClearanceMatrixAST:
    pol = d.get("policy") or {}
    return CompiledClearanceMatrixAST(
        family_code=str(d["family_code"]),
        variant_partition_key=str(d.get("variant_partition_key") or "ROOT"),
        insertion_specs=tuple(
            FamilyInsertionClearanceSpec(
                option_code=str(s["option_code"]),
                mounting_topology=MountingTopologyKind(str(s["mounting_topology"])),
                insertion_direction=InsertionDirectionKind(str(s["insertion_direction"])),
                rigid_insertion_od_mm=Decimal(str(s["rigid_insertion_od_mm"])),
                min_radial_clearance_mm=Decimal(str(s.get("min_radial_clearance_mm") or "2.00")),
                folded_insertion_od_mm=_opt_dec(s.get("folded_insertion_od_mm")),
                max_nozzle_standoff_mm=_opt_dec(s.get("max_nozzle_standoff_mm")),
                min_fluid_sg_required=_opt_dec(s.get("min_fluid_sg_required")),
                tw_internal_bore_id_mm=_opt_dec(s.get("tw_internal_bore_id_mm")),
                external_chamber_siblings=tuple(str(x) for x in (s.get("external_chamber_siblings") or ())),
            )
            for s in (d.get("insertion_specs") or ())
        ),
        policy=ClearancePolicyDefaults(
            default_weld_bead_radial_mm=Decimal(str(pol.get("default_weld_bead_radial_mm") or "1.00")),
            default_min_radial_clearance_mm=Decimal(str(pol.get("default_min_radial_clearance_mm") or "2.00")),
            coaxial_radial_gap_min_mm=Decimal(str(pol.get("coaxial_radial_gap_min_mm") or "0.25")),
            coaxial_radial_gap_max_mm=Decimal(str(pol.get("coaxial_radial_gap_max_mm") or "1.00")),
            brittle_flange_materials=frozenset(str(x) for x in (pol.get("brittle_flange_materials") or ())),
        ),
        dt04_verified_states=int(d.get("dt04_verified_states", 48)),
    )


def _stat_ast_from_dict(d: Mapping[str, Any]) -> CompiledStatutoryHypergraphAST:
    from datetime import date as _date

    rs = d.get("ruleset") or {}
    return CompiledStatutoryHypergraphAST(
        family_code=str(d["family_code"]),
        variant_partition_key=str(d.get("variant_partition_key") or "ROOT"),
        grants=tuple(
            StatutoryGrantHyperedgeAST(
                grant_id=str(g["grant_id"]),
                evidence_tier=str(g["evidence_tier"]),
                family_code=str(g["family_code"]),
                jurisdiction_code=str(g["jurisdiction_code"]),
                atmosphere_medium=AtmosphereMediumKind(str(g["atmosphere_medium"])),
                protection_concept=str(g["protection_concept"]),
                equipment_ignition_class=EquipmentIgnitionClass(
                    str(g.get("equipment_ignition_class") or "ELECTRICAL_ACTIVE")
                ),
                cert_id=g.get("cert_id"),
                allowed_series_tokens=tuple(str(x) for x in (g.get("allowed_series_tokens") or ("*",))),
                allowed_enclosure_tokens=tuple(str(x) for x in (g.get("allowed_enclosure_tokens") or ("*",))),
                allowed_wetted_materials=tuple(str(x) for x in (g.get("allowed_wetted_materials") or ("*",))),
                required_gland_tokens=tuple(str(x) for x in (g.get("required_gland_tokens") or ())),
                requires_safe_area_is_barrier=bool(g.get("requires_safe_area_is_barrier", False)),
                granted_epl_zone=g.get("granted_epl_zone"),
                granted_ignition_group=g.get("granted_ignition_group"),
                granted_temp_class=g.get("granted_temp_class"),
                cert_amb_min_c=Decimal(str(g.get("cert_amb_min_c") or "-20.00")),
                cert_amb_max_c=Decimal(str(g.get("cert_amb_max_c") or "60.00")),
                cert_process_neck_max_c=Decimal(str(g.get("cert_process_neck_max_c") or "80.00")),
                self_heating_rise_k=Decimal(str(g.get("self_heating_rise_k") or "5.00")),
                anchor_id=g.get("anchor_id"),
            )
            for g in (d.get("grants") or ())
        ),
        certificates={
            str(k): StatutoryCertificateRecord(
                cert_id=str(c["cert_id"]),
                cert_number=str(c["cert_number"]),
                jurisdiction_code=str(c["jurisdiction_code"]),
                issuing_notified_body=str(c["issuing_notified_body"]),
                valid_from_date=_date.fromisoformat(str(c["valid_from_date"])),
                valid_until_date=_date.fromisoformat(str(c["valid_until_date"])) if c.get("valid_until_date") else None,
                lifecycle_status=str(c.get("lifecycle_status") or "ACTIVE"),
                covered_families=tuple(str(x) for x in (c.get("covered_families") or ())),
            )
            for k, v in ((k2, v2) for k2, v2 in (d.get("certificates") or {}).items())
            if isinstance((c := v), Mapping)
        },
        ruleset=StatutoryPosetRuleset(
            epl_dominance_rank={str(k): int(v) for k, v in (rs.get("epl_dominance_rank") or {}).items()},
            group_subsumption_closure={
                str(k): frozenset(str(x) for x in v)
                for k, v in (rs.get("group_subsumption_closure") or {}).items()
            },
            temp_class_ceilings_c={
                str(k): Decimal(str(v))
                for k, v in (rs.get("temp_class_ceilings_c") or {}).items()
            },
            gas_to_group_lexicon={str(k): str(v) for k, v in (rs.get("gas_to_group_lexicon") or {}).items()},
            steam_statutory_jurisdictions=frozenset(
                str(x) for x in (rs.get("steam_statutory_jurisdictions") or ())
            ),
            expiry_warning_window_days=int(rs.get("expiry_warning_window_days", 60)),
            expiry_urgent_window_days=int(rs.get("expiry_urgent_window_days", 30)),
        ),
        ibr_cousin_candidates=tuple(str(x) for x in (d.get("ibr_cousin_candidates") or ())),
        dt05_verified_states=int(d.get("dt05_verified_states", 16)),
    )


__all__ = [
    "HydrotestDivisorQueueItem",
    "PostgresSafetyCompilerRepositoryAdapter",
]
