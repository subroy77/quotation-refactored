"""Ring 3B Stateless Use Case: Cross-Slice G1/G2 Join Lifecycle & Z1 Dual-Key Revocation (`Q-SS-49`).

Implements `CrossSliceJoinLifecycleDrivingPort` over `GuildCheckpointRepositoryPort`,
`GovernanceWormNotaryPort`, optional `CatalogCompilerRepositoryPort`, and optional
`NormativeStandardsPackPort` (`0` SQL, `0` adapter imports, `0` floats, `0` `Any`, `0` `getattr`).
"""

from __future__ import annotations

import hashlib
from uuid import UUID, uuid4

from src.core.ports.driven.guild_specialist_ports import GuildCheckpointRepositoryPort
from src.core.ports.driven.platform_vault_finops_worm_ports import GovernanceWormNotaryPort
from src.core.ports.driven.slice_extractor_ports import CatalogCompilerRepositoryPort
from src.core.ports.driven.unit_of_work_and_security_ports import NormativeStandardsPackPort
from src.core.ports.driving.catalog_compilation_driving_ports import (
    CrossSliceJoinLifecycleDrivingPort,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
    SystemPermission,
)
from src.core.shared_kernel.primitives import JsonObject, TenantId
from src.core.shared_kernel.supply.supply_join_contracts import (
    CrossSliceJoinConfirmationRequestDto,
    CrossSliceJoinDryRunRequestDto,
    CrossSliceJoinDryRunResultDto,
    CrossSliceJoinEdgeRecord,
    CrossSliceJoinProposalRequestDto,
    CrossSliceJoinRevocationReceiptDto,
    CrossSliceJoinRevocationRequestDto,
    CrossSliceLinkMode,
    CrossSliceLinkStatus,
    JoinLifecycleContractError,
    JoinLifecycleErrorCode,
    assert_distinct_z1_dual_key_principals,
    detect_directed_join_cycles,
    evaluate_g1_join_dry_run,
)
from src.core.shared_kernel.worm_ledger import (
    WormGovernanceEventType,
    WormGovernancePinInput,
    apply_or_void_governance_pin_async,
    canonicalize_jcs_bytes,
)


class CrossSliceJoinLifecycleUseCase(CrossSliceJoinLifecycleDrivingPort):
    """Stateless orchestrator for G1/G2 cross-slice join dry-run, proposal, confirmation & Z1 revocation."""

    def __init__(
        self,
        *,
        guild_repo: GuildCheckpointRepositoryPort,
        worm_notary: GovernanceWormNotaryPort | None = None,
        compiler_repo: CatalogCompilerRepositoryPort | None = None,
        normative_pack_port: NormativeStandardsPackPort | None = None,
    ) -> None:
        self._guild_repo = guild_repo
        self._worm = worm_notary
        self._compiler_repo = compiler_repo
        self._pack_port = normative_pack_port

    async def _load_active_families_and_packs(
        self,
        tenant_id: UUID,
        *,
        fallback_families: tuple[str, ...] = (),
    ) -> tuple[frozenset[str], frozenset[str]]:
        active_families: set[str] = set()
        if self._compiler_repo is not None:
            _, cards = await self._compiler_repo.list_compiled_families(tenant_id)
            for card in cards:
                code = str(card.family_code).strip().upper()
                if code:
                    active_families.add(code)
        if not active_families:
            active_families.update(f.strip().upper() for f in fallback_families if f.strip())

        bound_slugs: set[str] = set()
        if self._pack_port is not None:
            pins = await self._pack_port.load_verified_tenant_pack_pins_async(tenant_id=tenant_id)
            for pin in pins:
                slug = str(pin.vertical_slug).strip()
                if slug:
                    bound_slugs.add(slug)
        return (frozenset(active_families), frozenset(bound_slugs))

    async def dry_run_cross_slice_join_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        request: CrossSliceJoinDryRunRequestDto,
    ) -> CrossSliceJoinDryRunResultDto:
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("CATALOG_STEWARD permission required to dry-run cross-slice joins.")
        existing_edges = await self._guild_repo.list_cross_slice_join_edges_async(
            principal.tenant_id,
            statuses=frozenset({CrossSliceLinkStatus.CONFIRMED_ACTIVE}),
        )
        edge_fams = tuple(
            fam
            for edge in existing_edges
            for fam in (edge.host_family_code, edge.target_family_code)
        )
        active_families, bound_slugs = await self._load_active_families_and_packs(
            principal.tenant_id,
            fallback_families=edge_fams + (request.host_family_code, request.target_family_code),
        )
        return evaluate_g1_join_dry_run(
            request=request,
            active_families=active_families,
            existing_edges=existing_edges,
            bound_vertical_slugs=bound_slugs,
        )

    async def propose_cross_slice_join_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        request: CrossSliceJoinProposalRequestDto,
    ) -> CrossSliceJoinEdgeRecord:
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("CATALOG_STEWARD permission required to propose cross-slice joins.")
        existing_edges = await self._guild_repo.list_cross_slice_join_edges_async(
            principal.tenant_id,
            statuses=frozenset({CrossSliceLinkStatus.CONFIRMED_ACTIVE}),
        )
        graph = [(e.host_family_code, e.target_family_code) for e in existing_edges]
        graph.append((request.host_family_code, request.target_family_code))
        cycles = detect_directed_join_cycles(graph)
        if cycles:
            raise JoinLifecycleContractError(
                JoinLifecycleErrorCode.JOIN_CYCLE_DETECTED,
                f"Proposed join introduces directed cycle(s): {cycles}",
            )
        record = CrossSliceJoinEdgeRecord(
            edge_id=uuid4(),
            tenant_id=TenantId(principal.tenant_id),
            host_family_code=request.host_family_code,
            host_variant_partition_key=request.host_variant_partition_key,
            target_family_code=request.target_family_code,
            target_variant_partition_key=request.target_variant_partition_key,
            link_mode=request.link_mode,
            attachment_policy=request.attachment_policy,
            physics_boundary_kind=request.physics_boundary_kind,
            mount_slot_lexorank=request.mount_slot_lexorank,
            composite_delimiter=request.composite_delimiter,
            min_instances=request.min_instances,
            max_instances=request.max_instances,
            link_status=CrossSliceLinkStatus.AWAITING_STEWARD_CONFIRM,
            proposed_by_slice_id=request.proposed_by_slice_id,
            host_anchor_id=request.host_anchor_id,
            target_anchor_id=request.target_anchor_id,
            host_premise_bbox_sha256=request.host_premise_bbox_sha256,
            target_premise_bbox_sha256=request.target_premise_bbox_sha256,
            compatibility_drg_model_code=request.compatibility_drg_model_code,
        )
        return await self._guild_repo.propose_cross_slice_join_edge_async(
            tenant_id=principal.tenant_id,
            record=record,
        )

    async def confirm_cross_slice_join_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        request: CrossSliceJoinConfirmationRequestDto,
    ) -> CrossSliceJoinEdgeRecord:
        if not principal.has_permission(SystemPermission.CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES):
            raise PermissionError("CATALOG_STEWARD permission required to confirm cross-slice joins.")
        if self._worm is None:
            raise PermissionError(
                "WORM_NOTARY_PORT_REQUIRED: GovernanceWormNotaryPort is required to confirm cross-slice joins."
            )
        existing = await self._guild_repo.get_cross_slice_join_edge_by_id_async(
            tenant_id=principal.tenant_id,
            edge_id=request.edge_id,
        )
        if existing is None:
            raise LookupError(f"Cross-slice join edge '{request.edge_id}' not found.")
        if existing.link_status is not request.expected_current_status:
            raise ValueError(
                f"CAS_STATUS_MISMATCH: expected {request.expected_current_status.value}, got {existing.link_status.value}."
            )
        confirmed_edges = await self._guild_repo.list_cross_slice_join_edges_async(
            principal.tenant_id,
            statuses=frozenset({CrossSliceLinkStatus.CONFIRMED_ACTIVE}),
        )
        host_samples = request.host_sample_model_codes or (f"{existing.host_family_code}-100",)
        target_samples = request.target_sample_model_codes or (f"{existing.target_family_code}-100",)
        dry_run_req = CrossSliceJoinDryRunRequestDto(
            host_family_code=existing.host_family_code,
            target_family_code=existing.target_family_code,
            link_mode=existing.link_mode,
            attachment_policy=existing.attachment_policy,
            physics_boundary_kind=existing.physics_boundary_kind,
            host_variant_partition_key=existing.host_variant_partition_key,
            target_variant_partition_key=existing.target_variant_partition_key,
            mount_slot_lexorank=existing.mount_slot_lexorank,
            composite_delimiter=existing.composite_delimiter,
            min_instances=existing.min_instances,
            max_instances=existing.max_instances,
            compatibility_drg_model_code=existing.compatibility_drg_model_code,
            host_sample_model_codes=(
                host_samples if existing.link_mode is CrossSliceLinkMode.G1_INLINE_SUBGRAMMAR_GRAFT else ()
            ),
            target_sample_model_codes=(
                target_samples if existing.link_mode is CrossSliceLinkMode.G1_INLINE_SUBGRAMMAR_GRAFT else ()
            ),
        )
        active_families, bound_slugs = await self._load_active_families_and_packs(
            principal.tenant_id,
            fallback_families=(existing.host_family_code, existing.target_family_code),
        )
        dry_res = evaluate_g1_join_dry_run(
            request=dry_run_req,
            active_families=active_families | frozenset({existing.host_family_code, existing.target_family_code}),
            existing_edges=confirmed_edges,
            bound_vertical_slugs=bound_slugs,
        )
        if not dry_res.passed:
            raise JoinLifecycleContractError(
                dry_res.error_codes[0],
                "; ".join(dry_res.diagnostics) or "Dry-run verification failed prior to confirmation.",
            )

        decision_payload: JsonObject = {
            "action": "CROSS_SLICE_JOIN_CONFIRMED",
            "edge_id": str(existing.edge_id),
            "host_family_code": existing.host_family_code,
            "target_family_code": existing.target_family_code,
            "link_mode": existing.link_mode.value,
            "rationale": request.confirmation_rationale,
        }
        payload_sha = hashlib.sha256(canonicalize_jcs_bytes(decision_payload)).hexdigest()
        worm_pin_input = WormGovernancePinInput(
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
            reason_code=f"CROSS_SLICE_JOIN_CONFIRM:{existing.host_family_code}:{existing.target_family_code}",
            decision_payload=decision_payload,
        )
        worm_pin = await self._worm.append_signed_governance_pin(worm_pin_input)
        dirty_families = (
            (existing.host_family_code, existing.host_variant_partition_key),
            (existing.target_family_code, existing.target_variant_partition_key),
        )
        return await apply_or_void_governance_pin_async(
            self._worm,
            worm_pin_input,
            self._guild_repo.confirm_cross_slice_join_edge_atomic_async(
                tenant_id=principal.tenant_id,
                edge_id=existing.edge_id,
                expected_current_status=request.expected_current_status,
                confirmed_by_entra_oid=principal.entra_oid,
                confirmed_steward_pin_id=request.confirmed_steward_pin_id,
                worm_governance_event_id=worm_pin.event_id,
                dirty_families_to_enqueue=dirty_families,
            ),
        )

    async def revoke_cross_slice_join_async(
        self,
        *,
        principal: AuthenticatedPrincipal,
        request: CrossSliceJoinRevocationRequestDto,
    ) -> CrossSliceJoinRevocationReceiptDto:
        if not principal.has_permission(SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE):
            raise PermissionError("SAFETY_APPROVER permission required to revoke cross-slice joins.")
        if self._worm is None:
            raise PermissionError(
                "WORM_NOTARY_PORT_REQUIRED: GovernanceWormNotaryPort is required to revoke cross-slice joins."
            )
        existing = await self._guild_repo.get_cross_slice_join_edge_by_id_async(
            tenant_id=principal.tenant_id,
            edge_id=request.edge_id,
        )
        if existing is None:
            raise LookupError(f"Cross-slice join edge '{request.edge_id}' not found.")
        if existing.link_status is not request.expected_current_status:
            raise ValueError(
                f"CAS_STATUS_MISMATCH: expected {request.expected_current_status.value}, got {existing.link_status.value}."
            )
        is_z1_shield = existing.requires_z1_dual_key()
        assert_distinct_z1_dual_key_principals(
            proposer_actor_sub=request.proposer_actor_sub,
            approver_actor_sub=request.approver_actor_sub,
            proposer_auth_age_seconds=request.proposer_auth_age_seconds,
            approver_auth_age_seconds=request.approver_auth_age_seconds,
            requires_z1_dual_key=is_z1_shield,
            approver_authority_role=request.approver_authority_role,
        )

        revocation_log_id = uuid4()
        revocation_payload: JsonObject = {
            "action": "CROSS_SLICE_JOIN_REVOKED",
            "revocation_log_id": str(revocation_log_id),
            "edge_id": str(existing.edge_id),
            "tenant_id": str(principal.tenant_id),
            "host_family_code": existing.host_family_code,
            "target_family_code": existing.target_family_code,
            "previous_status": existing.link_status.value,
            "new_status": CrossSliceLinkStatus.REVOKED_SUPERSEDED.value,
            "is_z1_safety_shield": is_z1_shield,
            "proposer_actor_sub": request.proposer_actor_sub,
            "approver_actor_sub": request.approver_actor_sub,
            "revocation_reason": request.revocation_reason,
        }
        payload_bytes = canonicalize_jcs_bytes(revocation_payload)
        payload_sha = hashlib.sha256(payload_bytes).hexdigest()
        notary_key_id, _pub_hex, notary_sig_hex = self._worm.sign_jcs_payload_raw(payload_bytes)

        worm_pin_input = WormGovernancePinInput(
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
            reason_code=f"CROSS_SLICE_JOIN_REVOKE:{existing.host_family_code}:{existing.target_family_code}",
            decision_payload=revocation_payload,
        )
        worm_pin = await self._worm.append_signed_governance_pin(worm_pin_input)
        dirty_families = (
            (existing.host_family_code, existing.host_variant_partition_key),
            (existing.target_family_code, existing.target_variant_partition_key),
        )
        draft_receipt = CrossSliceJoinRevocationReceiptDto(
            revocation_log_id=revocation_log_id,
            edge_id=existing.edge_id,
            tenant_id=TenantId(principal.tenant_id),
            previous_status=CrossSliceLinkStatus.CONFIRMED_ACTIVE,
            new_status=CrossSliceLinkStatus.REVOKED_SUPERSEDED,
            is_z1_safety_shield=is_z1_shield,
            proposer_actor_sub=request.proposer_actor_sub,
            approver_actor_sub=request.approver_actor_sub,
            worm_governance_event_id=worm_pin.event_id,
            notary_key_id=notary_key_id,
            notary_ed25519_sig_hex=notary_sig_hex,
            revocation_payload_jcs_sha256=payload_sha,
            dirty_families_enqueued=(existing.host_family_code, existing.target_family_code),
            committed_wal_lsn="0/1",
        )
        return await apply_or_void_governance_pin_async(
            self._worm,
            worm_pin_input,
            self._guild_repo.revoke_cross_slice_join_edge_atomic_async(
                tenant_id=principal.tenant_id,
                edge_id=existing.edge_id,
                expected_current_status=request.expected_current_status,
                revocation_reason=request.revocation_reason,
                proposer_auth_age_seconds=request.proposer_auth_age_seconds,
                approver_auth_age_seconds=request.approver_auth_age_seconds,
                receipt=draft_receipt,
                dirty_families_to_enqueue=dirty_families,
            ),
        )


__all__ = ["CrossSliceJoinLifecycleUseCase"]
