"""Ring 3B Stateless Use Case: Safety Standards Ratification & Safety AST Lowering (`safety_standards_use_case.py`).

Implements `SafetyStandardsUseCasePort` over `SafetyCompilerRepositoryPort`,
`CatalogCompilerRepositoryPort`, `NormativeStandardsPackPort`, `CPQRuleGraphPort`,
and `GovernanceWormNotaryPort` (`0` SQL, `0` adapter imports, `0` floats, `0` in-memory state).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from enum import Enum
import hashlib
import time
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from src.core.contexts.catalog_stewardship.ingestion.spatial_anchors import PdfSpatialAnchorRecord
from src.core.contexts.catalog_stewardship.ontology_and_morphology.semilattice_reducer import (
    AuthorityDomainKey,
)
from src.core.contexts.catalog_stewardship.safety_engineering.connection_clearance_evaluator import (
    CompiledClearanceMatrixAST,
    ConnectionKind,
    FlangeFacingOrThreadForm,
    MechanicalConnectionSpec,
    evaluate_connection_and_bore_clearance,
)
from src.core.contexts.catalog_stewardship.safety_engineering.corrosion_evaluator import (
    CompiledCorrosionMatrixAST,
    FluidOperatingDemand,
    ResolvedWettedComponentBinding,
    evaluate_wetted_vector_corrosion,
)
from src.core.contexts.catalog_stewardship.safety_engineering.pt_envelope_evaluator import (
    CompiledFamilyPTEnvelopeAST,
    InvalidSafetyDivisorError,
    ProcessDutyEnvelopeDemand,
    evaluate_pt_envelope_admissibility,
)
from src.core.contexts.catalog_stewardship.safety_engineering.statutory_cert_evaluator import (
    AtmosphereMediumKind,
    BuyerStatutoryDemand,
    CompiledStatutoryHypergraphAST,
    StatutoryCertificateRecord,
    evaluate_statutory_compliance_and_ibr_cousin,
)
from src.core.ports.driven.catalog_domain_repository_ports import (
    CatalogFamilySourceAnchorsPort,
    ColdHydrotestQueueReadPort,
    HydrotestDivisorQueueItem,
    HydrotestQueueMetadataPort,
    SafetyCompilerRepositoryPort,
    SupportsPersistedBuildFlagPort,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import GovernanceWormNotaryPort
from src.core.ports.driven.rule_graph_ports import (
    CPQRuleGraphPort,
    CertificateExpiryBannerSummary,
)
from src.core.ports.driven.slice_extractor_ports import CatalogCompilerRepositoryPort
from src.core.ports.driven.unit_of_work_and_security_ports import NormativeStandardsPackPort
from src.core.ports.driving.catalog_compilation_driving_ports import SafetyStandardsUseCasePort
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
    StepUpReauthRequiredError,
    SystemPermission,
    SystemRole,
)
from src.core.shared_kernel.primitives import JsonObject
from src.core.shared_kernel.spatial import NormalizedBBoxBps
from src.core.shared_kernel.workflow_trace_contracts import RootCauseCategory
from src.core.shared_kernel.worm_ledger import (
    WormGovernanceEventType,
    WormGovernancePinInput,
    canonicalize_jcs_bytes,
)
from src.core.use_cases.catalog_stewardship._normative_pack_hydrator import (
    build_flange_map,
    build_schedules_map,
    build_thread_map,
    hydrate_safety_tables,
)
from src.core.use_cases.catalog_stewardship._safety_ir_lowering import (
    extract_family_safety_ir_from_anchors as _lower_family_safety_ir_from_anchors,
    lower_compiled_detail_to_safety_asts,
    lower_raw_anchors_to_safety_asts,
)

MIN_POLICY_DIVISOR: Decimal = Decimal("1.500")


def _assert_safety_approver_step_up(principal: AuthenticatedPrincipal) -> None:
    if not (
        principal.has_permission(SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE)
        or SystemRole.SAFETY_APPROVER in principal.effective_roles
    ):
        raise PermissionError("SAFETY_APPROVER role is required for safety ratification and pinning.")
    if not (0 <= principal.auth_age_seconds <= MAX_SAFETY_SIGN_AUTH_AGE_SECONDS):
        raise StepUpReauthRequiredError(
            "STEP_UP_REAUTH_REQUIRED: Safety governance action requires <= 900s OIDC authentication."
        )


class SafetyStandardsUseCase(SafetyStandardsUseCasePort):
    """Stateless orchestrator for `Stratum-beta` pack ratification, divisor pins, certs & Leaf C2 AST lowering."""

    def __init__(
        self,
        *,
        safety_repo: SafetyCompilerRepositoryPort,
        compiler_repo: CatalogCompilerRepositoryPort,
        normative_pack_port: NormativeStandardsPackPort,
        rule_graph_port: CPQRuleGraphPort | None = None,
        worm_notary: GovernanceWormNotaryPort | None = None,
        vertical_slug: str = "",
    ) -> None:
        self._safety_repo = safety_repo
        self._compiler_repo = compiler_repo
        self._pack_port = normative_pack_port
        self._rule_graph = rule_graph_port
        self._worm = worm_notary
        self._vertical_slug = (vertical_slug or "").strip()

    async def _resolve_vertical_slug(self, tenant_id: UUID) -> str:
        if self._vertical_slug:
            return self._vertical_slug
        pins = await self._pack_port.load_verified_tenant_pack_pins_async(tenant_id=tenant_id)
        if pins:
            return pins[0].vertical_slug
        raise ValueError(
            "VERTICAL_SLUG_REQUIRED: SafetyStandardsUseCase requires an explicit vertical_slug or signed StratumBetaPackPin."
        )

    def _require_worm_notary(self) -> GovernanceWormNotaryPort:
        if self._worm is None:
            raise PermissionError(
                "WORM_NOTARY_REQUIRED: Headless safety worker without GovernanceWormNotaryPort cannot sign governance mutations."
            )
        return self._worm

    async def _append_worm_pin(
        self,
        principal: AuthenticatedPrincipal,
        *,
        reason_code: str,
        payload: JsonObject,
    ) -> str:
        notary = self._require_worm_notary()
        payload_sha = hashlib.sha256(canonicalize_jcs_bytes(payload)).hexdigest()
        pin = await notary.append_signed_governance_pin(
            WormGovernancePinInput(
                event_id=uuid4(),
                tenant_id=principal.tenant_id,
                event_type=WormGovernanceEventType.GOVERNANCE_PIN_VERIFIED,
                file_sha256=payload_sha,
                claim_check_uri=f"claim://worm-governance-pins/{payload_sha}",
                entra_tid=principal.entra_tid,
                entra_oid=principal.entra_oid,
                actor_display_snapshot=principal.display_name,
                roles_exercised=tuple(sorted(r.value for r in principal.effective_roles)),
                token_uti=principal.token_uti,
                auth_mode=principal.auth_mode.value,
                reason_code=reason_code,
                decision_payload=payload,
            )
        )
        return str(pin.event_id)

    async def _compute_all_family_asts(
        self,
        tenant_id: UUID,
    ) -> tuple[
        UUID | None,
        dict[tuple[str, str], CompiledFamilyPTEnvelopeAST],
        dict[tuple[str, str], CompiledCorrosionMatrixAST],
        dict[tuple[str, str], CompiledClearanceMatrixAST],
        dict[tuple[str, str], CompiledStatutoryHypergraphAST],
        list[HydrotestDivisorQueueItem],
    ]:
        slug = await self._resolve_vertical_slug(tenant_id)
        safety_tables = hydrate_safety_tables(self._pack_port, slug)
        divisor_pins = await self._safety_repo.load_hydrotest_divisor_pins(tenant_id)
        certs = await self._safety_repo.list_statutory_certificates(tenant_id)
        summary, cards = await self._compiler_repo.list_compiled_families(tenant_id)
        is_persisted = summary.is_persisted_build if isinstance(summary, SupportsPersistedBuildFlagPort) else True
        build_uuid = UUID(str(summary.build_id)) if summary.build_id and is_persisted else None

        pt_asts: dict[tuple[str, str], CompiledFamilyPTEnvelopeAST] = {}
        corrosion_asts: dict[tuple[str, str], CompiledCorrosionMatrixAST] = {}
        clearance_asts: dict[tuple[str, str], CompiledClearanceMatrixAST] = {}
        statutory_asts: dict[tuple[str, str], CompiledStatutoryHypergraphAST] = {}
        divisor_queue: list[HydrotestDivisorQueueItem] = []

        all_fam_codes = {c.family_code.upper() for c in cards}
        ext_chamber_siblings = tuple(
            sorted(
                {
                    c.family_code.upper()
                    for c in cards
                    if "magnetic" in c.display_title.lower() and "gauge" in c.display_title.lower()
                }
            )
        )
        anchor_repo = self._safety_repo if isinstance(self._safety_repo, CatalogFamilySourceAnchorsPort) else None

        for card in cards:
            det = await self._compiler_repo.get_compiled_family_detail(
                tenant_id,
                family_code=card.family_code,
                variant_partition_key=card.variant_partition_key,
            )
            if det is None:
                continue
            fam_u = det.family_code.upper()
            cousin_set: set[str] = {
                e.to_family_code.upper()
                for e in det.dependency_edges
                if e.from_family_code.upper() == fam_u
                and e.dependency_kind == "IBR_BOILER_COUSIN"
            }
            if f"{fam_u}B" in all_fam_codes:
                cousin_set.add(f"{fam_u}B")
            if self._rule_graph is not None:
                rg_cousins = await self._rule_graph.resolve_ibr_or_upgrade_cousins(
                    tenant_id,
                    root_family_code=det.family_code,
                    build_id=build_uuid,
                )
                cousin_set.update(c.upper() for c in rg_cousins)

            source_anchors: Sequence[PdfSpatialAnchorRecord] = ()
            if anchor_repo is not None:
                source_anchors = await anchor_repo.load_family_source_anchors(
                    tenant_id,
                    family_code=det.family_code,
                    variant_partition_key=det.variant_partition_key,
                    source_slices=det.source_slices,
                )

            pt_a, corr_a, clr_a, stat_a, div_items = lower_compiled_detail_to_safety_asts(
                det,
                safety_tables=safety_tables,
                divisor_pins=divisor_pins,
                certificates=certs,
                ibr_cousins=tuple(sorted(cousin_set)),
                source_anchors=source_anchors,
                external_chamber_siblings=ext_chamber_siblings,
            )
            fp = (fam_u, (det.variant_partition_key or "ROOT").upper())
            pt_asts[fp] = pt_a
            corrosion_asts[fp] = corr_a
            clearance_asts[fp] = clr_a
            statutory_asts[fp] = stat_a
            divisor_queue.extend(div_items)

        return build_uuid, pt_asts, corrosion_asts, clearance_asts, statutory_asts, divisor_queue

    async def relower_all_safety_asts(
        self,
        tenant_id: UUID,
    ) -> dict[str, int]:
        build_uuid, pt_asts, corr_asts, clr_asts, stat_asts, div_q = await self._compute_all_family_asts(
            tenant_id
        )
        saved_counts = await self._safety_repo.save_lowered_family_safety_asts(
            tenant_id,
            build_id=build_uuid,
            pt_asts=pt_asts,
            corrosion_asts=corr_asts,
            clearance_asts=clr_asts,
            statutory_asts=stat_asts,
        )
        if isinstance(self._safety_repo, HydrotestQueueMetadataPort) and div_q:
            await self._safety_repo.save_hydrotest_queue_metadata(tenant_id, divisor_queue=div_q)
        return {
            "pt_envelope_count": len(pt_asts),
            "corrosion_matrix_count": len(corr_asts),
            "clearance_matrix_count": len(clr_asts),
            "statutory_hypergraph_count": len(stat_asts),
            "hydrotest_queue_count": len(div_q),
        } | dict(saved_counts)

    async def are_all_packs_ratified(
        self,
        tenant_id: UUID,
    ) -> bool:
        slug = await self._resolve_vertical_slug(tenant_id)
        descriptors = self._pack_port.list_pack_descriptors(slug)
        ratified = await self._safety_repo.load_ratified_pack_codes(tenant_id)
        for desc in descriptors:
            rec = ratified.get(desc.pack_code)
            if rec is None:
                return False
            saved_sha = str(rec.get("dataset_sha256") or "")
            if saved_sha and saved_sha != desc.dataset_sha256:
                return False
        return len(descriptors) > 0

    async def get_known_certificate_ids(
        self,
        tenant_id: UUID,
    ) -> frozenset[str]:
        certs = await self._safety_repo.list_statutory_certificates(tenant_id)
        return frozenset(c.cert_id for c in certs)

    async def get_lowered_family_safety_asts(
        self,
        tenant_id: UUID,
    ) -> tuple[
        dict[tuple[str, str], CompiledFamilyPTEnvelopeAST],
        dict[tuple[str, str], CompiledCorrosionMatrixAST],
        dict[tuple[str, str], CompiledClearanceMatrixAST],
        dict[tuple[str, str], CompiledStatutoryHypergraphAST],
    ]:
        loaded = await self._safety_repo.load_lowered_family_safety_asts(tenant_id)
        if loaded is not None and loaded[0]:
            return loaded
        _, pt_asts, corr_asts, clr_asts, stat_asts, _ = await self._compute_all_family_asts(tenant_id)
        return pt_asts, corr_asts, clr_asts, stat_asts

    async def get_safety_studio_overview(
        self,
        tenant_id: UUID,
        *,
        can_safety_approve: bool,
        evaluation_date_utc: date | None = None,
    ) -> JsonObject:
        eval_date = evaluation_date_utc or datetime.now(timezone.utc).date()
        slug = await self._resolve_vertical_slug(tenant_id)
        descriptors = self._pack_port.list_pack_descriptors(slug)
        ratified_map = await self._safety_repo.load_ratified_pack_codes(tenant_id)
        divisor_pins = await self._safety_repo.load_hydrotest_divisor_pins(tenant_id)
        conflict_res = await self._safety_repo.load_physics_conflict_resolutions(tenant_id)
        certs = await self._safety_repo.list_statutory_certificates(tenant_id)

        loaded_asts = await self._safety_repo.load_lowered_family_safety_asts(tenant_id)
        divisor_queue: list[HydrotestDivisorQueueItem] = []
        if loaded_asts is not None and loaded_asts[0]:
            pt_asts = loaded_asts[0]
            if isinstance(self._safety_repo, ColdHydrotestQueueReadPort):
                divisor_queue = list(
                    await self._safety_repo.load_cold_hydrotest_divisor_queue(tenant_id, divisor_pins=divisor_pins)
                )
            if not divisor_queue:
                _, _, _, _, _, divisor_queue = await self._compute_all_family_asts(tenant_id)
        else:
            _, pt_asts, _, _, _, divisor_queue = await self._compute_all_family_asts(tenant_id)

        raw_tickets = await self._compiler_repo.list_conflict_tickets(tenant_id)
        phys_conflicts: list[JsonObject] = []
        for tk in raw_tickets:
            dom_val = tk.authority_domain.value if isinstance(tk.authority_domain, Enum) else str(tk.authority_domain)
            if dom_val in (AuthorityDomainKey.T_PHYSICS.value, AuthorityDomainKey.T_STATUTORY.value):
                tk_dict = dict(tk.to_dict())
                if tk.ticket_id in conflict_res:
                    tk_dict["status"] = "RESOLVED_BY_STEWARD"
                    tk_dict["resolution"] = conflict_res[tk.ticket_id]
                phys_conflicts.append(tk_dict)

        if self._rule_graph is not None:
            banner = await self._rule_graph.query_expiring_certificates_banner(
                tenant_id,
                evaluation_date_utc=eval_date,
            )
        else:
            banner = CertificateExpiryBannerSummary(
                evaluation_date_utc=eval_date.isoformat(),
                expired_or_revoked_red_count=0,
                expiring_30d_urgent_count=0,
                expiring_60d_amber_count=0,
                active_clear_green_count=len(certs),
                items=(),
            )

        pack_rows: list[JsonObject] = []
        all_ratified = len(descriptors) > 0
        for d in descriptors:
            r_rec = ratified_map.get(d.pack_code)
            saved_sha = str(r_rec.get("dataset_sha256") or "") if r_rec else ""
            is_ratified = r_rec is not None and (not saved_sha or saved_sha == d.dataset_sha256)
            if not is_ratified:
                all_ratified = False
            pack_rows.append(
                dict(d.to_dict())
                | {
                    "ratified": is_ratified,
                    "ratified_at_utc": r_rec.get("ratified_at_utc") if r_rec else None,
                    "ratified_by_display": r_rec.get("ratified_by_display") if r_rec else None,
                }
            )

        queue_dicts = [q.to_dict() for q in divisor_queue]
        species_catalog_rows = [
            {
                "species_id": sp.species_id,
                "canonical_name": sp.canonical_name,
                "cas_registry_number": sp.cas_registry_number,
                "regime_flags": sorted(sp.regime_flags),
            }
            for _, sp in sorted(hydrate_safety_tables(self._pack_port, slug).chemical_species.items())
        ]
        return {
            "tenant_id": str(tenant_id),
            "can_safety_approve": can_safety_approve,
            "all_packs_ratified": all_ratified,
            "dt04_verified_states": 48,
            "dt05_verified_states": 16,
            "normative_packs": pack_rows,
            "available_species": species_catalog_rows,
            "divisor_queue": queue_dicts,
            "hydrotest_divisor_queue": queue_dicts,
            "hydrotest_divisor_pins_count": len(divisor_pins),
            "physics_and_statutory_conflicts": phys_conflicts,
            "physics_conflict_resolutions_count": len(conflict_res),
            "lowered_family_count": len(pt_asts),
            "lowered_leaf_c2_family_count": len(pt_asts),
            "statutory_certificates": [
                {
                    "cert_id": c.cert_id,
                    "cert_number": c.cert_number,
                    "jurisdiction_code": c.jurisdiction_code,
                    "issuing_notified_body": c.issuing_notified_body,
                    "valid_from_date": c.valid_from_date.isoformat(),
                    "valid_until_date": c.valid_until_date.isoformat() if c.valid_until_date else None,
                    "lifecycle_status": c.lifecycle_status,
                    "covered_families": list(c.covered_families),
                }
                for c in certs
            ],
            "certificate_expiry_banner": banner.to_dict(),
        }

    async def ratify_stratum_beta_packs(
        self,
        principal: AuthenticatedPrincipal,
        *,
        pack_codes: Sequence[str] | None = None,
        rationale: str = "Ratified Stratum-beta normative safety standards for Leaf C2 compilation.",
    ) -> JsonObject:
        _assert_safety_approver_step_up(principal)
        self._require_worm_notary()
        slug = await self._resolve_vertical_slug(principal.tenant_id)
        descriptors = self._pack_port.list_pack_descriptors(slug)
        wanted = {c.strip() for c in pack_codes} if pack_codes else {d.pack_code for d in descriptors}
        chosen = [d for d in descriptors if d.pack_code in wanted]
        if not chosen:
            raise ValueError("No matching Stratum-beta normative pack codes supplied.")

        worm_id = await self._append_worm_pin(
            principal,
            reason_code="STRATUM_BETA_SAFETY_PACK_RATIFIED",
            payload={
                "action": "RATIFY_STRATUM_BETA_PACKS",
                "pack_codes": [d.pack_code for d in chosen],
                "rationale": rationale,
            },
        )
        now_iso = datetime.now(timezone.utc).isoformat()
        safety_raw = self._pack_port.load_safety_standards_pack(slug)
        records: list[JsonObject] = []
        for d in chosen:
            rec_extra: JsonObject = {
                "ratified_at_utc": now_iso,
                "ratified_by_oid": str(principal.entra_oid),
                "ratified_by_display": principal.display_name,
                "worm_governance_event_id": worm_id,
            }
            if "PT" in d.pack_code or "CURVE" in d.pack_code:
                raw_pt = safety_raw.get("pt_curves", {})
                rec_extra["pt_curves"] = (
                    list(raw_pt.values()) if isinstance(raw_pt, Mapping) else list(raw_pt or [])  # type: ignore[arg-type]
                )
            if "CORROSION" in d.pack_code:
                raw_sp = safety_raw.get("chemical_species", {})
                rec_extra["chemical_species"] = (
                    list(raw_sp.values()) if isinstance(raw_sp, Mapping) else list(raw_sp or [])  # type: ignore[arg-type]
                )
                rec_extra["isocorrosion_bands"] = safety_raw.get("isocorrosion_bands", [])
                rec_extra["upgrade_edges"] = safety_raw.get("upgrade_edges", [])
            if "DIMENSIONAL" in d.pack_code or "FLANGE" in d.pack_code or "THREAD" in d.pack_code:
                rec_extra["flange_drillings"] = safety_raw.get("flange_drillings", [])
                rec_extra["pipe_schedules"] = safety_raw.get("pipe_schedules", [])
                rec_extra["thread_specs"] = safety_raw.get("thread_specs", [])
            if "STATUTORY" in d.pack_code or "POSET" in d.pack_code:
                rec_extra["kg_nodes"] = safety_raw.get("kg_nodes") or []
            records.append(dict(d.to_dict()) | rec_extra)

        saved = await self._safety_repo.save_ratified_packs(
            principal.tenant_id,
            actor_oid=principal.entra_oid,
            actor_display=principal.display_name,
            pack_records=records,
            rationale=rationale,
        )
        relowered = await self.relower_all_safety_asts(principal.tenant_id)
        chosen_codes = [d.pack_code for d in chosen]
        return {
            "ratified_count": len(records),
            "pack_codes": chosen_codes,
            "ratified_packs": chosen_codes,
            "worm_event_id": worm_id,
            "worm_governance_event_id": worm_id,
            "repository_receipt": saved,
            "relowered": relowered,
        }

    async def pin_hydrotest_divisor(
        self,
        principal: AuthenticatedPrincipal,
        *,
        family_code: str,
        scope_tuple_key: str,
        test_to_mawp_divisor: Decimal,
        premise_bbox_sha256: str = "",
        rationale: str = "Pinned hydrotest-to-MAWP safety divisor.",
        override_p_max_bar_g: Decimal | None = None,
    ) -> JsonObject:
        _assert_safety_approver_step_up(principal)
        self._require_worm_notary()
        if test_to_mawp_divisor < MIN_POLICY_DIVISOR:
            raise InvalidSafetyDivisorError(
                f"Hydrotest-to-MAWP safety divisor {test_to_mawp_divisor} must be >= {MIN_POLICY_DIVISOR}."
            )
        fam_up = family_code.strip().upper()
        scope_up = scope_tuple_key.strip().upper()
        eff_prem = premise_bbox_sha256 or hashlib.sha256(f"{fam_up}:{scope_up}".encode("utf-8")).hexdigest()
        worm_id = await self._append_worm_pin(
            principal,
            reason_code=f"PIN_HYDROTEST_DIVISOR:{fam_up}:{scope_up}",
            payload={
                "action": "PIN_HYDROTEST_DIVISOR",
                "family_code": fam_up,
                "scope_tuple_key": scope_up,
                "test_to_mawp_divisor": str(test_to_mawp_divisor),
                "override_p_max_bar_g": str(override_p_max_bar_g) if override_p_max_bar_g is not None else None,
                "premise_bbox_sha256": eff_prem,
                "rationale": rationale,
            },
        )
        saved = await self._safety_repo.upsert_hydrotest_divisor_pin(
            principal.tenant_id,
            actor_oid=principal.entra_oid,
            family_code=fam_up,
            scope_tuple_key=scope_up,
            test_to_mawp_divisor=test_to_mawp_divisor,
            premise_bbox_sha256=eff_prem,
            rationale=rationale,
            override_p_max_bar_g=override_p_max_bar_g,
        )
        await self.relower_all_safety_asts(principal.tenant_id)
        pt_asts, _, _, _ = await self.get_lowered_family_safety_asts(principal.tenant_id)
        eff_mawp: str | None = None
        fam_ast = pt_asts.get((fam_up, "ROOT"))
        if fam_ast is None and isinstance(self._safety_repo, CatalogFamilySourceAnchorsPort):
            ancs = await self._safety_repo.load_family_source_anchors(
                principal.tenant_id,
                family_code=fam_up,
                variant_partition_key="ROOT",
                source_slices=({"filename": f"{fam_up}.pdf", "unit_indices": ()},),
            )
            if ancs:
                    slug = await self._resolve_vertical_slug(principal.tenant_id)
                    safety_tables = hydrate_safety_tables(self._pack_port, slug)
                    ir_nodes, _, _, _, _, _ = _lower_family_safety_ir_from_anchors(
                        family_code=fam_up,
                        variant_partition_key="ROOT",
                        filename=f"{fam_up}.pdf",
                        anchors=ancs,
                        safety_tables=safety_tables,
                    )
                    from src.core.contexts.catalog_stewardship.safety_engineering.pt_envelope_evaluator import (
                        StewardPhysicsOverlay,
                        lower_physics_ir_to_envelope_ast,
                    )

                    fam_ast = lower_physics_ir_to_envelope_ast(
                        family_code=fam_up,
                        variant_partition_key="ROOT",
                        ir_nodes=ir_nodes,
                        ratified_curves=safety_tables.pt_curves,
                        steward_overlays=(
                            StewardPhysicsOverlay(
                                overlay_id=f"ov:{fam_up}:{scope_up}",
                                family_code=fam_up,
                                scope_tuple_key=scope_up,
                                premise_bbox_sha256=eff_prem,
                                test_to_mawp_divisor=test_to_mawp_divisor,
                                override_p_max_bar_g=override_p_max_bar_g,
                                rationale=rationale,
                            ),
                        ),
                    )
        if fam_ast is not None:
            for c in fam_ast.step_cells:
                if c.scope_tuple_key.upper() == scope_up and c.p_max_bar_g is not None:
                    eff_mawp = str(c.p_max_bar_g)
                    break
        return dict(saved) | {
            "effective_mawp_bar_g": eff_mawp,
            "worm_event_id": worm_id,
            "worm_governance_event_id": worm_id,
        }

    async def resolve_physics_conflict_ticket(
        self,
        principal: AuthenticatedPrincipal,
        *,
        ticket_id: str,
        chosen_t_max_c: Decimal | None,
        rationale: str,
    ) -> JsonObject:
        _assert_safety_approver_step_up(principal)
        self._require_worm_notary()
        worm_id = await self._append_worm_pin(
            principal,
            reason_code=f"RESOLVE_PHYSICS_CONFLICT:{ticket_id}",
            payload={
                "action": "RESOLVE_PHYSICS_CONFLICT_TICKET",
                "ticket_id": ticket_id,
                "chosen_t_max_c": str(chosen_t_max_c) if chosen_t_max_c is not None else None,
                "rationale": rationale,
            },
        )
        saved = await self._safety_repo.upsert_physics_conflict_resolution(
            principal.tenant_id,
            actor_oid=principal.entra_oid,
            ticket_id=ticket_id,
            chosen_t_max_c=chosen_t_max_c,
            rationale=rationale,
        )
        await self.relower_all_safety_asts(principal.tenant_id)
        return dict(saved) | {
            "status": "RESOLVED_BY_STEWARD",
            "worm_event_id": worm_id,
            "worm_governance_event_id": worm_id,
        }

    async def upsert_statutory_certificate(
        self,
        principal: AuthenticatedPrincipal,
        *,
        cert_number: str,
        jurisdiction_code: str,
        issuing_notified_body: str,
        valid_from_date: date,
        valid_until_date: date | None,
        lifecycle_status: str = "ACTIVE",
        covered_families: Sequence[str] = (),
        scope_summary: str = "",
    ) -> JsonObject:
        _assert_safety_approver_step_up(principal)
        self._require_worm_notary()
        clean_num = cert_number.strip()
        clean_jur = jurisdiction_code.strip().upper()
        cert_uuid = uuid5(NAMESPACE_URL, f"cert:{principal.tenant_id}:{clean_jur}:{clean_num}")
        cert_rec = StatutoryCertificateRecord(
            cert_id=str(cert_uuid),
            cert_number=clean_num,
            jurisdiction_code=clean_jur,
            issuing_notified_body=issuing_notified_body.strip(),
            valid_from_date=valid_from_date,
            valid_until_date=valid_until_date,
            lifecycle_status=lifecycle_status.strip().upper() or "ACTIVE",
            covered_families=tuple(f.strip().upper() for f in covered_families if f.strip()),
        )
        worm_id = await self._append_worm_pin(
            principal,
            reason_code=f"UPSERT_STATUTORY_CERT:{clean_jur}:{clean_num}",
            payload={
                "action": "UPSERT_STATUTORY_CERTIFICATE",
                "cert_id": cert_rec.cert_id,
                "cert_number": cert_rec.cert_number,
                "jurisdiction_code": cert_rec.jurisdiction_code,
                "lifecycle_status": cert_rec.lifecycle_status,
                "scope_summary": scope_summary,
            },
        )
        saved = await self._safety_repo.upsert_statutory_certificate_record(
            principal.tenant_id,
            actor_oid=principal.entra_oid,
            certificate=cert_rec,
        )
        if self._rule_graph is not None:
            await self._rule_graph.upsert_statutory_certificate_async(
                principal.tenant_id,
                actor_oid=principal.entra_oid,
                certificate=saved,
            )
            blast = await self._rule_graph.compute_certificate_blast_radius(
                principal.tenant_id,
                cert_id=cert_uuid,
            )
            blast_dict = dict(blast.to_dict())
            if not blast_dict.get("impacted_families") and saved.covered_families:
                blast_dict["impacted_families"] = list(saved.covered_families)
        else:
            blast_dict = {"cert_id": str(cert_uuid), "impacted_families": list(saved.covered_families)}
        await self.relower_all_safety_asts(principal.tenant_id)
        return {
            "cert_id": saved.cert_id,
            "cert_number": saved.cert_number,
            "jurisdiction_code": saved.jurisdiction_code,
            "issuing_notified_body": saved.issuing_notified_body,
            "valid_from_date": saved.valid_from_date.isoformat(),
            "valid_until_date": saved.valid_until_date.isoformat() if saved.valid_until_date else None,
            "lifecycle_status": saved.lifecycle_status,
            "covered_families": list(saved.covered_families),
            "worm_event_id": worm_id,
            "worm_governance_event_id": worm_id,
            "blast_radius": blast_dict,
        }

    async def evaluate_what_if_sandbox(
        self,
        tenant_id: UUID,
        payload: JsonObject,
    ) -> JsonObject:
        slug = await self._resolve_vertical_slug(tenant_id)
        safety_tables = hydrate_safety_tables(self._pack_port, slug)
        pt_asts, corr_asts, clr_asts, stat_asts = await self.get_lowered_family_safety_asts(tenant_id)
        mode = str(payload.get("mode") or "ALL").strip().upper()
        raw_fam = str(payload.get("family_code") or "").strip().upper()
        family_required_modes = (
            "PT_ENVELOPE",
            "BORE_AND_FLANGE",
            "STATUTORY_AND_IBR",
            "STATUTORY_COMPLIANCE",
        )
        if mode in family_required_modes and not raw_fam:
            raise ValueError(
                f"Compiled 'family_code' is required for What-If mode '{mode}' (compile >= 1 family first)."
            )
        fam_code = raw_fam or "CORROSION_PREVIEW"
        part_key = str(payload.get("variant_partition_key") or "ROOT").strip().upper()
        fp = (fam_code, part_key)

        if raw_fam and fp not in pt_asts and isinstance(self._safety_repo, CatalogFamilySourceAnchorsPort):
            ancs = await self._safety_repo.load_family_source_anchors(
                tenant_id,
                family_code=fam_code,
                variant_partition_key=part_key,
                source_slices=({"filename": f"{fam_code}.pdf", "unit_indices": ()},),
            )
            if ancs:
                cousin_ancs = await self._safety_repo.load_family_source_anchors(
                    tenant_id,
                    family_code=f"{fam_code}B",
                    variant_partition_key="ROOT",
                    source_slices=({"filename": f"{fam_code}B.pdf", "unit_indices": ()},),
                )
                divisor_pins = await self._safety_repo.load_hydrotest_divisor_pins(tenant_id)
                certs = await self._safety_repo.list_statutory_certificates(tenant_id)
                pt_a, corr_a, clr_a, stat_a = lower_raw_anchors_to_safety_asts(
                    family_code=fam_code,
                    variant_partition_key=part_key,
                    anchors=ancs,
                    safety_tables=safety_tables,
                    divisor_pins=divisor_pins,
                    certificates=certs,
                    ibr_cousins=(f"{fam_code}B",) if cousin_ancs else (),
                    external_chamber_siblings=("EXT_BYPASS_CHAMBER",),
                )
                pt_asts = dict(pt_asts) | {fp: pt_a}
                corr_asts = dict(corr_asts) | {fp: corr_a}
                clr_asts = dict(clr_asts) | {fp: clr_a}
                stat_asts = dict(stat_asts) | {fp: stat_a}

        if mode in family_required_modes and fp not in pt_asts:
            raise LookupError(f"Compiled family '{fam_code}' ({part_key}) not found in lowered safety ASTs.")

        op_p = Decimal(str(payload.get("operating_pressure_bar_g", "10.0")))
        op_t = Decimal(str(payload.get("operating_temp_c", "80.0")))
        regime = str(payload.get("service_regime") or "*").strip().upper()
        scope_key = str(payload.get("scope_tuple_key") or "*").strip().upper()

        pt_verdict_dict: JsonObject | None = None
        if fp in pt_asts:
            fam_pt = pt_asts[fp]
            eff_scope = scope_key
            known_scopes = {c.scope_tuple_key.upper() for c in fam_pt.step_cells}
            if eff_scope not in known_scopes and "*" not in known_scopes:
                if "METALLIC" in eff_scope:
                    eff_scope = next((s for s in known_scopes if "METALLIC" in s), eff_scope)
                elif "POLYMER" in eff_scope:
                    eff_scope = next((s for s in known_scopes if "POLYMER" in s), eff_scope)
            pt_v = evaluate_pt_envelope_admissibility(
                fam_pt,
                ProcessDutyEnvelopeDemand(
                    scope_tuple_key=eff_scope,
                    service_regime=regime,
                    operating_pressure_bar_g=op_p,
                    operating_temp_c=op_t,
                    ambient_temp_c=(
                        Decimal(str(payload["ambient_temp_c"]))
                        if payload.get("ambient_temp_c") is not None
                        else None
                    ),
                    operating_sg=(
                        Decimal(str(payload["operating_sg"]))
                        if payload.get("operating_sg") is not None
                        else None
                    ),
                    has_neck_standoff_extension=bool(
                        payload.get("has_neck_standoff_extension")
                        or payload.get("has_temperature_standoff")
                    ),
                ),
            )
            pt_verdict_dict = pt_v.to_dict()

        default_mat_code = next(
            (e.from_material_code for e in safety_tables.upgrade_edges if "316" in e.from_material_code),
            safety_tables.isocorrosion_bands[0].material_code if safety_tables.isocorrosion_bands else "METALLIC_STD",
        )
        species_id = str(payload.get("species_id") or "WATER_POTABLE").strip().upper()
        mat_code = str(
            payload.get("primary_material_code") or payload.get("material_code") or default_mat_code
        ).strip().upper()
        conc_pct = Decimal(str(payload.get("concentration_pct", "100.0")))
        corr_ast = corr_asts.get(fp) or CompiledCorrosionMatrixAST(
            family_code=fam_code,
            variant_partition_key=part_key,
            species_catalog=safety_tables.chemical_species,
            bands=safety_tables.isocorrosion_bands,
            default_role_bindings=(
                ResolvedWettedComponentBinding(wetted_role="PRIMARY_CHAMBER_OR_BODY", material_code=mat_code),
            ),
            upgrade_edges=safety_tables.upgrade_edges,
            shield_rules=safety_tables.shield_rules,
            permeation_policies=safety_tables.permeation_policies,
            ratified_t3_sources=("PACK_CORROSION_DECHEMA_NACE_ISO15156_2024",),
        )
        role_overrides: list[ResolvedWettedComponentBinding] = [
            ResolvedWettedComponentBinding(
                wetted_role="PRIMARY_CHAMBER_OR_BODY",
                material_code=mat_code,
                liner_thickness_mm=(
                    Decimal(str(payload["liner_thickness_mm"]))
                    if payload.get("liner_thickness_mm") is not None
                    else None
                ),
            )
        ]
        shield_code = str(payload.get("window_shield_code") or "").strip().upper()
        if shield_code:
            window_mat = next(
                (
                    b.material_code
                    for b in safety_tables.isocorrosion_bands
                    if "GLASS" in b.material_code.upper()
                ),
                mat_code,
            )
            role_overrides.append(
                ResolvedWettedComponentBinding(
                    wetted_role="OPTICAL_WINDOW",
                    material_code=window_mat,
                    shield_code=shield_code,
                )
            )
        corr_v = evaluate_wetted_vector_corrosion(
            corr_ast,
            FluidOperatingDemand(
                species_id=species_id,
                concentration_pct=conc_pct,
                operating_temp_c=op_t,
                halide_ppm=(
                    Decimal(str(payload["halide_ppm"]))
                    if payload.get("halide_ppm") is not None
                    else None
                ),
                h2s_partial_kpa=(
                    Decimal(str(payload["h2s_partial_kpa"]))
                    if payload.get("h2s_partial_kpa") is not None
                    else None
                ),
            ),
            role_bindings_override=tuple(role_overrides),
        )

        clr_verdict_dict: JsonObject | None = None
        if fp in clr_asts and clr_asts[fp].insertion_specs:
            clr_ast = clr_asts[fp]
            norm_std = str(
                payload.get("buyer_norm_standard") or payload.get("norm_standard") or "ASME_B16_5"
            ).strip()
            rating_raw = str(
                payload.get("buyer_rating_code") or payload.get("rating_or_table_code") or "150"
            ).strip().upper()
            flange_map = build_flange_map(safety_tables)
            nom_dn = int(str(payload.get("nominal_dn") or "50"))
            eff_rating = rating_raw
            if (norm_std.upper(), nom_dn, eff_rating) not in flange_map and eff_rating.startswith("CLASS_"):
                stripped = eff_rating.removeprefix("CLASS_")
                if (norm_std.upper(), nom_dn, stripped) in flange_map:
                    eff_rating = stripped
            buyer_conn = MechanicalConnectionSpec(
                connection_kind=ConnectionKind(str(payload.get("connection_kind") or "FLANGED")),
                norm_standard=norm_std,
                nominal_dn=nom_dn,
                rating_or_table_code=eff_rating,
                facing_or_thread_form=FlangeFacingOrThreadForm(
                    str(payload.get("facing_or_thread_form") or "RF")
                ),
                schedule_code=(
                    str(payload["schedule_code"])
                    if payload.get("schedule_code") is not None
                    else "SCH_40"
                ),
                flange_material_code=mat_code,
            )
            req_opt = str(payload.get("option_code") or "").strip().upper()
            chosen_ins = next(
                (s for s in clr_ast.insertion_specs if s.option_code.upper() == req_opt),
                max(clr_ast.insertion_specs, key=lambda s: s.rigid_insertion_od_mm),
            )
            op_sg = (
                Decimal(str(payload["operating_sg"]))
                if payload.get("operating_sg") is not None
                else None
            )
            inst_norm_raw = payload.get("instrument_norm_standard")
            inst_rating_raw = payload.get("instrument_rating_code")
            if inst_norm_raw or inst_rating_raw:
                inst_norm = str(inst_norm_raw or norm_std).strip()
                inst_rating = str(inst_rating_raw or eff_rating).strip().upper()
                if (inst_norm.upper(), nom_dn, inst_rating) not in flange_map and inst_rating.startswith("CLASS_"):
                    stripped_inst = inst_rating.removeprefix("CLASS_")
                    if (inst_norm.upper(), nom_dn, stripped_inst) in flange_map:
                        inst_rating = stripped_inst
                instrument_conn = MechanicalConnectionSpec(
                    connection_kind=buyer_conn.connection_kind,
                    norm_standard=inst_norm,
                    nominal_dn=nom_dn,
                    rating_or_table_code=inst_rating,
                    facing_or_thread_form=buyer_conn.facing_or_thread_form,
                    schedule_code=buyer_conn.schedule_code,
                    flange_material_code=mat_code,
                )
            else:
                instrument_conn = buyer_conn
            clr_v = evaluate_connection_and_bore_clearance(
                buyer_conn=buyer_conn,
                instrument_conn=instrument_conn,
                insertion_spec=chosen_ins,
                flange_table=flange_map,
                schedules_by_dn=build_schedules_map(safety_tables),
                thread_table=build_thread_map(safety_tables),
                policy=clr_ast.policy,
                sibling_options=clr_ast.insertion_specs,
                operating_sg=op_sg,
            )
            clr_verdict_dict = clr_v.to_dict()

        stat_verdict_dict: JsonObject | None = None
        if fp in stat_asts:
            raw_med = str(payload.get("atmosphere_medium") or "GAS_VAPOUR_G").strip().upper()
            med_enum = (
                AtmosphereMediumKind(raw_med)
                if raw_med in AtmosphereMediumKind._value2member_map_
                else AtmosphereMediumKind.GAS_VAPOUR_G
            )
            req_stat = bool(
                payload.get("requires_statutory_approval")
                or (
                    payload.get("jurisdiction_code")
                    and str(payload.get("jurisdiction_code")).upper() != "SAFE_AREA"
                )
            )
            stat_v = evaluate_statutory_compliance_and_ibr_cousin(
                stat_asts[fp],
                BuyerStatutoryDemand(
                    requires_statutory_approval=req_stat,
                    jurisdiction_code=(
                        str(payload["jurisdiction_code"])
                        if payload.get("jurisdiction_code")
                        else None
                    ),
                    atmosphere_medium=med_enum,
                    required_epl_zone=(
                        str(payload["required_epl_zone"]) if payload.get("required_epl_zone") else None
                    ),
                    required_ignition_group=(
                        str(payload["required_ignition_group"])
                        if payload.get("required_ignition_group")
                        else None
                    ),
                    named_gas_code=(
                        str(payload["named_gas_code"]).strip().upper()
                        if payload.get("named_gas_code")
                        else None
                    ),
                    required_temp_class=(
                        str(payload["required_temp_class"]) if payload.get("required_temp_class") else None
                    ),
                    process_neck_temp_c=(
                        Decimal(str(payload["process_neck_temp_c"]))
                        if payload.get("process_neck_temp_c") is not None
                        else Decimal("40.00")
                    ),
                    evaluation_date_utc=datetime.now(timezone.utc).date(),
                ),
            )
            stat_verdict_dict = stat_v.to_dict()

        return {
            "family_code": fam_code,
            "variant_partition_key": part_key,
            "pt_verdict": pt_verdict_dict,
            "pt_envelope_verdict": pt_verdict_dict,
            "corrosion_verdict": corr_v.to_dict(),
            "clearance_verdict": clr_verdict_dict,
            "statutory_verdict": stat_verdict_dict,
        }

    async def propose_trace_witness_guided_patch_and_cegar_reread_async(
        self,
        *,
        cognitive_witnesses: Sequence[Mapping[str, object]],
        symbolic_counterexamples: Sequence[Mapping[str, object]],
        prior_retry_count: int = 0,
        bbox_reread_fn: Callable[[NormalizedBBoxBps, int], Awaitable[Mapping[str, object]]] | None = None,
        deterministic_solver_fn: Callable[[Mapping[str, object]], bool] | None = None,
    ) -> BoundedCegarBboxRereadOutcome:
        """Executes `FR-03 NS-3` trace-witness-guided `RC-01..07` patch proposal & `max_retries = 1` CEGAR re-read."""
        return await propose_trace_witness_guided_patch_and_cegar_reread_async(
            cognitive_witnesses=cognitive_witnesses,
            symbolic_counterexamples=symbolic_counterexamples,
            prior_retry_count=prior_retry_count,
            bbox_reread_fn=bbox_reread_fn,
            deterministic_solver_fn=deterministic_solver_fn,
        )


MAX_CEGAR_BBOX_REREAD_RETRIES: int = 1


@dataclass(frozen=True, slots=True)
class TraceWitnessGuidedPatchProposal:
    """Typed `RC-01..07` lexicon/rule/optical patch proposal synthesized from trace witnesses (`FR-03 NS-3`)."""

    root_cause_category: RootCauseCategory
    patch_target_kind: str
    target_identifier: str
    proposed_patch_payload: JsonObject
    counterexample_summary: str


@dataclass(frozen=True, slots=True)
class BoundedCegarBboxRereadOutcome:
    """Bounded `max_retries = 1` CEGAR `[bbox]` re-read & `< 2 ms` deterministic solver outcome (`FR-03 NS-3`)."""

    max_retries_ceiling: int
    retries_executed: int
    reread_attempted: bool
    deterministic_solver_verified: bool
    solver_elapsed_ms: Decimal
    terminal_state: str
    patch_proposals: tuple[TraceWitnessGuidedPatchProposal, ...]
    resolved_payload: JsonObject | None


def classify_counterexample_root_cause(
    witness_or_cex: Mapping[str, object],
) -> RootCauseCategory:
    """Maps a cognitive witness or symbolic cone/grammar counterexample into `RC-01..RC-07` (`FR-03 NS-3`)."""
    explicit_rc = str(witness_or_cex.get("root_cause_category") or "").strip().upper()
    if explicit_rc in RootCauseCategory._value2member_map_:
        return RootCauseCategory(explicit_rc)

    signal = " ".join(
        str(witness_or_cex.get(k) or "")
        for k in ("failure_code", "reason_code", "stage", "counterexample_kind", "detail")
    ).upper()
    if any(tok in signal for tok in ("OCR", "BBOX", "TABLE_CELL", "OPTICAL", "TRANSPOSED")):
        return RootCauseCategory.RC_01_OPTICAL_OCR_TABLE_FIDELITY
    if any(tok in signal for tok in ("RETRIEVAL", "RANK", "CHUNK", "EMBEDDING")):
        return RootCauseCategory.RC_02_RAG_RETRIEVAL_RANKING
    if any(tok in signal for tok in ("SYNONYM", "LEXICON", "ALIAS", "UNMAPPED_TOKEN", "DIALECT")):
        return RootCauseCategory.RC_03_SYNONYM_LEXICON_GAP
    if any(tok in signal for tok in ("LIFT", "SLOT_EXTRACT", "PROMPT", "AMBIGUOUS_SLOT")):
        return RootCauseCategory.RC_04_SEMANTIC_LIFTING_PROMPT
    if any(tok in signal for tok in ("PT_", "CORROSION", "CLEARANCE", "STATUTORY", "CONE_EMPTY", "GRAMMAR")):
        return RootCauseCategory.RC_05_ONTOLOGY_PHYSICS_RULE
    if any(tok in signal for tok in ("PAVA", "CALIBRATION", "ABSTAIN", "CONFIDENCE")):
        return RootCauseCategory.RC_06_CALIBRATION_ABSTENTION
    return RootCauseCategory.RC_07_CONCURRENCY_WIRING_STATE


def _extract_optional_bbox(entry: Mapping[str, object]) -> tuple[NormalizedBBoxBps, int] | None:
    raw_box = entry.get("bbox_bps") or entry.get("bbox_norm")
    page_no = int(str(entry.get("page_number") or 1))
    if isinstance(raw_box, NormalizedBBoxBps):
        return (raw_box, max(1, page_no))
    if isinstance(raw_box, Mapping):
        try:
            box = NormalizedBBoxBps(
                x0_bps=int(str(raw_box["x0_bps"])),
                y0_bps=int(str(raw_box["y0_bps"])),
                x1_bps=int(str(raw_box["x1_bps"])),
                y1_bps=int(str(raw_box["y1_bps"])),
            )
            return (box, max(1, page_no))
        except (KeyError, ValueError):
            return None
    return None


async def propose_trace_witness_guided_patch_and_cegar_reread_async(
    *,
    cognitive_witnesses: Sequence[Mapping[str, object]],
    symbolic_counterexamples: Sequence[Mapping[str, object]],
    prior_retry_count: int = 0,
    bbox_reread_fn: Callable[[NormalizedBBoxBps, int], Awaitable[Mapping[str, object]]] | None = None,
    deterministic_solver_fn: Callable[[Mapping[str, object]], bool] | None = None,
) -> BoundedCegarBboxRereadOutcome:
    """Synthesizes `RC-01..07` patch proposals and runs at most `1` bounded `[bbox]` CEGAR re-read (`FR-03 NS-3`)."""
    if isinstance(prior_retry_count, bool) or prior_retry_count < 0:
        raise ValueError("prior_retry_count must be a non-negative integer.")

    proposals: list[TraceWitnessGuidedPatchProposal] = []
    candidate_bbox: tuple[NormalizedBBoxBps, int] | None = None

    combined_entries: list[Mapping[str, object]] = [
        *symbolic_counterexamples,
        *cognitive_witnesses,
    ]
    for idx, entry in enumerate(combined_entries):
        rc = classify_counterexample_root_cause(entry)
        target_id = str(
            entry.get("target_identifier")
            or entry.get("slot_id")
            or entry.get("family_code")
            or f"witness_{idx + 1}"
        ).strip()
        summary = str(
            entry.get("detail")
            or entry.get("failure_code")
            or entry.get("reason_code")
            or rc.value
        ).strip()[:240]

        if rc is RootCauseCategory.RC_03_SYNONYM_LEXICON_GAP:
            patch_kind = "LEXICON_SYNONYM_PATCH"
            patch_body: JsonObject = {
                "alias_token": str(entry.get("unmapped_token") or target_id),
                "canonical_target": str(entry.get("suggested_canonical") or ""),
                "requires_steward_review": True,
            }
        elif rc is RootCauseCategory.RC_05_ONTOLOGY_PHYSICS_RULE:
            patch_kind = "SYMBOLIC_RULE_OR_PACK_DELTA_PATCH"
            patch_body = {
                "constraint_key": target_id,
                "counterexample_kind": str(entry.get("counterexample_kind") or "CONE_EMPTY"),
                "requires_two_touch_ratification": True,
            }
        elif rc in (
            RootCauseCategory.RC_01_OPTICAL_OCR_TABLE_FIDELITY,
            RootCauseCategory.RC_04_SEMANTIC_LIFTING_PROMPT,
        ):
            patch_kind = "BOUNDED_BBOX_OPTICAL_REREAD"
            extracted = _extract_optional_bbox(entry)
            if candidate_bbox is None and extracted is not None:
                candidate_bbox = extracted
            patch_body = {
                "target_slot": target_id,
                "max_retries": MAX_CEGAR_BBOX_REREAD_RETRIES,
            }
        else:
            patch_kind = "DIAGNOSTIC_TRIAGE_PROPOSAL"
            patch_body = {
                "root_cause": rc.value,
                "target": target_id,
            }

        proposals.append(
            TraceWitnessGuidedPatchProposal(
                root_cause_category=rc,
                patch_target_kind=patch_kind,
                target_identifier=target_id,
                proposed_patch_payload=patch_body,
                counterexample_summary=summary,
            )
        )

    if (
        prior_retry_count >= MAX_CEGAR_BBOX_REREAD_RETRIES
        or candidate_bbox is None
        or bbox_reread_fn is None
    ):
        return BoundedCegarBboxRereadOutcome(
            max_retries_ceiling=MAX_CEGAR_BBOX_REREAD_RETRIES,
            retries_executed=0,
            reread_attempted=False,
            deterministic_solver_verified=False,
            solver_elapsed_ms=Decimal("0.000"),
            terminal_state="AWAITING_ENGINEER_ASSIST",
            patch_proposals=tuple(proposals),
            resolved_payload=None,
        )

    box_obj, page_num = candidate_bbox
    reread_raw = await bbox_reread_fn(box_obj, page_num)
    reread_payload: JsonObject = {str(k): v for k, v in reread_raw.items()}  # type: ignore[misc]

    t0_ns = time.perf_counter_ns()
    solver_ok = bool(deterministic_solver_fn(reread_payload)) if deterministic_solver_fn is not None else False
    elapsed_ms = (Decimal(max(0, time.perf_counter_ns() - t0_ns)) / Decimal(1_000_000)).quantize(
        Decimal("0.001")
    )

    return BoundedCegarBboxRereadOutcome(
        max_retries_ceiling=MAX_CEGAR_BBOX_REREAD_RETRIES,
        retries_executed=1,
        reread_attempted=True,
        deterministic_solver_verified=solver_ok,
        solver_elapsed_ms=elapsed_ms,
        terminal_state="VERIFIED_RESOLVED" if solver_ok else "AWAITING_ENGINEER_ASSIST",
        patch_proposals=tuple(proposals),
        resolved_payload=reread_payload if solver_ok else None,
    )


from src.core.contexts.catalog_stewardship.safety_engineering.product_space_coverage_prover import (
    CoPrintedGraphicSiblingCandidate,
    CoprintAndGraphicChuteGateG2Receipt,
    FamilyProductSpaceEnvelopeInput,
    ProductDutyGridCell,
    ProductSpaceCoverageProofReport,
    prove_product_space_coverage_and_contradictions,
    verify_coprinted_and_graphic_chute_proposals_gate_g2,
)

__all__ = [
    "BoundedCegarBboxRereadOutcome",
    "CoPrintedGraphicSiblingCandidate",
    "CoprintAndGraphicChuteGateG2Receipt",
    "FamilyProductSpaceEnvelopeInput",
    "MAX_CEGAR_BBOX_REREAD_RETRIES",
    "MIN_POLICY_DIVISOR",
    "ProductDutyGridCell",
    "ProductSpaceCoverageProofReport",
    "SafetyStandardsUseCase",
    "TraceWitnessGuidedPatchProposal",
    "classify_counterexample_root_cause",
    "propose_trace_witness_guided_patch_and_cegar_reread_async",
    "prove_product_space_coverage_and_contradictions",
    "verify_coprinted_and_graphic_chute_proposals_gate_g2",
]
