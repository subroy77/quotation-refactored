"""Explicit DI Supply Driving-Port Adapters (`src/adapters/driving/web_api/supply_driving_adapters.py`).

Implements the 4 Supply Driving Ports (`CatalogCompilerExplorerDrivingPort`,
`CatalogIngestionAndOpticalDrivingPort`, `CohortAndDiscoveryDrivingPort`,
`ProposalTemplateStudioDrivingPort`) with zero `src.adapters.driven` or `src.bootstrap` imports.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from dataclasses import asdict, replace
from datetime import datetime, timezone
import hashlib
import json
import re
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException

from src.core.contexts.catalog_stewardship.ingestion.upload_contracts import (
    SupplySourceArtifactRecord,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.morphology_ast import (
    encode_ast_assignment_to_model_code,
    parse_model_code_to_ast_assignment,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.oem_tuple_matrix import (
    evaluate_oem_tuple_matrix,
)
from src.core.contexts.proposal_closure.output_template_contracts import (
    EXPECTED_EXTENSION_BY_SLOT,
    EXPECTED_MEDIA_TYPE_BY_SLOT,
    MarketProfileScope,
    TemplateArtifactSlot,
    TemplateResolutionTier,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import (
    CatalogBlobVaultPort,
    FinOpsTelemetryPort,
)
from src.core.ports.driven.proposal_template_ports import (
    StationeryPreviewRecord,
    StationeryPreviewStorePort,
)
from src.core.ports.driving.catalog_compilation_driving_ports import (
    CatalogCompilerExplorerDrivingPort,
)
from src.core.ports.driving.catalog_ingestion_driving_ports import (
    CatalogIngestionAndOpticalDrivingPort,
    CohortAndDiscoveryDrivingPort,
    ProposalTemplateStudioDrivingPort,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthenticatedPrincipal,
)
from src.core.shared_kernel.supply.supply_glassbox_ux_contracts import (
    SUPPLY_GLASSBOX_ALLOWED_KEBAB_SVG_ATTRS,
    SUPPLY_GLASSBOX_DAG_ROUTE_PATH,
    SupplyDagCausalProofViewDto,
    SupplyDagColumnKind,
    SupplyDagEdgeSpec,
    SupplyDagNodeSpec,
    SupplyGlassboxGateVerdict,
)
from src.core.shared_kernel.supply.supply_sql_closure_contracts import (
    parse_canonical_supply_wal_lsn,
)
from src.core.shared_kernel.supply.supply_wire_openapi_contracts import (
    normalize_supply_etag_if_none_match_tokens,
)

def _clean_dag_text(raw_text: str, *, fallback: str, max_len: int = 160) -> str:
    cleaned = re.sub(r"[\x00-\x1f\x7f\u00a0\u2028\u2029]+", " ", str(raw_text or "")).strip()
    if len(cleaned) < 2:
        cleaned = fallback
    return cleaned[:max_len].strip() or fallback


def _clean_dag_artifact_id(raw_id: str | None, *, fallback_seed: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9-]", "-", str(raw_id or "")).strip("-")
    if len(cleaned) < 8:
        cleaned = f"src-{hashlib.sha256(fallback_seed.encode('utf-8')).hexdigest()[:16]}"
    return cleaned[:64]


def _coerce_dag_page_num(raw_val: Any, *, default: int = 1) -> int:
    if raw_val is None or isinstance(raw_val, bool):
        return default
    try:
        parsed = int(raw_val)
    except (TypeError, ValueError):
        return default
    return max(1, min(10000, parsed))


def _extract_source_slice_dag_fields(
    s_ref: Any,
    *,
    idx: int,
) -> tuple[str, str | None, int, int, str]:
    """Extract `(slice_id, artifact_id, page_start, page_end, filename)` from dict or DTO."""
    if isinstance(s_ref, Mapping):
        raw_slice_id = s_ref.get("slice_id")
        raw_artifact_id = s_ref.get("artifact_id")
        raw_filename = s_ref.get("filename")
        raw_start = s_ref.get("page_start_index")
        raw_end = s_ref.get("page_end_index")
        raw_page = s_ref.get("page_number")
    else:
        raw_slice_id = getattr(s_ref, "slice_id", None)
        raw_artifact_id = getattr(s_ref, "artifact_id", None)
        raw_filename = getattr(s_ref, "filename", None)
        raw_start = getattr(s_ref, "page_start_index", None)
        raw_end = getattr(s_ref, "page_end_index", None)
        raw_page = getattr(s_ref, "page_number", None)

    slice_id = str(raw_slice_id or "").strip() or f"slice-{idx + 1}"
    artifact_id = (
        str(raw_artifact_id).strip()
        if raw_artifact_id is not None and str(raw_artifact_id).strip()
        else None
    )
    filename = str(raw_filename or "").strip()
    p_start = _coerce_dag_page_num(raw_start if raw_start is not None else raw_page, default=1)
    p_end = _coerce_dag_page_num(raw_end, default=p_start)
    if p_end < p_start:
        p_end = p_start
    return slice_id, artifact_id, p_start, p_end, filename


class CatalogCompilerExplorerDrivingAdapter(CatalogCompilerExplorerDrivingPort):
    """Explicit DI driving adapter implementing `CatalogCompilerExplorerDrivingPort`."""

    def __init__(
        self,
        *,
        compiler_repo: Any,
        extractor_port: Any,
        wal_fence_port: Any | None = None,
    ) -> None:
        if compiler_repo is None:
            raise RuntimeError("Catalog compiler repository port is required.")
        if extractor_port is None:
            raise RuntimeError("Catalog slice extractor port is required.")
        self._compiler_repo = compiler_repo
        self._extractor_port = extractor_port
        self._wal_fence_port = wal_fence_port

    async def _read_committed_wal_lsn(self) -> str:
        if self._wal_fence_port is None:
            raise HTTPException(
                status_code=503,
                detail="Supply WAL fence port is not initialized.",
            )
        return str(await self._wal_fence_port.read_current_committed_wal_lsn())

    async def _enforce_min_wal_lsn(self, min_wal_lsn: str | None) -> None:
        if min_wal_lsn is None:
            return
        parse_canonical_supply_wal_lsn(min_wal_lsn)
        if self._wal_fence_port is not None:
            standby_ok = bool(await self._wal_fence_port.fence_min_wal_lsn(min_wal_lsn))
            if not standby_ok:
                raise HTTPException(
                    status_code=503,
                    detail=f"WAL_LSN_FENCE_UNSATISFIED: standby replica behind '{min_wal_lsn}'.",
                )

    async def get_compiler_workspace_overview_async(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None = None,
        min_wal_lsn: str | None = None,
    ) -> Any:
        await self._enforce_min_wal_lsn(min_wal_lsn)
        summary, _ = await self._compiler_repo.list_compiled_families(tenant_id, build_id=build_id)
        return summary

    async def trigger_compiler_run_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        bootstrap_from_active_slices_if_empty: bool = True,
        force_reextract_active_slices: bool = False,
        max_outbox_events: int = 250,
    ) -> tuple[Any, str]:
        report = await self._compiler_repo.run_salsa_compiler_drain(
            tenant_id,
            extractor_port=self._extractor_port,
            worker_id=actor_oid,
            bootstrap_from_active_slices_if_empty=bootstrap_from_active_slices_if_empty,
            force_reextract_active_slices=force_reextract_active_slices,
            max_outbox_events=max_outbox_events,
        )
        wal_lsn = await self._read_committed_wal_lsn()
        return report, wal_lsn

    async def list_compiled_families_async(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None = None,
        morphology_filter: str | None = None,
        tier_filter: str | None = None,
        query_text: str | None = None,
        min_wal_lsn: str | None = None,
    ) -> tuple[Any, tuple[Any, ...]]:
        await self._enforce_min_wal_lsn(min_wal_lsn)
        summary, cards = await self._compiler_repo.list_compiled_families(
            tenant_id, build_id=build_id
        )
        q_norm = (query_text or "").strip().lower()
        filtered = tuple(
            c
            for c in cards
            if (not morphology_filter or c.morphology_archetype == morphology_filter)
            and (not tier_filter or c.authority_tier == tier_filter)
            and (
                not q_norm
                or q_norm in c.family_code.lower()
                or q_norm in c.display_title.lower()
                or q_norm in c.printed_prefix_token.lower()
            )
        )
        return summary, filtered

    async def get_compiled_family_detail_async(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        variant_partition_key: str = "ROOT",
        build_id: UUID | None = None,
        min_wal_lsn: str | None = None,
    ) -> Any:
        await self._enforce_min_wal_lsn(min_wal_lsn)
        return await self._compiler_repo.get_compiled_family_detail(
            tenant_id,
            family_code=family_code,
            variant_partition_key=variant_partition_key,
            build_id=build_id,
        )

    async def evaluate_family_oem_duty_point_async(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        variant_partition_key: str,
        duty_parameters: tuple[tuple[str, str], ...],
        min_wal_lsn: str | None = None,
    ) -> Any:
        from decimal import Decimal

        await self._enforce_min_wal_lsn(min_wal_lsn)
        detail = await self._compiler_repo.get_compiled_family_detail(
            tenant_id,
            family_code=family_code,
            variant_partition_key=variant_partition_key,
        )
        if detail is None:
            raise LookupError(f"Family '{family_code}' not found.")
        p_map = dict(duty_parameters)
        p_bar = Decimal(str(p_map.get("pressure_bar_g") or "0"))
        t_c = Decimal(str(p_map.get("temp_c") or "25"))
        sg_val = Decimal(str(p_map["sg"])) if p_map.get("sg") not in (None, "") else None
        haz_req = str(p_map.get("hazardous_area_required") or "").lower() == "true"
        return evaluate_oem_tuple_matrix(
            detail.oem_tuples,
            demand_pressure_bar_g=p_bar,
            demand_temp_c=t_c,
            demand_sg=sg_val,
            hazardous_area_required=haz_req,
        )

    async def decode_or_encode_family_model_code_async(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        variant_partition_key: str,
        model_code: str | None,
        slot_tokens: tuple[tuple[str, str], ...],
        expected_model_code: str | None = None,
        min_wal_lsn: str | None = None,
    ) -> tuple[str, tuple[tuple[str, str], ...], bool]:
        await self._enforce_min_wal_lsn(min_wal_lsn)
        detail = await self._compiler_repo.get_compiled_family_detail(
            tenant_id,
            family_code=family_code,
            variant_partition_key=variant_partition_key,
        )
        if detail is None:
            raise LookupError(f"Family '{family_code}' not found.")
        ast = detail.morphology_ast
        if slot_tokens:
            clean_assign = {str(k): str(v).strip() for k, v in slot_tokens if str(k).strip()}
            encoded = encode_ast_assignment_to_model_code(ast, clean_assign)
            parsed = parse_model_code_to_ast_assignment(ast, encoded)
        elif model_code:
            parsed = parse_model_code_to_ast_assignment(ast, model_code)
            encoded = encode_ast_assignment_to_model_code(ast, parsed)
        else:
            raise ValueError("Provide either non-empty 'model_code' or 'assignment'.")
        matched = True
        if expected_model_code:
            exp_parsed = parse_model_code_to_ast_assignment(ast, expected_model_code)
            matched = parsed == exp_parsed
        return encoded, tuple(parsed.items()), matched

    async def list_compiler_conflicts_async(
        self,
        tenant_id: UUID,
        *,
        build_id: UUID | None = None,
        only_open: bool = False,
        min_wal_lsn: str | None = None,
    ) -> tuple[Any, ...]:
        await self._enforce_min_wal_lsn(min_wal_lsn)
        return await self._compiler_repo.list_conflict_tickets(
            tenant_id, build_id=build_id, only_open=only_open
        )

    async def get_family_causal_proof_dag_async(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        variant_partition_key: str = "ROOT",
        build_id: UUID | None = None,
        min_wal_lsn: str | None = None,
    ) -> SupplyDagCausalProofViewDto | None:
        await self._enforce_min_wal_lsn(min_wal_lsn)
        detail = await self._compiler_repo.get_compiled_family_detail(
            tenant_id,
            family_code=family_code,
            variant_partition_key=variant_partition_key,
            build_id=build_id,
        )
        if detail is None:
            return None

        nodes: list[SupplyDagNodeSpec] = []
        edges: list[SupplyDagEdgeSpec] = []
        seen_node_ids: set[str] = set()
        col0_ids: list[str] = []

        for idx, s_ref in enumerate(detail.source_slices[:6]):
            nid = f"src_slice_{idx}"
            if nid in seen_node_ids:
                continue
            seen_node_ids.add(nid)
            col0_ids.append(nid)
            slice_id, artifact_id, p_start, p_end, s_filename = (
                _extract_source_slice_dag_fields(s_ref, idx=idx)
            )
            page_tag = f"p.{p_start}" if p_end == p_start else f"pp.{p_start}-{p_end}"
            raw_slice_label = (
                f"Slice {slice_id[:16]} {s_filename} {page_tag}"
                if s_filename
                else f"Slice {slice_id[:16]} {page_tag}"
            )
            nodes.append(
                SupplyDagNodeSpec(
                    node_id=nid,
                    column_kind=SupplyDagColumnKind.SOURCE_ANCHOR_BBOX,
                    label=_clean_dag_text(
                        raw_slice_label,
                        fallback=f"Source Slice {idx + 1}",
                    ),
                    confidence_bps=9500,
                    source_artifact_id=_clean_dag_artifact_id(
                        artifact_id, fallback_seed=f"{family_code}:slice:{idx}"
                    ),
                    source_page_number=p_start,
                    bbox_clickable=True,
                    merkle_leaf_code=None,
                )
            )

        for idx, (slot_key, prov_ref) in enumerate(sorted(detail.domain_provenance.items())[:6]):
            nid = f"src_prov_{idx}"
            if nid in seen_node_ids:
                continue
            seen_node_ids.add(nid)
            col0_ids.append(nid)
            if isinstance(prov_ref, Mapping):
                p_filename = str(prov_ref.get("filename") or "")
                p_page_raw = prov_ref.get("page_number")
                p_artifact_raw = prov_ref.get("artifact_id")
            else:
                p_filename = str(getattr(prov_ref, "filename", "") or "")
                p_page_raw = getattr(prov_ref, "page_number", None)
                p_artifact_raw = getattr(prov_ref, "artifact_id", None)
            p_artifact_id = (
                str(p_artifact_raw).strip()
                if p_artifact_raw is not None and str(p_artifact_raw).strip()
                else None
            )
            p_page = _coerce_dag_page_num(p_page_raw, default=1)
            nodes.append(
                SupplyDagNodeSpec(
                    node_id=nid,
                    column_kind=SupplyDagColumnKind.SOURCE_ANCHOR_BBOX,
                    label=_clean_dag_text(
                        f"{slot_key}: {p_filename} p.{p_page}",
                        fallback=f"Anchor {slot_key}",
                    ),
                    confidence_bps=9500,
                    source_artifact_id=_clean_dag_artifact_id(
                        p_artifact_id, fallback_seed=f"{family_code}:prov:{slot_key}"
                    ),
                    source_page_number=p_page,
                    bbox_clickable=True,
                    merkle_leaf_code=None,
                )
            )

        if not col0_ids:
            fallback_nid = "src_family_root"
            col0_ids.append(fallback_nid)
            nodes.append(
                SupplyDagNodeSpec(
                    node_id=fallback_nid,
                    column_kind=SupplyDagColumnKind.SOURCE_ANCHOR_BBOX,
                    label=_clean_dag_text(
                        f"{detail.family_code} Compiled Source Root",
                        fallback="Source Root",
                    ),
                    confidence_bps=8500,
                    source_artifact_id=_clean_dag_artifact_id(
                        detail.build_id, fallback_seed=f"{family_code}:root"
                    ),
                    source_page_number=1,
                    bbox_clickable=True,
                    merkle_leaf_code=None,
                )
            )

        g2_dict = detail.gate_g2_report.to_dict()
        g2_passed = bool(g2_dict.get("passed", True))
        morph_node_id = "rule_morphology_ast"
        nodes.append(
            SupplyDagNodeSpec(
                node_id=morph_node_id,
                column_kind=SupplyDagColumnKind.GUILD_STEP_AND_LINKER_GATE,
                label=_clean_dag_text(
                    f"AST {detail.morphology_ast.morphology_archetype.value} ({len(detail.morphology_ast.slots)} slots)",
                    fallback="Morphology AST Rule",
                ),
                confidence_bps=10000 if g2_passed else 7000,
                source_artifact_id=None,
                source_page_number=None,
                bbox_clickable=False,
                merkle_leaf_code=None,
            )
        )
        col1_ids = [morph_node_id]

        if detail.oem_tuples:
            oem_node_id = "rule_oem_tuples"
            col1_ids.append(oem_node_id)
            nodes.append(
                SupplyDagNodeSpec(
                    node_id=oem_node_id,
                    column_kind=SupplyDagColumnKind.GUILD_STEP_AND_LINKER_GATE,
                    label=_clean_dag_text(
                        f"OEM Operating Matrix ({len(detail.oem_tuples)} rows)",
                        fallback="OEM Operating Matrix",
                    ),
                    confidence_bps=9500,
                    source_artifact_id=None,
                    source_page_number=None,
                    bbox_clickable=False,
                    merkle_leaf_code=None,
                )
            )

        if detail.dependency_edges:
            dep_node_id = "rule_dependency_edges"
            col1_ids.append(dep_node_id)
            nodes.append(
                SupplyDagNodeSpec(
                    node_id=dep_node_id,
                    column_kind=SupplyDagColumnKind.GUILD_STEP_AND_LINKER_GATE,
                    label=_clean_dag_text(
                        f"Dependency Constraints ({len(detail.dependency_edges)} edges)",
                        fallback="Dependency Constraints",
                    ),
                    confidence_bps=9500,
                    source_artifact_id=None,
                    source_page_number=None,
                    bbox_clickable=False,
                    merkle_leaf_code=None,
                )
            )

        leaf_c1_id = "seal_compiled_spec"
        leaf_c2_id = "seal_gate_g2_proof"
        nodes.append(
            SupplyDagNodeSpec(
                node_id=leaf_c1_id,
                column_kind=SupplyDagColumnKind.MERKLE_LEAF_AND_SEAL,
                label=_clean_dag_text(
                    f"{detail.family_code} {detail.authority_tier} Spec",
                    fallback="Compiled Family Spec",
                ),
                confidence_bps=10000 if g2_passed else 7500,
                source_artifact_id=None,
                source_page_number=None,
                bbox_clickable=False,
                merkle_leaf_code="C1",
            )
        )
        nodes.append(
            SupplyDagNodeSpec(
                node_id=leaf_c2_id,
                column_kind=SupplyDagColumnKind.MERKLE_LEAF_AND_SEAL,
                label=_clean_dag_text(
                    f"Gate G2 Bijection ({'PASS' if g2_passed else 'HOLD'}) Build {detail.build_id[:8]}",
                    fallback="Gate G2 Seal",
                ),
                confidence_bps=10000 if g2_passed else 7500,
                source_artifact_id=None,
                source_page_number=None,
                bbox_clickable=False,
                merkle_leaf_code="C2",
            )
        )

        for idx, src_id in enumerate(col0_ids):
            edges.append(
                SupplyDagEdgeSpec(
                    edge_id=f"edge_s1_{idx}",
                    source_node_id=src_id,
                    target_node_id=morph_node_id,
                    gate_or_step_ref="S1",
                )
            )
        for idx, mid_id in enumerate(col1_ids[1:], start=1):
            edges.append(
                SupplyDagEdgeSpec(
                    edge_id=f"edge_mid_{idx}",
                    source_node_id=col0_ids[0],
                    target_node_id=mid_id,
                    gate_or_step_ref=f"S{min(4, idx + 1)}",
                )
            )
        edges.append(
            SupplyDagEdgeSpec(
                edge_id="edge_leaf_c1",
                source_node_id=morph_node_id,
                target_node_id=leaf_c1_id,
                gate_or_step_ref="LEAF_C1",
            )
        )
        edges.append(
            SupplyDagEdgeSpec(
                edge_id="edge_leaf_c2",
                source_node_id=col1_ids[-1],
                target_node_id=leaf_c2_id,
                gate_or_step_ref="LEAF_C2",
            )
        )

        fam_upper = detail.family_code.strip().upper()
        svg_attrs = tuple(sorted(SUPPLY_GLASSBOX_ALLOWED_KEBAB_SVG_ATTRS))[:4]
        return SupplyDagCausalProofViewDto(
            family_code=fam_upper,
            route_path=SUPPLY_GLASSBOX_DAG_ROUTE_PATH,
            rendered_at_utc_iso=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            nodes=tuple(nodes),
            edges=tuple(edges),
            svg_attributes_used=svg_attrs,
            raw_receipt_json_toggle_enabled=True,
            bbox_spotlight_callback_wired=True,
            verdict=SupplyGlassboxGateVerdict.PASS,
        )


class CatalogIngestionDrivingAdapter(CatalogIngestionAndOpticalDrivingPort):
    """Explicit DI driving adapter implementing `CatalogIngestionAndOpticalDrivingPort`."""

    def __init__(
        self,
        *,
        ingestion_repo: Any,
        optical_repo: Any,
        blob_vault: CatalogBlobVaultPort,
        sandbox_parser_port: Any | None = None,
        coord_extractor_port: Any | None = None,
        finops_port: FinOpsTelemetryPort | None = None,
        template_sanitizer_port: Any | None = None,
        optical_normalizer_hooks_fn: Callable[[], Any] | None = None,
        wal_fence_port: Any | None = None,
        has_database_runtime: bool = False,
    ) -> None:
        if ingestion_repo is None:
            raise RuntimeError("Catalog ingestion repository port is required.")
        if optical_repo is None:
            raise RuntimeError("Optical extraction repository port is required.")
        if blob_vault is None:
            raise RuntimeError("Blob vault port is required.")
        self._ingestion_repo = ingestion_repo
        self._optical_repo = optical_repo
        self._blob_vault = blob_vault
        self._sandbox_parser_port = sandbox_parser_port
        self._coord_extractor_port = coord_extractor_port
        self._finops_port = finops_port
        self._template_sanitizer_port = template_sanitizer_port
        self._optical_normalizer_hooks_fn = optical_normalizer_hooks_fn
        self._wal_fence_port = wal_fence_port
        self._has_database_runtime = bool(has_database_runtime)

    async def _read_committed_wal_lsn(self) -> str:
        if self._wal_fence_port is None:
            raise HTTPException(
                status_code=503,
                detail="Supply WAL fence port is not initialized.",
            )
        return str(await self._wal_fence_port.read_current_committed_wal_lsn())

    async def _enforce_min_wal_lsn(self, min_wal_lsn: str | None) -> None:
        if min_wal_lsn is None:
            return
        parse_canonical_supply_wal_lsn(min_wal_lsn)
        if self._wal_fence_port is not None:
            standby_ok = bool(await self._wal_fence_port.fence_min_wal_lsn(min_wal_lsn))
            if not standby_ok:
                raise HTTPException(
                    status_code=503,
                    detail=f"WAL_LSN_FENCE_UNSATISFIED: standby replica behind '{min_wal_lsn}'.",
                )

    def _require_optical_runtime(self) -> tuple[Any, Any, FinOpsTelemetryPort, Any]:
        if (
            self._sandbox_parser_port is None
            or self._coord_extractor_port is None
            or self._finops_port is None
            or self._optical_normalizer_hooks_fn is None
        ):
            raise HTTPException(
                status_code=503,
                detail="Optical extraction runtime ports are not initialized.",
            )
        return (
            self._sandbox_parser_port,
            self._coord_extractor_port,
            self._finops_port,
            self._optical_normalizer_hooks_fn(),
        )

    @staticmethod
    def _coerce_uuid(val: UUID | str) -> UUID:
        return val if isinstance(val, UUID) else UUID(str(val))

    @staticmethod
    def _coerce_door_kind(door_kind: Any) -> Any:
        from src.core.contexts.catalog_stewardship.ingestion.source_ingestion_contracts import (
            SupplyIngestionDoorKind,
        )

        if isinstance(door_kind, SupplyIngestionDoorKind):
            return door_kind
        return SupplyIngestionDoorKind(str(door_kind).strip().upper())

    @staticmethod
    def _coerce_reextract_mode(reextract_mode: Any) -> Any:
        from src.core.contexts.catalog_stewardship.ingestion.upload_contracts import ReExtractMode

        if isinstance(reextract_mode, ReExtractMode):
            return reextract_mode
        return ReExtractMode(str(reextract_mode).strip().upper())

    @staticmethod
    def _coerce_artifact_class(raw_val: Any) -> Any:
        from src.core.contexts.catalog_stewardship.ingestion.source_ingestion_contracts import (
            SupplyArtifactClass,
        )

        if isinstance(raw_val, SupplyArtifactClass):
            return raw_val
        norm = str(raw_val or "").strip().upper()
        if not norm or norm == "PDF_BROCHURE_C1":
            return SupplyArtifactClass.CATALOG_OR_IOM_PDF
        return SupplyArtifactClass(norm)

    async def _hydrate_manifest_sidecars(
        self,
        tenant_id: UUID,
        manifest: Any,
        *,
        focus_page: int | None = None,
        sub_span_ref: str | None = None,
        progressive: bool = False,
    ) -> Any:
        import zstandard as zstd

        from src.adapters.driving.workers.ingestion_drain_handlers import parse_claim_check_uri
        from src.core.contexts.catalog_stewardship.ingestion.spatial_anchors import (
            SubWordAmberHaloSpan,
            TokenCalloutRef,
        )
        from src.core.shared_kernel.spatial import CalloutMarkerPosition, NormalizedBBoxBps

        pages = manifest.pages or ()
        if not pages:
            return self._manifest_to_json_dict(manifest)

        pol = await self._optical_repo.get_active_optical_policy(tenant_id)
        eager_max = max(1, int(pol.studio_eager_sidecar_hydrate_max_pages))
        eff_focus = focus_page if focus_page is not None else pages[0].unit_index
        hydrate_all = (not progressive) and (len(pages) <= eager_max)
        page_by_idx = {p.unit_index: p for p in pages}
        decomp = zstd.ZstdDecompressor()

        def _parse_bbox(raw_box: Any) -> NormalizedBBoxBps | None:
            if not isinstance(raw_box, Mapping):
                return None
            raw_poly = raw_box.get("poly8_bps")
            poly_t = (
                tuple(int(v) for v in raw_poly)
                if isinstance(raw_poly, list) and len(raw_poly) == 8
                else None
            )
            return NormalizedBBoxBps(
                x0_bps=int(raw_box.get("x0_bps", 0)),
                y0_bps=int(raw_box.get("y0_bps", 0)),
                x1_bps=int(raw_box.get("x1_bps", 10000)),
                y1_bps=int(raw_box.get("y1_bps", 10000)),
                poly8_bps=poly_t,  # type: ignore[arg-type]
            )

        hydrated_anchors_by_page: dict[int, tuple[Any, ...]] = {}
        for u_idx, anchor_tuple in sorted(manifest.anchors_by_page.items()):
            target_focus = eff_focus if progressive else focus_page
            should_hydrate = (
                hydrate_all
                or (target_focus == u_idx)
                or (bool(sub_span_ref) and focus_page is None)
            )
            pg_summary = page_by_idx.get(u_idx)
            if not should_hydrate or pg_summary is None or not pg_summary.anchors_blob_uri:
                hydrated_anchors_by_page[u_idx] = anchor_tuple
                continue

            by_lexo: dict[str, dict[str, Any]] = {}
            try:
                sc_cont, sc_blob = parse_claim_check_uri(pg_summary.anchors_blob_uri)
                eff_sidecar_tid = (
                    None
                    if (
                        sc_cont == "supply-extraction-cache"
                        and "/" not in sc_blob
                        and len(sc_blob) == 64
                    )
                    else tenant_id
                )
                sc_zst = await self._blob_vault.get_claim_check_bytes(
                    container_name=sc_cont,
                    blob_name=sc_blob,
                    tenant_id=eff_sidecar_tid,
                )
                sc_json = json.loads(decomp.decompress(sc_zst).decode("utf-8"))
                for blk in sc_json.get("anchors") or []:
                    if isinstance(blk, dict) and blk.get("block_lexorank"):
                        by_lexo[str(blk["block_lexorank"])] = blk
            except Exception:
                hydrated_anchors_by_page[u_idx] = anchor_tuple
                continue

            hydrated_recs: list[Any] = []
            for a_rec in anchor_tuple:
                sc_blk = by_lexo.get(a_rec.block_lexorank)
                if sc_blk is None:
                    hydrated_recs.append(a_rec)
                    continue
                updates: dict[str, Any] = {}
                sc_md = sc_blk.get("markdown_preview")
                if isinstance(sc_md, str) and sc_md:
                    updates["markdown_preview"] = sc_md
                existing_lists = {
                    "dual_witness_conflicts": a_rec.dual_witness_conflicts,
                    "footnote_markers": a_rec.footnote_markers,
                    "unresolved_callout_markers": a_rec.unresolved_callout_markers,
                    "cross_ref_hints": a_rec.cross_ref_hints,
                    "watermark_flags": a_rec.watermark_flags,
                }
                for list_key, cur_val in existing_lists.items():
                    sc_list = sc_blk.get(list_key)
                    if isinstance(sc_list, list) and len(sc_list) > len(cur_val):
                        updates[list_key] = tuple(str(item) for item in sc_list)
                if not a_rec.amber_halo_spans and isinstance(sc_blk.get("amber_halo_spans"), list):
                    halos: list[SubWordAmberHaloSpan] = []
                    for h in sc_blk["amber_halo_spans"]:
                        if not isinstance(h, Mapping):
                            continue
                        h_box = _parse_bbox(h.get("bbox_bps"))
                        if h_box is None:
                            continue
                        halos.append(
                            SubWordAmberHaloSpan(
                                token_text=str(h.get("token_text") or ""),
                                native_witness_token=(
                                    str(h["native_witness_token"])
                                    if h.get("native_witness_token") is not None
                                    else None
                                ),
                                reason_code=str(h.get("reason_code") or ""),
                                bbox_bps=h_box,
                                word_conf_bps=int(h.get("word_conf_bps", 0)),
                            )
                        )
                    if halos:
                        updates["amber_halo_spans"] = tuple(halos)
                if not a_rec.callout_refs and isinstance(sc_blk.get("callout_refs"), list):
                    crefs: list[TokenCalloutRef] = []
                    for c in sc_blk["callout_refs"]:
                        if not isinstance(c, Mapping):
                            continue
                        pos_raw = str(c.get("position") or CalloutMarkerPosition.SUPERSCRIPT.value)
                        pos_enum = (
                            CalloutMarkerPosition(pos_raw)
                            if pos_raw in CalloutMarkerPosition._value2member_map_
                            else CalloutMarkerPosition.SUPERSCRIPT
                        )
                        crefs.append(
                            TokenCalloutRef(
                                host_span=str(c.get("host_span") or ""),
                                clean_token=str(c.get("clean_token") or ""),
                                marker=str(c.get("marker") or ""),
                                position=pos_enum,
                                bbox_bps=_parse_bbox(c.get("bbox_bps")),
                            )
                        )
                    if crefs:
                        updates["callout_refs"] = tuple(crefs)
                if not a_rec.html_table_preview and sc_blk.get("html_table_preview"):
                    updates["html_table_preview"] = str(sc_blk["html_table_preview"])
                if sc_blk.get("cells") and isinstance(sc_blk.get("cells"), list):
                    updates["cells"] = tuple(
                        dict(c) for c in sc_blk["cells"] if isinstance(c, Mapping)
                    )
                if not a_rec.borderless_kv_rows and isinstance(
                    sc_blk.get("borderless_kv_rows"), list
                ):
                    updates["borderless_kv_rows"] = tuple(
                        (str(r[0]), str(r[1]))
                        for r in sc_blk["borderless_kv_rows"]
                        if isinstance(r, (list, tuple)) and len(r) >= 2
                    )
                if sc_blk.get("is_visual_figure"):
                    updates["is_visual_figure"] = True
                if not a_rec.heading_level and sc_blk.get("heading_level"):
                    updates["heading_level"] = int(sc_blk["heading_level"])
                hydrated_recs.append(replace(a_rec, **updates) if updates else a_rec)
            hydrated_anchors_by_page[u_idx] = tuple(hydrated_recs)

        return self._manifest_to_json_dict(
            replace(manifest, anchors_by_page=hydrated_anchors_by_page)
        )

    @staticmethod
    def _manifest_to_json_dict(manifest: Any) -> dict[str, Any]:
        if isinstance(manifest, dict):
            return manifest
        anchors_dict: dict[int, list[dict[str, Any]]] = {}
        for u_idx, a_tup in sorted(manifest.anchors_by_page.items()):
            anchors_dict[int(u_idx)] = [
                asdict(a) if not isinstance(a, dict) else a for a in a_tup
            ]
        return {
            "tenant_id": manifest.tenant_id,
            "artifact_id": manifest.artifact_id,
            "original_filename": manifest.original_filename,
            "file_sha256": manifest.file_sha256,
            "artifact_status": manifest.artifact_status,
            "extraction_gen": manifest.extraction_gen,
            "active_extractor_version": manifest.active_extractor_version,
            "page_count": manifest.page_count,
            "billed_pages_count": manifest.billed_pages_count,
            "cache_avoided_pages_count": manifest.cache_avoided_pages_count,
            "billed_micro_inr": manifest.billed_micro_inr,
            "avoided_micro_inr": manifest.avoided_micro_inr,
            "formatted_billed_inr": manifest.formatted_billed_inr,
            "formatted_avoided_inr": manifest.formatted_avoided_inr,
            "pages": [asdict(p) if not isinstance(p, dict) else p for p in manifest.pages],
            "anchors_by_page": anchors_dict,
        }

    async def check_upload_hashes_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        door_kind: str,
        batch_label: str,
        reextract_mode: Any,
        w3c_traceparent: str,
        candidates: tuple[Any, ...],
        force_sas_lane: bool = False,
        append_to_batch_id: UUID | None = None,
    ) -> tuple[Any, str]:
        kwargs: dict[str, Any] = {
            "tenant_id": tenant_id,
            "actor_oid": self._coerce_uuid(actor_oid),
            "actor_display": "Catalog Steward",
            "door_kind": self._coerce_door_kind(door_kind),
            "batch_label": batch_label,
            "reextract_mode": self._coerce_reextract_mode(reextract_mode),
            "w3c_traceparent": w3c_traceparent,
            "candidates": candidates,
        }
        if append_to_batch_id is not None:
            # Never dropped by the fallback below: a repository that cannot add to a batch must
            # fail, not quietly create a new one.
            kwargs["append_to_batch_id"] = append_to_batch_id
        if force_sas_lane:
            kwargs["force_sas_lane"] = True
        try:
            plan = await self._ingestion_repo.create_preflight_batch_and_classify(**kwargs)
        except TypeError:
            if "force_sas_lane" not in kwargs:
                raise
            kwargs.pop("force_sas_lane", None)
            plan = await self._ingestion_repo.create_preflight_batch_and_classify(**kwargs)
        return plan, f'W/"batch-{plan.batch_id}"'

    async def upload_inline_verified_stream_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        batch_id: UUID,
        job_id: UUID | None,
        door_kind: str,
        relative_path: str,
        declared_mime_type: str,
        expected_sha256_hex: str,
        declared_byte_size: int,
        chunk_iter: AsyncIterator[bytes],
        explicit_artifact_class: str | None = None,
        w3c_traceparent: str = "",
    ) -> tuple[Any, Any, str]:
        from src.core.contexts.catalog_stewardship.ingestion.source_ingestion_contracts import (
            infer_mime_type_from_path,
            infer_supply_artifact_class,
            verify_artifact_magic_header_bytes,
        )
        from src.core.contexts.catalog_stewardship.ingestion.upload_contracts import (
            DIRECT_SAS_HARD_MAX_BYTES,
        )

        eff_actor_oid = self._coerce_uuid(actor_oid)
        eff_door = self._coerce_door_kind(door_kind)
        explicit_cls = (
            self._coerce_artifact_class(explicit_artifact_class)
            if explicit_artifact_class
            else None
        )
        eff_class = infer_supply_artifact_class(relative_path, explicit_cls)
        eff_mime = (declared_mime_type or "").strip() or infer_mime_type_from_path(relative_path)
        try:
            receipt, head_bytes = await self._blob_vault.stream_quarantine_blob_verified(
                tenant_id=tenant_id,
                expected_sha256_hex=expected_sha256_hex,
                max_bytes=DIRECT_SAS_HARD_MAX_BYTES,
                content_type=eff_mime,
                chunk_iter=chunk_iter,
            )
        except RuntimeError as exc:
            if "DigestIntegrity" in type(exc).__name__ or "MISMATCH" in str(exc):
                raise ValueError(str(exc)) from exc
            raise

        if declared_byte_size > 0 and receipt.byte_length != declared_byte_size:
            await self._blob_vault.delete_unsealed_blob(
                container_name=receipt.container_name,
                blob_name=receipt.blob_name,
                tenant_id=tenant_id,
            )
            raise ValueError(
                f"BYTE_SIZE_MISMATCH: declared={declared_byte_size} vs streamed={receipt.byte_length}."
            )

        ok_magic, err_magic = verify_artifact_magic_header_bytes(
            eff_class, relative_path, head_bytes
        )
        if not ok_magic:
            await self._blob_vault.delete_unsealed_blob(
                container_name=receipt.container_name,
                blob_name=receipt.blob_name,
                tenant_id=tenant_id,
            )
            magic_code = f"STAGE_W1_MAGIC_HEADER_REJECTED:{err_magic or 'INVALID_MAGIC_BYTES'}"
            await self._ingestion_repo.reject_arrival_corrupt_or_mismatch(
                tenant_id=tenant_id,
                batch_id=batch_id,
                job_id=job_id,
                error_code=magic_code,
                quarantine_mismatch=False,
                verified_sha256_hex=receipt.sha256_hex,
            )
            raise ValueError(f"{magic_code} on '{relative_path}'.")

        if eff_class.value == "CORPORATE_OUTPUT_TEMPLATE":
            if self._template_sanitizer_port is None:
                raise HTTPException(
                    status_code=503,
                    detail="Template sanitizer port is not initialized.",
                )
            from src.core.contexts.proposal_closure.output_template_contracts import (
                verify_single_template_asset_check_c8,
            )

            low_rel = relative_path.lower()
            if low_rel.endswith(".xlsx"):
                slot_role = TemplateArtifactSlot.MASTER_SCHEDULE_AND_TQ_XLSX
            elif low_rel.endswith((".html", ".htm")):
                slot_role = TemplateArtifactSlot.ISA20_DATASHEET_PAGED_HTML
            else:
                slot_role = TemplateArtifactSlot.TECH_OFFER_LETTERHEAD_DOCX
            tpl_bytes = await self._blob_vault.get_claim_check_bytes(
                container_name=receipt.container_name,
                blob_name=receipt.blob_name,
                tenant_id=tenant_id,
            )
            verdict = await asyncio.to_thread(
                self._template_sanitizer_port.sanitize_and_coalesce_template,
                tpl_bytes,
                filename=relative_path.rsplit("/", 1)[-1],
                template_slot_role=slot_role,
            )
            if not verdict.is_safe:
                reasons_joined = "; ".join(verdict.rejection_reasons)
                code = (
                    "STAGE_W2_CHECK_C8_MISSING_SAFETY_ANCHOR"
                    if "CHECK_C8" in reasons_joined
                    else "STAGE_W2_OPENXML_SECURITY_REJECTED"
                )
                await self._ingestion_repo.reject_arrival_corrupt_or_mismatch(
                    tenant_id=tenant_id,
                    batch_id=batch_id,
                    job_id=job_id,
                    error_code=code,
                    quarantine_mismatch=False,
                    verified_sha256_hex=receipt.sha256_hex,
                )
                raise ValueError(f"{code}: {reasons_joined}")
            c8_report = verify_single_template_asset_check_c8(
                slot_role,
                verdict.detected_anchor_slots,
                verdict.hidden_anchor_violations,
            )
            if not c8_report.passed:
                diag_joined = "; ".join(c8_report.diagnostics)
                await self._ingestion_repo.reject_arrival_corrupt_or_mismatch(
                    tenant_id=tenant_id,
                    batch_id=batch_id,
                    job_id=job_id,
                    error_code="STAGE_W2_CHECK_C8_MISSING_SAFETY_ANCHOR",
                    quarantine_mismatch=False,
                    verified_sha256_hex=receipt.sha256_hex,
                )
                raise ValueError(
                    f"STAGE_W2_CHECK_C8_MISSING_SAFETY_ANCHOR: {diag_joined}"
                )

        art_rec, job_rec = await self._ingestion_repo.record_inline_verified_arrival(
            tenant_id=tenant_id,
            batch_id=batch_id,
            job_id=job_id,
            actor_oid=eff_actor_oid,
            actor_display="Catalog Steward",
            door_kind=eff_door,
            relative_path=relative_path,
            declared_mime_type=eff_mime,
            byte_size=receipt.byte_length,
            verified_sha256_hex=receipt.sha256_hex,
            quarantine_blob_uri=receipt.claim_check_uri,
            explicit_artifact_class=explicit_cls,
            w3c_traceparent=w3c_traceparent,
        )
        wal_lsn = await self._read_committed_wal_lsn()
        return art_rec, job_rec, wal_lsn

    async def init_quarantine_sas_upload_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        batch_id: UUID,
        job_id: UUID | None,
        door_kind: str,
        artifact_class: str,
        relative_path: str,
        declared_mime_type: str,
        declared_byte_size: int,
        client_claimed_sha256: str,
    ) -> tuple[Any, str]:
        from src.core.contexts.catalog_stewardship.ingestion.upload_contracts import (
            SAS_TTL_MINUTES,
        )

        upload_id = uuid4()
        eff_actor_oid = self._coerce_uuid(actor_oid)
        eff_door = self._coerce_door_kind(door_kind)
        eff_class = self._coerce_artifact_class(artifact_class)
        sas_grant = await self._blob_vault.mint_quarantine_upload_sas(
            tenant_id=tenant_id,
            upload_id=upload_id,
            client_sha256_hex=client_claimed_sha256,
            ttl_minutes=SAS_TTL_MINUTES,
        )
        await self._ingestion_repo.create_quarantine_sas_session(
            upload_id=upload_id,
            tenant_id=tenant_id,
            batch_id=batch_id,
            job_id=job_id,
            actor_oid=eff_actor_oid,
            door_kind=eff_door,
            artifact_class=eff_class,
            relative_path=relative_path,
            declared_mime_type=declared_mime_type,
            declared_byte_size=declared_byte_size,
            client_claimed_sha256=client_claimed_sha256,
            staging_blob_path=sas_grant.staging_blob_name,
            sas_expires_at_utc_iso=sas_grant.expires_at_utc_iso,
        )
        wal_lsn = await self._read_committed_wal_lsn()
        return sas_grant, wal_lsn

    async def commit_quarantine_sas_upload_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        upload_id: UUID,
        wait_for_quarantine_scan: bool = False,
        defer_quarantine_scan_worker: bool = False,
        w3c_traceparent: str = "",
    ) -> tuple[Any, dict[str, Any], str]:
        from src.adapters.driving.workers.ingestion_drain_handlers import (
            drain_quarantine_sas_verifications_once,
        )
        from src.core.contexts.catalog_stewardship.ingestion.upload_contracts import (
            DIRECT_SAS_HARD_MAX_BYTES,
        )

        eff_actor_oid = self._coerce_uuid(actor_oid)
        sess = await self._ingestion_repo.get_upload_session(tenant_id, upload_id=upload_id)
        if sess is None:
            raise LookupError(f"Upload session '{upload_id}' not found.")
        if sess.actor_oid != str(eff_actor_oid):
            raise PermissionError("Cannot commit another operator's SAS session.")

        verified_head = await self._blob_vault.verify_quarantine_staging_head_size(
            staging_blob_name=sess.staging_blob_path,
            declared_byte_size=sess.declared_byte_size,
            hard_max_bytes=DIRECT_SAS_HARD_MAX_BYTES,
        )
        q_uri = f"blob://supply-airlock-quarantine/{sess.staging_blob_path}"
        job_rec = await self._ingestion_repo.commit_quarantine_sas_session_enqueued(
            tenant_id=tenant_id,
            upload_id=upload_id,
            quarantine_blob_uri=q_uri,
            w3c_traceparent=w3c_traceparent,
        )
        scan_report: dict[str, Any] = {"verified_head_byte_size": verified_head}
        if not defer_quarantine_scan_worker:
            if wait_for_quarantine_scan:
                rep = await drain_quarantine_sas_verifications_once(
                    self._ingestion_repo,
                    self._blob_vault,
                    tenant_ids=(tenant_id,),
                    batch_id_filter=UUID(sess.batch_id),
                )
                scan_report = asdict(rep)
            else:
                scan_report["scan_enqueued"] = True
        wal_lsn = await self._read_committed_wal_lsn()
        return job_rec, scan_report, wal_lsn

    async def cancel_pending_batch_uploads_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        batch_id: UUID,
    ) -> tuple[int, str]:
        cnt = await self._ingestion_repo.cancel_abandoned_batch_uploads(
            tenant_id=tenant_id,
            batch_id=batch_id,
            actor_oid=self._coerce_uuid(actor_oid),
        )
        wal_lsn = await self._read_committed_wal_lsn()
        return cnt, wal_lsn

    async def get_batch_progress_async(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID,
        since_seq: int = 0,
        if_none_match_tokens: Sequence[str] | frozenset[str] = (),
        min_wal_lsn: str | None = None,
    ) -> tuple[Any, str, bool]:
        await self._enforce_min_wal_lsn(min_wal_lsn)
        inm = ", ".join(sorted(if_none_match_tokens)) if if_none_match_tokens else None
        snap = await self._ingestion_repo.query_supply_batch_progress(
            tenant_id, batch_id=batch_id, since_seq=since_seq, if_none_match=inm
        )
        if snap is None:
            return None, "", False
        etag = snap.weak_etag or f'W/"batch-{batch_id}-seq-{since_seq}"'
        norm_etag = normalize_supply_etag_if_none_match_tokens(etag)
        not_mod = bool(snap.not_modified_304) or (
            bool(if_none_match_tokens)
            and since_seq > 0
            and ("*" in if_none_match_tokens or any(tok in if_none_match_tokens for tok in norm_etag))
        )
        return snap, etag, not_mod

    async def get_latest_upload_batch_async(
        self,
        tenant_id: UUID,
        *,
        min_wal_lsn: str | None = None,
    ) -> Any:
        await self._enforce_min_wal_lsn(min_wal_lsn)
        latest_id = await self._ingestion_repo.get_latest_supply_batch_id(tenant_id)
        if not latest_id:
            return None
        return await self._ingestion_repo.query_supply_batch_progress(
            tenant_id, batch_id=UUID(str(latest_id)), since_seq=0
        )

    async def list_registered_artifacts_async(
        self,
        tenant_id: UUID,
        *,
        limit: int = 200,
        offset: int = 0,
        search_query: str | None = None,
        status_filter: str | None = None,
        sort: str = "recent",
        folder_filter: str | None = None,
        include_folders: bool = True,
        min_wal_lsn: str | None = None,
    ) -> tuple[tuple[SupplySourceArtifactRecord, ...], dict[str, Any]]:
        await self._enforce_min_wal_lsn(min_wal_lsn)
        items = await self._ingestion_repo.list_supply_source_artifacts(
            tenant_id,
            limit=limit,
            offset=offset,
            search_query=search_query,
            status_filter=status_filter,
            sort=sort,
            folder_filter=folder_filter,
        )
        summary = await self._ingestion_repo.count_supply_source_artifacts_summary(
            tenant_id,
            search_query=search_query,
            status_filter=status_filter,
            folder_filter=folder_filter,
            include_folders=include_folders,
        )
        return tuple(items), summary

    async def trigger_optical_extraction_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        batch_id: UUID | None = None,
        artifact_id: UUID | None = None,
        execution_mode: str = "INSTANT_DRAIN",
        reextract_mode: Any = "NONE_SKIP_DUPLICATE",
        wait_for_drain: bool | None = None,
        batch_cap_micro_inr: int | None = None,
        max_jobs_cap: int | None = None,
        only_below_algo_rev: int | None = None,
    ) -> tuple[Any, int, dict[str, Any], str, bool]:
        from src.adapters.driving.workers.ingestion_drain_handlers import (
            drain_optical_extractions_once,
        )

        _ = actor_oid
        eff_reextract = self._coerce_reextract_mode(reextract_mode)
        raw_exec = (execution_mode or "INSTANT_DRAIN").strip().upper()
        wake_keda = (raw_exec == "KEDA_ACA_JOB") and self._has_database_runtime
        enqueued_count = await self._optical_repo.enqueue_optical_extraction(
            tenant_id=tenant_id,
            batch_id=batch_id,
            artifact_id=artifact_id,
            reextract_mode=eff_reextract,
            wake_keda_background=wake_keda,
            only_below_algo_rev=only_below_algo_rev,
        )
        eff_wait = bool(wait_for_drain) if wait_for_drain is not None else (artifact_id is not None)
        optical_report: dict[str, Any] = {}
        accepted_async = bool(wake_keda)

        if not wake_keda:
            sandbox_parser, coord_extractor, finops_port, norm_hooks = (
                self._require_optical_runtime()
            )
            eff_max_jobs = max_jobs_cap if max_jobs_cap is not None else max(250, enqueued_count)
            if eff_wait:
                rep = await drain_optical_extractions_once(
                    self._optical_repo,
                    self._blob_vault,
                    sandbox_parser,
                    coord_extractor,
                    finops_port,
                    normalizer_hooks=norm_hooks,
                    tenant_ids=(tenant_id,),
                    batch_id_filter=batch_id,
                    artifact_id_filter=artifact_id,
                    batch_cap_micro_inr=batch_cap_micro_inr,
                    max_jobs_cap=eff_max_jobs,
                )
                optical_report = asdict(rep)
            elif enqueued_count > 0:
                accepted_async = True

        manifest = None
        if artifact_id is not None and eff_wait and not accepted_async:
            manifest = await self.get_artifact_optical_pages_async(
                tenant_id, artifact_id=artifact_id
            )
        wal_lsn = await self._read_committed_wal_lsn()
        return manifest, enqueued_count, optical_report, wal_lsn, accepted_async

    async def unlock_password_protected_pdf_ephemeral_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        artifact_id: UUID,
        passphrase: str,
        wait_for_drain: bool = False,
    ) -> tuple[Any, str]:
        from src.adapters.driving.workers.ingestion_drain_handlers import (
            drain_optical_extractions_once,
            parse_claim_check_uri,
        )

        _ = actor_oid
        art = await self._ingestion_repo.get_artifact_by_id(tenant_id, artifact_id)
        if art is None:
            del passphrase
            raise LookupError(f"Artifact '{artifact_id}' not found.")

        src_uri = art.sanitized_blob_uri or art.quarantine_blob_uri
        if not src_uri:
            del passphrase
            raise ValueError("Artifact has no verified quarantine/sanitized blob URI.")

        if self._sandbox_parser_port is None:
            del passphrase
            raise HTTPException(
                status_code=503, detail="Sandbox media parser port is not initialized."
            )

        src_cont, src_blob = parse_claim_check_uri(src_uri)
        pdf_bytes = await self._blob_vault.get_claim_check_bytes(
            container_name=src_cont,
            blob_name=src_blob,
            tenant_id=tenant_id,
        )

        try:
            verdict = await self._sandbox_parser_port.inspect_or_unlock_pdf_isolated(
                pdf_bytes=pdf_bytes, ephemeral_passphrase=passphrase
            )
        finally:
            del passphrase

        if not verdict.ok or verdict.unlocked_pdf_bytes is None or verdict.envelope is None:
            raise ValueError(f"PASSPHRASE_UNLOCK_FAILED:{verdict.diagnostic_code}")

        unl_sha = hashlib.sha256(verdict.unlocked_pdf_bytes).hexdigest()
        receipt = await self._blob_vault.put_claim_check_blob(
            container_name="supply-sources-sanitized",
            content_bytes=verdict.unlocked_pdf_bytes,
            content_type="application/pdf",
            blob_name_override=f"{tenant_id}/unlocked/{unl_sha}.pdf",
            tenant_id=tenant_id,
        )
        await self._optical_repo.record_ephemeral_unlocked_derivative(
            tenant_id=tenant_id,
            artifact_id=artifact_id,
            sanitized_blob_uri=receipt.claim_check_uri,
            page_count=verdict.envelope.page_count,
        )

        if wait_for_drain:
            sandbox_parser, coord_extractor, finops_port, norm_hooks = (
                self._require_optical_runtime()
            )
            await drain_optical_extractions_once(
                self._optical_repo,
                self._blob_vault,
                sandbox_parser,
                coord_extractor,
                finops_port,
                normalizer_hooks=norm_hooks,
                tenant_ids=(tenant_id,),
                artifact_id_filter=artifact_id,
            )

        manifest = await self.get_artifact_optical_pages_async(
            tenant_id, artifact_id=artifact_id
        )
        if manifest is None:
            manifest = {
                "tenant_id": str(tenant_id),
                "artifact_id": str(artifact_id),
                "original_filename": art.original_filename,
                "file_sha256": art.file_sha256,
                "artifact_status": art.artifact_status,
                "extraction_gen": art.active_extraction_gen,
                "active_extractor_version": art.active_extractor_version,
                "page_count": verdict.envelope.page_count,
                "total_pages": verdict.envelope.page_count,
                "sanitized_blob_uri": receipt.claim_check_uri,
                "billed_pages_count": 0,
                "cache_avoided_pages_count": 0,
                "billed_micro_inr": 0,
                "avoided_micro_inr": 0,
                "formatted_billed_inr": "0.00",
                "formatted_avoided_inr": "0.00",
                "pages": [],
                "anchors_by_page": {},
            }
        elif isinstance(manifest, dict):
            manifest["sanitized_blob_uri"] = receipt.claim_check_uri
            manifest.setdefault("total_pages", verdict.envelope.page_count)
        wal_lsn = await self._read_committed_wal_lsn()
        return manifest, wal_lsn

    async def get_artifact_optical_pages_async(
        self,
        tenant_id: UUID,
        *,
        artifact_id: UUID,
        focus_page: int | None = None,
        sub_span_ref: str | None = None,
        progressive: bool = False,
        min_wal_lsn: str | None = None,
    ) -> Any:
        await self._enforce_min_wal_lsn(min_wal_lsn)
        manifest = await self._optical_repo.get_artifact_optical_manifest(
            tenant_id, artifact_id=artifact_id, focus_page_only=focus_page
        )
        if manifest is None:
            return None
        return await self._hydrate_manifest_sidecars(
            tenant_id,
            manifest,
            focus_page=focus_page,
            sub_span_ref=sub_span_ref,
            progressive=progressive,
        )

    async def get_artifact_single_page_anchors_async(
        self,
        tenant_id: UUID,
        *,
        artifact_id: UUID,
        page_number: int,
        min_wal_lsn: str | None = None,
    ) -> Any:
        await self._enforce_min_wal_lsn(min_wal_lsn)
        return await self._optical_repo.get_artifact_single_page_anchors(
            tenant_id, artifact_id=artifact_id, unit_index=page_number
        )

    async def get_cached_page_png_bytes_async(
        self,
        tenant_id: UUID,
        *,
        unit_sha256: str,
        if_none_match_tokens: Sequence[str] | frozenset[str] = (),
        min_wal_lsn: str | None = None,
    ) -> tuple[bytes | None, str, bool]:
        from src.adapters.driving.workers.ingestion_drain_handlers import parse_claim_check_uri

        await self._enforce_min_wal_lsn(min_wal_lsn)
        uri = await self._optical_repo.get_cached_page_png_uri(
            tenant_id, unit_sha256=unit_sha256
        )
        if not uri:
            raise LookupError(f"Page PNG '{unit_sha256}' not found.")
        etag = f'"{unit_sha256.strip().lower()}"'
        norm_etag = normalize_supply_etag_if_none_match_tokens(etag)
        if if_none_match_tokens and (
            "*" in if_none_match_tokens
            or any(tok in if_none_match_tokens for tok in norm_etag)
        ):
            return None, etag, True
        cont_name, blob_name = parse_claim_check_uri(uri)
        data = await self._blob_vault.get_claim_check_bytes(
            container_name=cont_name,
            blob_name=blob_name,
            tenant_id=tenant_id,
        )
        return data, etag, False


class CohortDiscoveryDrivingAdapter(CohortAndDiscoveryDrivingPort):
    """Explicit DI driving adapter implementing `CohortAndDiscoveryDrivingPort`."""

    def __init__(
        self,
        *,
        barrier_repo: Any,
        discovery_repo: Any,
        ingestion_repo: Any | None = None,
        blob_vault: CatalogBlobVaultPort | None = None,
        discovery_adapters: Mapping[Any, Any] | None = None,
        wal_fence_port: Any | None = None,
    ) -> None:
        if barrier_repo is None:
            raise RuntimeError("Cohort barrier repository port is required.")
        if discovery_repo is None:
            raise RuntimeError("Source discovery repository port is required.")
        self._barrier_repo = barrier_repo
        self._discovery_repo = discovery_repo
        self._ingestion_repo = ingestion_repo
        self._blob_vault = blob_vault
        self._discovery_adapters = discovery_adapters
        self._wal_fence_port = wal_fence_port

    async def _read_committed_wal_lsn(self) -> str:
        if self._wal_fence_port is None:
            raise HTTPException(
                status_code=503,
                detail="Supply WAL fence port is not initialized.",
            )
        return str(await self._wal_fence_port.read_current_committed_wal_lsn())

    async def _enforce_min_wal_lsn(self, min_wal_lsn: str | None) -> None:
        if min_wal_lsn is None:
            return
        parse_canonical_supply_wal_lsn(min_wal_lsn)
        if self._wal_fence_port is not None:
            standby_ok = bool(await self._wal_fence_port.fence_min_wal_lsn(min_wal_lsn))
            if not standby_ok:
                raise HTTPException(
                    status_code=503,
                    detail=f"WAL_LSN_FENCE_UNSATISFIED: standby replica behind '{min_wal_lsn}'.",
                )

    async def get_cohort_barrier_status_async(
        self,
        tenant_id: UUID,
        *,
        batch_id: UUID | None = None,
        if_none_match_tokens: Sequence[str] | frozenset[str] = (),
        min_wal_lsn: str | None = None,
    ) -> tuple[Any, str, bool]:
        await self._enforce_min_wal_lsn(min_wal_lsn)
        snap = await self._barrier_repo.get_cohort_barrier_status(tenant_id, batch_id=batch_id)
        if snap is None:
            return None, "", False
        etag = snap.cohort_etag
        norm_etag = normalize_supply_etag_if_none_match_tokens(etag)
        not_mod = bool(if_none_match_tokens) and (
            "*" in if_none_match_tokens
            or any(tok in if_none_match_tokens for tok in norm_etag)
        )
        return snap, etag, not_mod

    async def ratify_cohort_barrier_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        batch_id: UUID | None = None,
        expected_cohort_etag: str | None = None,
        steward_note: str = "",
        principal: AuthenticatedPrincipal,
    ) -> tuple[Any, str]:
        _ = actor_oid
        if principal.tenant_id != tenant_id:
            raise PermissionError("TENANT_ISOLATION_VIOLATION: principal.tenant_id mismatch.")
        outcome = await self._barrier_repo.ratify_cohort_barrier(
            tenant_id=tenant_id,
            steward_oid=principal.entra_oid,
            steward_display=principal.display_name,
            roles_exercised=tuple(r.value for r in principal.effective_roles),
            batch_id=batch_id,
            expected_cohort_etag=expected_cohort_etag or "",
            steward_note=steward_note,
        )
        wal_lsn = await self._read_committed_wal_lsn()
        return outcome, wal_lsn

    async def exclude_rejected_job_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        job_id: UUID,
        reason_code: str,
        principal: AuthenticatedPrincipal,
    ) -> tuple[Any, str]:
        _ = actor_oid
        if principal.tenant_id != tenant_id:
            raise PermissionError("TENANT_ISOLATION_VIOLATION: principal.tenant_id mismatch.")
        eff_uti = (principal.token_uti or "").strip()
        if not eff_uti:
            raise PermissionError("AUTHENTICATED_TOKEN_UTI_REQUIRED")
        outcome = await self._barrier_repo.exclude_corrupt_or_rejected_job(
            tenant_id=tenant_id,
            job_id=job_id,
            steward_oid=principal.entra_oid,
            steward_display=principal.display_name,
            entra_tid=principal.entra_tid,
            roles_exercised=tuple(r.value for r in principal.effective_roles),
            token_uti=eff_uti,
            auth_mode=principal.auth_scheme.value,
            reason_code=reason_code,
        )
        wal_lsn = await self._read_committed_wal_lsn()
        return outcome, wal_lsn

    async def get_outbox_summary_async(
        self,
        tenant_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
        event_type: str | None = None,
        status_filter: str | None = None,
        search_query: str | None = None,
        min_wal_lsn: str | None = None,
    ) -> Any:
        await self._enforce_min_wal_lsn(min_wal_lsn)
        return await self._barrier_repo.get_outbox_summary(
            tenant_id,
            limit=limit,
            offset=offset,
            event_type=event_type,
            status_filter=status_filter,
            search_query=search_query,
        )

    async def get_discovery_tray_async(
        self,
        tenant_id: UUID,
        *,
        include_resolved: bool = False,
        limit: int = 100,
        offset: int = 0,
        search_query: str | None = None,
        state_filter: str | None = None,
        connector_id: UUID | None = None,
        min_wal_lsn: str | None = None,
    ) -> tuple[tuple[Any, ...], tuple[Any, ...], dict[str, Any]]:
        await self._enforce_min_wal_lsn(min_wal_lsn)
        now_utc = datetime.now(timezone.utc)
        cands = await self._discovery_repo.list_discovery_tray(
            tenant_id,
            observed_at_utc=now_utc,
            include_resolved=include_resolved,
            limit=limit,
            offset=offset,
            search_query=search_query,
            state_filter=state_filter,
            connector_id=connector_id,
        )
        filtered_count = await self._discovery_repo.count_discovery_tray_filtered(
            tenant_id,
            observed_at_utc=now_utc,
            include_resolved=include_resolved,
            search_query=search_query,
            state_filter=state_filter,
            connector_id=connector_id,
        )
        conns = await self._discovery_repo.list_connectors(tenant_id)
        summary = dict(
            await self._discovery_repo.get_discovery_tray_summary(
                tenant_id, observed_at_utc=now_utc
            )
        )
        summary["filtered_count"] = int(filtered_count)
        return tuple(cands), tuple(conns), summary

    async def upsert_discovery_connector_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        connector_kind: Any,
        connector_display_name: str,
        remote_scope_locator: str,
        default_artifact_class: Any,
        is_enabled: bool = True,
        principal: AuthenticatedPrincipal,
    ) -> tuple[Any, str]:
        from src.adapters.driving.connectors.external_discovery_connectors import (
            parse_blob_drop_zone_locator,
        )
        from src.core.contexts.catalog_stewardship.ingestion.ingestion_outbox_events import (
            ExternalConnectorKind,
        )
        from src.core.contexts.catalog_stewardship.ingestion.source_ingestion_contracts import (
            SupplyArtifactClass,
        )

        _ = actor_oid
        if principal.tenant_id != tenant_id:
            raise PermissionError("TENANT_ISOLATION_VIOLATION: principal.tenant_id mismatch.")
        kind = (
            connector_kind
            if isinstance(connector_kind, ExternalConnectorKind)
            else ExternalConnectorKind(str(connector_kind).strip().upper())
        )
        locator = str(remote_scope_locator or "").strip()
        if kind is ExternalConnectorKind.AZURE_BLOB_DROP_ZONE_PREFIX:
            norm_container, norm_prefix = parse_blob_drop_zone_locator(
                locator,
                tenant_id=tenant_id,
            )
            locator = f"{norm_container}/{norm_prefix}"
        elif kind is ExternalConnectorKind.SHAREPOINT_GRAPH_SITE_DRIVE:
            if not locator or any(ch in locator for ch in ("{", "}", "<", ">")):
                raise ValueError(
                    "INVALID_SHAREPOINT_SCOPE_LOCATOR: Replace placeholder tokens like "
                    "{site_id} or {drive_id} with your real SharePoint site and drive IDs "
                    "(for example: sites/<site-id>/drives/<drive-id>)."
                )

        raw_cls = (
            default_artifact_class.value
            if isinstance(default_artifact_class, SupplyArtifactClass)
            else str(default_artifact_class or "").strip().upper()
        )
        if not raw_cls or raw_cls == "PDF_BROCHURE_C1":
            raw_cls = SupplyArtifactClass.CATALOG_OR_IOM_PDF.value
        art_cls = SupplyArtifactClass(raw_cls)

        rec = await self._discovery_repo.upsert_connector(
            tenant_id=tenant_id,
            connector_kind=kind,
            connector_display_name=connector_display_name,
            remote_scope_locator=locator,
            default_artifact_class=art_cls,
            is_enabled=is_enabled,
        )
        wal_lsn = await self._read_committed_wal_lsn()
        return rec, wal_lsn

    async def poll_discovery_connectors_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        connector_id: UUID | None = None,
        principal: AuthenticatedPrincipal,
    ) -> tuple[dict[str, Any], str]:
        from src.adapters.driving.connectors.external_discovery_connectors import (
            poll_and_stage_discovery_connectors,
        )

        _ = actor_oid
        if principal.tenant_id != tenant_id:
            raise PermissionError("TENANT_ISOLATION_VIOLATION: principal.tenant_id mismatch.")
        adapters = self._discovery_adapters or {}
        report = await poll_and_stage_discovery_connectors(
            self._discovery_repo,
            adapters,
            tenant_id=tenant_id,
            connector_id_filter=connector_id,
            observed_at_utc=datetime.now(timezone.utc),
        )
        report_dict = report.to_dict()
        report_dict["discovered_count"] = report.observed_count
        wal_lsn = await self._read_committed_wal_lsn()
        return report_dict, wal_lsn

    async def admit_discovered_candidates_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        candidate_ids: tuple[UUID, ...],
        allow_draft_override: bool = False,
        principal: AuthenticatedPrincipal,
    ) -> tuple[tuple[Any, ...], str]:
        from src.adapters.driving.connectors.external_discovery_connectors import (
            admit_discovered_candidates_to_quarantine,
        )

        _ = actor_oid
        if principal.tenant_id != tenant_id:
            raise PermissionError("TENANT_ISOLATION_VIOLATION: principal.tenant_id mismatch.")
        if (
            self._ingestion_repo is None
            or self._blob_vault is None
            or self._discovery_adapters is None
        ):
            raise HTTPException(
                status_code=503,
                detail="Discovery admission runtime ports are not initialized.",
            )

        now_utc = datetime.now(timezone.utc)
        wave_size = 25
        admitted_recs: list[Any] = []
        for idx in range(0, len(candidate_ids), wave_size):
            wave_ids = candidate_ids[idx : idx + wave_size]
            wave_out = await admit_discovered_candidates_to_quarantine(
                discovery_repo=self._discovery_repo,
                adapters_by_kind=self._discovery_adapters,
                intake_repo=self._ingestion_repo,
                quarantine_vault=self._blob_vault,
                principal=principal,
                candidate_ids=wave_ids,
                allow_draft_override=allow_draft_override,
                observed_at_utc=now_utc,
            )
            for cid_s in wave_out.admitted_candidate_ids:
                pair = await self._discovery_repo.get_candidate(
                    tenant_id,
                    candidate_id=UUID(cid_s),
                    observed_at_utc=now_utc,
                )
                if pair is not None:
                    admitted_recs.append(pair[1])
        wal_lsn = await self._read_committed_wal_lsn()
        return tuple(admitted_recs), wal_lsn

    async def dismiss_discovered_candidate_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        candidate_id: UUID,
        dismiss_reason: str,
        principal: AuthenticatedPrincipal,
    ) -> tuple[Any, str]:
        _ = actor_oid
        if principal.tenant_id != tenant_id:
            raise PermissionError("TENANT_ISOLATION_VIOLATION: principal.tenant_id mismatch.")
        rec = await self._discovery_repo.dismiss_candidate(
            tenant_id=tenant_id,
            candidate_id=candidate_id,
            dismissed_by_entra_oid=principal.entra_oid,
            dismiss_reason=dismiss_reason,
        )
        wal_lsn = await self._read_committed_wal_lsn()
        return rec, wal_lsn


class ProposalTemplateStudioDrivingAdapter(ProposalTemplateStudioDrivingPort):
    """Explicit DI driving adapter implementing `ProposalTemplateStudioDrivingPort`."""

    def __init__(
        self,
        *,
        proposal_template_uc: Any,
        blob_vault: CatalogBlobVaultPort,
        probe_pdf_renderer_fn: Callable[[], tuple[bool, str]],
        get_starter_template_bytes_fn: Callable[[TemplateArtifactSlot], bytes],
        render_stationery_preview_bundle_fn: Callable[..., Any],
        rasterize_pdf_page_png_fn: Callable[..., Any],
        preview_container: str = "supply-extraction-cache",
        wal_fence_port: Any | None = None,
        preview_store: StationeryPreviewStorePort | None = None,
        max_concurrent_renders: int = 2,
    ) -> None:
        if proposal_template_uc is None:
            raise RuntimeError("ProposalTemplateUseCase is required.")
        if blob_vault is None:
            raise RuntimeError("Blob vault port is required.")
        if probe_pdf_renderer_fn is None:
            raise RuntimeError("probe_pdf_renderer_fn is required.")
        if get_starter_template_bytes_fn is None:
            raise RuntimeError("get_starter_template_bytes_fn is required.")
        if render_stationery_preview_bundle_fn is None:
            raise RuntimeError("render_stationery_preview_bundle_fn is required.")
        if rasterize_pdf_page_png_fn is None:
            raise RuntimeError("rasterize_pdf_page_png_fn is required.")
        self._proposal_template_uc = proposal_template_uc
        self._blob_vault = blob_vault
        self._probe_pdf_renderer_fn = probe_pdf_renderer_fn
        self._get_starter_template_bytes_fn = get_starter_template_bytes_fn
        self._render_stationery_preview_bundle_fn = render_stationery_preview_bundle_fn
        self._rasterize_pdf_page_png_fn = rasterize_pdf_page_png_fn
        self._preview_container = preview_container
        self._wal_fence_port = wal_fence_port
        self._preview_store = preview_store
        self._preview_manifest_by_id: dict[tuple[UUID, UUID], str] = {}
        self._preview_semaphore = asyncio.Semaphore(max(1, int(max_concurrent_renders)))

    async def _read_committed_wal_lsn(self) -> str:
        if self._wal_fence_port is None:
            raise HTTPException(
                status_code=503,
                detail="Supply WAL fence port is not initialized.",
            )
        return str(await self._wal_fence_port.read_current_committed_wal_lsn())

    async def _enforce_min_wal_lsn(self, min_wal_lsn: str | None) -> None:
        if min_wal_lsn is None:
            return
        parse_canonical_supply_wal_lsn(min_wal_lsn)
        if self._wal_fence_port is not None:
            standby_ok = bool(await self._wal_fence_port.fence_min_wal_lsn(min_wal_lsn))
            if not standby_ok:
                raise HTTPException(
                    status_code=503,
                    detail=f"WAL_LSN_FENCE_UNSATISFIED: standby replica behind '{min_wal_lsn}'.",
                )

    async def get_stationery_studio_overview_async(
        self,
        tenant_id: UUID,
        *,
        market_profile_scope: str = "ALL_MARKETS",
        min_wal_lsn: str | None = None,
    ) -> tuple[Any, tuple[Any, ...], bool, str]:
        await self._enforce_min_wal_lsn(min_wal_lsn)
        scope_enum = MarketProfileScope(str(market_profile_scope))
        pack = await self._proposal_template_uc.get_active_pack_binding(
            tenant_id,
            market_profile_scope=scope_enum,
        )
        assets = await self._proposal_template_uc.list_template_assets(tenant_id)
        wp_ok, wp_detail = await asyncio.to_thread(self._probe_pdf_renderer_fn)
        return pack, tuple(assets), bool(wp_ok), str(wp_detail)

    async def upload_and_sanitize_template_stream_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        filename: str,
        template_slot_role: str,
        market_profile_scope: str,
        auto_bind_active_pack: bool,
        expected_pack_sha256: str | None,
        chunk_iter: AsyncIterator[bytes],
        principal: AuthenticatedPrincipal,
    ) -> tuple[Any, Any, str]:
        _ = actor_oid
        if principal.tenant_id != tenant_id:
            raise PermissionError("TENANT_ISOLATION_VIOLATION: principal.tenant_id mismatch.")
        buf = bytearray()
        async for chunk in chunk_iter:
            buf.extend(chunk)
        raw = bytes(buf)
        scope_enum = MarketProfileScope(str(market_profile_scope))
        slot_enum = TemplateArtifactSlot(template_slot_role)
        asset, pack = await self._proposal_template_uc.upload_and_sanitize_template_asset(
            principal,
            raw_bytes=raw,
            filename=filename,
            template_slot_role=slot_enum,
            market_profile_scope=scope_enum,
            auto_bind_active_pack=auto_bind_active_pack,
            expected_pack_sha256=expected_pack_sha256,
        )
        wal_lsn = await self._read_committed_wal_lsn()
        return asset, pack, wal_lsn

    async def bind_active_template_slot_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        template_slot_role: str,
        template_asset_id: UUID | None,
        market_profile_scope: str = "ALL_MARKETS",
        expected_pack_sha256: str | None = None,
        principal: AuthenticatedPrincipal,
    ) -> tuple[Any, str]:
        _ = actor_oid
        if principal.tenant_id != tenant_id:
            raise PermissionError("TENANT_ISOLATION_VIOLATION: principal.tenant_id mismatch.")
        scope_enum = MarketProfileScope(str(market_profile_scope))
        slot_enum = TemplateArtifactSlot(template_slot_role)
        pack = await self._proposal_template_uc.bind_active_template_pack_slot(
            principal,
            template_slot_role=slot_enum,
            template_asset_id=template_asset_id,
            market_profile_scope=scope_enum,
            expected_pack_sha256=expected_pack_sha256,
        )
        wal_lsn = await self._read_committed_wal_lsn()
        return pack, wal_lsn

    async def download_clean_starter_template_async(
        self,
        tenant_id: UUID,
        *,
        slot_role: str,
    ) -> tuple[bytes, str, str]:
        _ = tenant_id
        slot_enum = TemplateArtifactSlot(slot_role)
        starter_bytes = await asyncio.to_thread(self._get_starter_template_bytes_fn, slot_enum)
        media_type = EXPECTED_MEDIA_TYPE_BY_SLOT[slot_enum]
        ext = EXPECTED_EXTENSION_BY_SLOT[slot_enum]
        return starter_bytes, media_type, f"starter_{slot_enum.value.lower()}{ext}"

    async def render_stationery_preview_bundle_async(
        self,
        tenant_id: UUID,
        actor_oid: str,
        *,
        market_profile_scope: str = "ALL_MARKETS",
        include_isa20_datasheet: bool = True,
        tag_count: int = 12,
        max_pdf_pages: int | None = None,
        min_wal_lsn: str | None = None,
        principal: AuthenticatedPrincipal,
    ) -> tuple[UUID, int, str, str]:
        _ = actor_oid
        if principal.tenant_id != tenant_id:
            raise PermissionError("TENANT_ISOLATION_VIOLATION: principal.tenant_id mismatch.")
        await self._enforce_min_wal_lsn(min_wal_lsn)
        scope_enum = MarketProfileScope(str(market_profile_scope))
        pack = await self._proposal_template_uc.get_active_pack_binding(
            tenant_id,
            market_profile_scope=scope_enum,
        )
        docx_desc = pack.manifest.resolve_slot_for_lens(
            scope_enum, TemplateArtifactSlot.TECH_OFFER_LETTERHEAD_DOCX
        )
        active_docx_tier = (
            docx_desc.tier_kind.value
            if docx_desc is not None
            else TemplateResolutionTier.TIER_2_BUILT_IN_CANONICAL_PACK.value
        )
        custom_docx_bytes: bytes | None = None
        if (
            docx_desc is not None
            and docx_desc.tier_kind is TemplateResolutionTier.TIER_1_STEWARD_UPLOADED_WORM_ASSET
        ):
            custom_docx_bytes = await self._proposal_template_uc.download_template_asset_bytes(
                tenant_id,
                template_slot_role=TemplateArtifactSlot.TECH_OFFER_LETTERHEAD_DOCX,
                asset_sha256=docx_desc.asset_sha256,
            )

        custom_html_str: str | None = None
        if include_isa20_datasheet:
            html_desc = pack.manifest.resolve_slot_for_lens(
                scope_enum, TemplateArtifactSlot.ISA20_DATASHEET_PAGED_HTML
            )
            if (
                html_desc is not None
                and html_desc.tier_kind is TemplateResolutionTier.TIER_1_STEWARD_UPLOADED_WORM_ASSET
            ):
                html_bytes = await self._proposal_template_uc.download_template_asset_bytes(
                    tenant_id,
                    template_slot_role=TemplateArtifactSlot.ISA20_DATASHEET_PAGED_HTML,
                    asset_sha256=html_desc.asset_sha256,
                )
                custom_html_str = html_bytes.decode("utf-8")

        artifact = await self._render_stationery_preview_bundle_fn(
            tag_count=int(tag_count),
            custom_html_str=custom_html_str,
            custom_docx_bytes=custom_docx_bytes,
            max_pdf_pages=max_pdf_pages,
            preview_semaphore=self._preview_semaphore,
            blob_vault=self._blob_vault,
            tenant_id=tenant_id,
            preview_container=self._preview_container,
        )
        pdf_sha = hashlib.sha256(artifact.pdf_bytes).hexdigest()
        docx_sha = hashlib.sha256(artifact.docx_bytes).hexdigest()
        xlsx_sha = hashlib.sha256(artifact.xlsx_bytes).hexdigest()
        page_count = int(artifact.page_count)
        pdf_blob_name = f"{tenant_id}/stationery_preview/{pdf_sha}.pdf"
        docx_blob_name = f"{tenant_id}/stationery_preview/{docx_sha}.docx"
        xlsx_blob_name = f"{tenant_id}/stationery_preview/{xlsx_sha}.xlsx"
        meta = {
            "tenant_id": str(tenant_id),
            "page_count": page_count,
            "zero_truncation_verified": bool(artifact.zero_truncation_verified),
            "active_docx_tier": active_docx_tier,
            "renderer_engine": str(artifact.renderer_engine),
            "blobs": {
                "pdf": pdf_blob_name,
                "docx": docx_blob_name,
                "xlsx": xlsx_blob_name,
            },
        }
        meta_bytes = json.dumps(meta, separators=(",", ":"), sort_keys=True).encode("utf-8")
        meta_sha = hashlib.sha256(meta_bytes).hexdigest()
        preview_id = UUID(meta_sha[:32])
        etag = f'W/"preview-{preview_id}-{pdf_sha[:12]}"'
        manifest_blob_name = f"{tenant_id}/stationery_preview/{meta_sha}/manifest.json"
        await self._blob_vault.put_claim_check_blob(
            container_name=self._preview_container,
            content_bytes=meta_bytes,
            content_type="application/json",
            blob_name_override=manifest_blob_name,
            tenant_id=tenant_id,
        )
        pack_sha_raw = str(pack.pack_sha256 or "").strip().lower()
        pack_sha = (
            pack_sha_raw
            if (len(pack_sha_raw) == 64 and all(c in "0123456789abcdef" for c in pack_sha_raw))
            else meta_sha
        )
        self._preview_manifest_by_id[(tenant_id, preview_id)] = manifest_blob_name
        if self._preview_store is not None:
            await self._preview_store.save_stationery_preview_async(
                record=StationeryPreviewRecord(
                    preview_id=preview_id,
                    tenant_id=tenant_id,
                    market_profile_scope=scope_enum.value,
                    pack_sha256=pack_sha,
                    manifest_blob_name=manifest_blob_name,
                    pdf_blob_name=pdf_blob_name,
                    docx_blob_name=docx_blob_name,
                    xlsx_blob_name=xlsx_blob_name,
                    page_count=page_count,
                    weak_etag=etag,
                    created_at_utc=datetime.now(timezone.utc),
                )
            )
        wal_lsn = await self._read_committed_wal_lsn()
        return preview_id, page_count, etag, wal_lsn

    async def _load_preview_manifest(
        self,
        tenant_id: UUID,
        *,
        preview_id: UUID,
    ) -> dict[str, Any]:
        blob_name = self._preview_manifest_by_id.get(
            (tenant_id, preview_id),
            f"{tenant_id}/stationery_preview/{preview_id}/manifest.json",
        )
        if self._preview_store is not None:
            stored = await self._preview_store.get_stationery_preview_ro_async(
                tenant_id=tenant_id,
                preview_id=preview_id,
            )
            if stored is None:
                raise LookupError(f"Preview bundle '{preview_id}' not found.")
            blob_name = stored.manifest_blob_name
        try:
            raw_meta = await self._blob_vault.get_claim_check_bytes(
                container_name=self._preview_container,
                blob_name=blob_name,
                tenant_id=tenant_id,
            )
        except (KeyError, FileNotFoundError) as exc:
            raise LookupError(f"Preview bundle '{preview_id}' not found.") from exc
        parsed = json.loads(raw_meta.decode("utf-8"))
        if str(parsed.get("tenant_id") or "") != str(tenant_id):
            raise LookupError(f"Preview bundle '{preview_id}' not found.")
        return parsed

    async def get_preview_render_summary_async(
        self,
        tenant_id: UUID,
        *,
        preview_id: UUID,
    ) -> dict[str, Any]:
        return await self._load_preview_manifest(tenant_id, preview_id=preview_id)

    async def get_preview_pdf_page_png_async(
        self,
        tenant_id: UUID,
        *,
        preview_id: UUID,
        page_number: int,
        if_none_match_tokens: Sequence[str] | frozenset[str] = frozenset(),
        min_wal_lsn: str | None = None,
    ) -> tuple[bytes | None, str, bool]:
        await self._enforce_min_wal_lsn(min_wal_lsn)
        meta = await self._load_preview_manifest(tenant_id, preview_id=preview_id)
        total_pages = int(meta["page_count"])
        if page_number < 1 or page_number > total_pages:
            raise LookupError(
                f"Preview page {page_number} out of range (1..{total_pages})."
            )
        page_etag = f'W/"preview-{preview_id}-p{page_number}"'
        norm_etag = normalize_supply_etag_if_none_match_tokens(page_etag)
        if if_none_match_tokens and (
            "*" in if_none_match_tokens
            or any(tok in if_none_match_tokens for tok in norm_etag)
        ):
            return None, page_etag, True
        pdf_blob = str(meta["blobs"]["pdf"])
        try:
            pdf_bytes = await self._blob_vault.get_claim_check_bytes(
                container_name=self._preview_container,
                blob_name=pdf_blob,
                tenant_id=tenant_id,
            )
        except (KeyError, FileNotFoundError) as exc:
            raise LookupError(f"Preview PDF for '{preview_id}' not found.") from exc
        png_bytes = await self._rasterize_pdf_page_png_fn(
            pdf_bytes, page_num_1based=page_number
        )
        return png_bytes, page_etag, False

    async def download_preview_rendered_artifact_async(
        self,
        tenant_id: UUID,
        *,
        preview_id: UUID,
        artifact_format: str,
        min_wal_lsn: str | None = None,
    ) -> tuple[bytes, str, str]:
        await self._enforce_min_wal_lsn(min_wal_lsn)
        fmt = artifact_format.strip().lower()
        if fmt not in ("pdf", "docx", "xlsx"):
            raise ValueError(f"Unsupported preview format '{artifact_format}'.")
        meta = await self._load_preview_manifest(tenant_id, preview_id=preview_id)
        blob_name = str(meta["blobs"][fmt])
        try:
            data = await self._blob_vault.get_claim_check_bytes(
                container_name=self._preview_container,
                blob_name=blob_name,
                tenant_id=tenant_id,
            )
        except (KeyError, FileNotFoundError) as exc:
            raise LookupError(
                f"Preview {fmt.upper()} artifact for '{preview_id}' not found."
            ) from exc
        media_map = {
            "pdf": "application/pdf",
            "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        }
        return data, media_map[fmt], f"stationery-preview-{preview_id}.{fmt}"



__all__ = [
    "CatalogCompilerExplorerDrivingAdapter",
    "CatalogIngestionDrivingAdapter",
    "CohortDiscoveryDrivingAdapter",
    "ProposalTemplateStudioDrivingAdapter",
]
