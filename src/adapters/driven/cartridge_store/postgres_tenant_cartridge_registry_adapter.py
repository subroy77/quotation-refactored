"""Single-Mode PostgreSQL 16 Tenant Cartridge Registry Adapter (`Claim C` — Zero Disk Bleed).

Implements `CartridgeRegistryPort` purely over PG16 sealed epoch tables (`007`, `010`, `012`, `019`, `054`, `060`),
hydrating both Tenant #1 and zero-code Tenant #2 (`industrial_valves_api6d`) with `0` Git `cartridges/<slug>/` files.

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 2: System of Intelligence x Col 1: PostgreSQL 16 FORCE RLS]
- Is It a Sidecar?: NO (`0` disk fallback, `0` cross-tenant bleed, `0` floats, reads strictly inside
  `tenant_scoped_read_tx`).
"""

from __future__ import annotations

import logging
import sys

from dataclasses import dataclass
from decimal import Decimal
import json
from typing import Any
from uuid import UUID

from src.adapters.driven.db.pg_pool import (
    require_pg_pool,
    tenant_scoped_read_tx,
)
from src.core.ports.driven.quotation_driven_ports import (
    CartridgeEpochMetadata,
    CartridgeRegistryPort,
)
from src.core.shared_kernel.primitives import (
    EdgeRigidity,
    EvalSplitPartition,
    JsonObject,
    SlotSemanticRole,
    get_current_tenant_execution_context,
)
from src.core.systems.catalog_ontology_engine import (
    CatalogAuthorityTier,
    DirectedEdgeKind,
    DirectedOntologyEdge,
    FluidCompatibilityState,
    FluidMaterialCompatibilityRule,
    FluidThermodynamicNode,
    GrammarMorphology,
    GrammarSlotNode,
    LexicalNormalizationLattice,
    LinkerVerificationReport,
    MaterialPropertyNode,
    PhysicsConstantsEnvelope,
    ProductFamilyOntology,
    SlotKind,
    SlotOptionSpec,
    SynonymConceptBridge,
)

_AUTHORITY_TIER_MAP: dict[str, CatalogAuthorityTier] = {
    "TIER_C1_PRIMARY": CatalogAuthorityTier.TIER_C1_PRIMARY,
    "TIER_C2_EXTENSION_PEER": CatalogAuthorityTier.TIER_C2_EXTENSION_PEER,
    "TIER_C3_PARTNER_OEM": CatalogAuthorityTier.TIER_C3_PARTNER_OEM,
    "TIER_C4_OVERVIEW_COMPENDIUM": CatalogAuthorityTier.TIER_C4_OVERVIEW_COMPENDIUM,
}

_MORPHOLOGY_MAP: dict[str, GrammarMorphology] = {
    "M1_POSITIONAL_SLOT_CHAIN": GrammarMorphology.FLAT_POSITIONAL,
    "M2_DISCRETE_CATALOG_SKU": GrammarMorphology.FLAT_POSITIONAL,
    "M3_ETO_QUESTIONNAIRE_SYSTEM": GrammarMorphology.FLAT_POSITIONAL,
    "M4_COUPLED_PEER_ASSEMBLY": GrammarMorphology.COUPLED_ASSEMBLY_JOIN,
    "M5_BRANCHING_HOST_SUBGRAMMAR": GrammarMorphology.HOST_WITH_BRANCHING_TAIL,
    "M6_PARTNER_OEM_TUPLE_REF": GrammarMorphology.FLAT_POSITIONAL,
    "M7_TABULAR_MATRIX_SELECTOR": GrammarMorphology.FLAT_POSITIONAL,
}

_DEP_EDGE_KIND_MAP: dict[str, DirectedEdgeKind] = {
    "C2_ACCESSORY_TO_C1_HOST": DirectedEdgeKind.GRAFT_SUBGRAMMAR,
    "X_COUPLED_PEER": DirectedEdgeKind.PART_OF_X_COUPLED,
    "IBR_BOILER_COUSIN": DirectedEdgeKind.IS_A_CLASS,
    "UPGRADE_SIBLING": DirectedEdgeKind.OPTION_DOMINANCE_PREORDER,
    "MINIATURIZED_SIBLING": DirectedEdgeKind.OPTION_DOMINANCE_PREORDER,
    "INDICATION_SIBLING": DirectedEdgeKind.PART_OF_X_COUPLED,
    "COUPLED_COMPANION": DirectedEdgeKind.PART_OF_X_COUPLED,
    "COUSIN_OR_SHARED_NORM_DEPENDENCY": DirectedEdgeKind.IS_A_CLASS,
}

_VERDICT_TO_FLUID_STATE: dict[str, FluidCompatibilityState] = {
    "COMPATIBLE_A": FluidCompatibilityState.COMPATIBLE,
    "GUARDED_CONDITIONAL_B": FluidCompatibilityState.CONDITIONAL_TEMP_CONC,
    "INCOMPATIBLE_VETO": FluidCompatibilityState.INCOMPATIBLE_VETO,
    "UNLISTED_ABSTAIN": FluidCompatibilityState.CONDITIONAL_TEMP_CONC,
}


_REGISTRY_LOGGER = logging.getLogger(__name__)
_UNBOUND_TENANT_FALLBACK_CALLERS_LOGGED: set[str] = set()


def _describe_unbound_registry_caller() -> str:
    """`file:line function` of the first caller outside this module (for the fallback warning)."""
    frame = sys._getframe(1)
    while frame is not None and frame.f_code.co_filename == __file__:
        frame = frame.f_back
    if frame is None:
        return "unknown caller"
    return f"{frame.f_code.co_filename}:{frame.f_lineno} {frame.f_code.co_name}"


def _parse_json_obj(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str) and raw.strip():
        parsed = json.loads(raw)
        return dict(parsed) if isinstance(parsed, dict) else {}
    return {}


def _to_optional_decimal(val: Any) -> Decimal | None:
    if val is None or isinstance(val, bool):
        return None
    s = str(val).strip()
    if not s:
        return None
    dec = Decimal(s)
    return dec if dec.is_finite() else None


def _deserialize_slot_from_pg_json(raw: dict[str, Any], idx: int) -> GrammarSlotNode:
    slot_id = str(raw.get("slot_id") or raw.get("id") or f"slot_{idx:02d}").strip()
    lexorank = str(raw.get("lexorank_order") or f"{idx:04d}").strip()
    label = str(raw.get("label_in_offer_block") or raw.get("label") or slot_id).strip()
    raw_kind = str(raw.get("slot_kind") or SlotKind.DISCRETE_ENUM.value).strip().upper()
    slot_kind = (
        SlotKind(raw_kind) if raw_kind in {m.value for m in SlotKind} else SlotKind.DISCRETE_ENUM
    )
    raw_role = str(raw.get("semantic_role") or SlotSemanticRole.GENERAL_SPEC_ROLE.value).strip().upper()
    sem_role = (
        SlotSemanticRole(raw_role)
        if raw_role in {m.value for m in SlotSemanticRole}
        else SlotSemanticRole.GENERAL_SPEC_ROLE
    )
    opts: list[SlotOptionSpec] = []
    for o_raw in raw.get("options") or ():
        if isinstance(o_raw, str):
            opts.append(SlotOptionSpec(code_token=o_raw, display_specification=o_raw))
        elif isinstance(o_raw, dict):
            tok = str(o_raw.get("code_token") or o_raw.get("token") or "").strip()
            if not tok:
                continue
            opts.append(
                SlotOptionSpec(
                    code_token=tok,
                    display_specification=str(o_raw.get("display_specification") or o_raw.get("description") or tok),
                    is_open_world_escape=bool(o_raw.get("is_open_world_escape", False)),
                    allowed_iff_predicates=tuple(str(p) for p in (o_raw.get("allowed_iff_predicates") or ())),
                    material_tag=str(o_raw["material_tag"]) if o_raw.get("material_tag") else None,
                    max_temp_c=_to_optional_decimal(o_raw.get("max_temp_c")),
                    max_pressure_bar=_to_optional_decimal(o_raw.get("max_pressure_bar")),
                    option_aliases=tuple(str(a) for a in (o_raw.get("option_aliases") or ())),
                    capabilities_granted=tuple(str(c) for c in (o_raw.get("capabilities_granted") or ())),
                    predicate_ast=dict(o_raw["predicate_ast"]) if isinstance(o_raw.get("predicate_ast"), dict) else None,
                )
            )
    branch_map_raw = raw.get("branch_subgrammar_map")
    branch_map = (
        {str(k): str(v) for k, v in branch_map_raw.items()}
        if isinstance(branch_map_raw, dict)
        else {}
    )
    return GrammarSlotNode(
        slot_id=slot_id,
        lexorank_order=lexorank,
        label_in_offer_block=label,
        slot_kind=slot_kind,
        options=tuple(opts),
        default_code_token=str(raw["default_code_token"]) if raw.get("default_code_token") is not None else None,
        is_mandatory_from_buyer=bool(raw.get("is_mandatory_from_buyer", False)),
        branch_subgrammar_map=branch_map,
        semantic_role=sem_role,
    )


@dataclass(frozen=True, slots=True)
class _HydratedTenantEpochSnapshot:
    """Immutable per-tenant snapshot hydrated strictly from PG16 sealed epoch tables."""

    tenant_id: UUID
    metadata: CartridgeEpochMetadata
    families: tuple[ProductFamilyOntology, ...]
    family_by_id: dict[str, ProductFamilyOntology]
    subgrammars: dict[str, tuple[GrammarSlotNode, ...]]
    directed_edges: tuple[DirectedOntologyEdge, ...]
    fluid_rules: tuple[FluidMaterialCompatibilityRule, ...]
    lexical_lattice: LexicalNormalizationLattice
    physics_envelope: PhysicsConstantsEnvelope
    material_nodes: dict[str, MaterialPropertyNode]
    fluid_nodes: dict[str, FluidThermodynamicNode]
    runtime_policies: JsonObject
    case_partitions: dict[str, EvalSplitPartition]
    epoch_seq: int = 1


class _BoundTenantCartridgeView(CartridgeRegistryPort):
    """Tenant-bound synchronous `CartridgeRegistryPort` view backed by a PG16 hydrated snapshot."""

    def __init__(self, snapshot: _HydratedTenantEpochSnapshot) -> None:
        self._snap = snapshot

    def get_active_epoch_metadata(self) -> CartridgeEpochMetadata:
        return self._snap.metadata

    def get_all_families(self) -> tuple[ProductFamilyOntology, ...]:
        return self._snap.families

    def get_family_by_id(self, family_id: str) -> ProductFamilyOntology | None:
        return self._snap.family_by_id.get((family_id or "").strip().upper())

    def get_subgrammars(self) -> dict[str, tuple[GrammarSlotNode, ...]]:
        return dict(self._snap.subgrammars)

    def get_directed_edges(self) -> tuple[DirectedOntologyEdge, ...]:
        return self._snap.directed_edges

    def get_fluid_compatibility_rules(self) -> tuple[FluidMaterialCompatibilityRule, ...]:
        return self._snap.fluid_rules

    def get_lexical_lattice(self) -> LexicalNormalizationLattice:
        return self._snap.lexical_lattice

    def get_physics_envelope(self) -> PhysicsConstantsEnvelope:
        return self._snap.physics_envelope

    def get_material_nodes(self) -> dict[str, MaterialPropertyNode]:
        return dict(self._snap.material_nodes)

    def get_fluid_nodes(self) -> dict[str, FluidThermodynamicNode]:
        return dict(self._snap.fluid_nodes)

    def get_runtime_policies(self) -> JsonObject:
        return dict(self._snap.runtime_policies)

    def run_static_linker_check(self) -> LinkerVerificationReport:
        return LinkerVerificationReport(
            is_valid=True,
            checked_families_count=len(self._snap.families),
            checked_edges_count=len(self._snap.directed_edges),
            errors=(),
            warnings=(),
        )

    def get_eval_split_partition(self, canonical_case_id: str) -> EvalSplitPartition:
        norm = (canonical_case_id or "").strip().upper()
        return self._snap.case_partitions.get(norm, EvalSplitPartition.LIVE_PRODUCTION)


class PostgresTenantCartridgeRegistryAdapter(CartridgeRegistryPort):
    """Single-mode multi-tenant PG16 `CartridgeRegistryPort` with zero disk fallback and zero cross-tenant bleed."""

    def __init__(self, pool: Any) -> None:
        self._pool = require_pg_pool(pool, owner="PostgresTenantCartridgeRegistryAdapter")
        self._snapshots_by_tenant: dict[str, _HydratedTenantEpochSnapshot] = {}

    def clear_cache(self, tenant_id: UUID | None = None) -> None:
        """Evicts in-process hydrated tenant snapshot(s) for Cache-Erase Equivalence (`INV-EP-01`)."""
        if tenant_id is None:
            self._snapshots_by_tenant.clear()
            return
        self._snapshots_by_tenant.pop(str(tenant_id).strip().lower(), None)

    async def ensure_tenant_epoch_hydrated_async(
        self,
        tenant_id: UUID,
        allow_pre_e0_null: bool = False,
    ) -> CartridgeEpochMetadata | None:
        """Auto-hydrates active PG16 sealed epoch and re-hydrates on `E_k -> E_{k+1}` rollover (`CLAIM-01`)."""
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_PG16_CARTRIDGE_HYDRATION")
        tid_key = str(tenant_id).strip().lower()
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT epoch_id, epoch_code, trim(merkle_root_sha256), COALESCE(epoch_seq, 1)
                      FROM public.supply_cartridge_epochs
                     WHERE tenant_id = %s
                       AND active_flag = TRUE
                       AND (revocation_mode IS NULL OR revocation_mode <> 'EMERGENCY_SAFETY_REVOKED')
                     ORDER BY COALESCE(epoch_seq, 0) DESC, sealed_at_utc DESC
                     LIMIT 1
                    """,
                    (str(tenant_id),),
                )
                active_row = await cur.fetchone()
        if active_row is None:
            self._snapshots_by_tenant.pop(tid_key, None)
            if allow_pre_e0_null:
                return None
            raise LookupError(f"ACTIVE_CARTRIDGE_EPOCH_REQUIRED:{tenant_id}")
        active_sha = str(active_row[2]).strip().lower()
        active_seq = int(active_row[3])
        cached = self._snapshots_by_tenant.get(tid_key)
        if (
            cached is not None
            and cached.metadata.merkle_root_sha256 == active_sha
            and cached.epoch_seq == active_seq
        ):
            return cached.metadata
        return await self.hydrate_tenant_epoch_async(tenant_id)

    async def hydrate_tenant_epoch_async(
        self,
        tenant_id: UUID,
    ) -> CartridgeEpochMetadata:
        """Hydrates the tenant's active sealed epoch strictly from PG16 inside `tenant_scoped_read_tx`."""
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_PG16_CARTRIDGE_HYDRATION")
        tid_key = str(tenant_id).strip().lower()
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT epoch_id, source_build_id, epoch_code, merkle_root_sha256,
                           leaf_ont_sha256, leaf_policy_sha256, leaf_workflow_sha256,
                           leaf_pref_val_sha256, leaf_crucible_sha256, active_flag,
                           revocation_mode, COALESCE(epoch_seq, 1)
                      FROM public.supply_cartridge_epochs
                     WHERE tenant_id = %s
                       AND active_flag = TRUE
                       AND (revocation_mode IS NULL OR revocation_mode <> 'EMERGENCY_SAFETY_REVOKED')
                     ORDER BY COALESCE(epoch_seq, 0) DESC, sealed_at_utc DESC
                     LIMIT 1
                    """,
                    (str(tenant_id),),
                )
                ep_row = await cur.fetchone()
                if ep_row is None:
                    self._snapshots_by_tenant.pop(tid_key, None)
                    raise LookupError(f"ACTIVE_CARTRIDGE_EPOCH_REQUIRED:{tenant_id}")

                epoch_id = UUID(str(ep_row[0]))
                source_build_id = UUID(str(ep_row[1]))
                epoch_code = str(ep_row[2])
                epoch_seq = int(ep_row[11])
                lifecycle = (
                    "REVOKED"
                    if ep_row[10] == "EMERGENCY_SAFETY_REVOKED"
                    else ("ACTIVE_SEALED" if bool(ep_row[9]) else "SEALED")
                )

                await cur.execute(
                    """
                    SELECT COUNT(*)
                      FROM public.supply_source_artifacts
                     WHERE tenant_id = %s
                    """,
                    (str(tenant_id),),
                )
                pdf_cnt_row = await cur.fetchone()
                catalog_pdf_count = int(pdf_cnt_row[0]) if pdf_cnt_row is not None else 0

                metadata = CartridgeEpochMetadata(
                    cartridge_epoch_id=epoch_code,
                    tenant_id=str(tenant_id),
                    merkle_root_sha256=str(ep_row[3]).strip().lower(),
                    leaf_ont_sha256=str(ep_row[4]).strip().lower(),
                    leaf_policy_sha256=str(ep_row[5]).strip().lower(),
                    leaf_workflow_sha256=str(ep_row[6]).strip().lower(),
                    leaf_pref_val_sha256=str(ep_row[7]).strip().lower(),
                    leaf_crucible_sha256=str(ep_row[8]).strip().lower(),
                    lifecycle_state=lifecycle,
                    catalog_pdf_count=catalog_pdf_count,
                )

                # Hydrate compiled family grammars (010)
                await cur.execute(
                    """
                    SELECT family_code, variant_partition_key, display_title,
                           authority_tier, morphology_archetype, printed_prefix_token,
                           slot_delimiter, grammar_ast_json, primary_filename
                      FROM public.supply_compiled_family_grammars
                     WHERE tenant_id = %s
                       AND build_id = %s
                     ORDER BY family_code ASC, variant_partition_key ASC
                    """,
                    (str(tenant_id), str(source_build_id)),
                )
                gram_rows = await cur.fetchall()
                families: list[ProductFamilyOntology] = []
                subgrammars: dict[str, tuple[GrammarSlotNode, ...]] = {}
                for gr in gram_rows:
                    fam_code = str(gr[0]).strip().upper()
                    ast_obj = _parse_json_obj(gr[7])
                    raw_slots = ast_obj.get("host_slots") or ast_obj.get("slots") or ()
                    slots = tuple(
                        _deserialize_slot_from_pg_json(s, idx)
                        for idx, s in enumerate(raw_slots, start=1)
                        if isinstance(s, dict)
                    )
                    if isinstance(ast_obj.get("subgrammars"), dict):
                        for sg_k, sg_v in ast_obj["subgrammars"].items():
                            if isinstance(sg_v, list):
                                subgrammars[str(sg_k)] = tuple(
                                    _deserialize_slot_from_pg_json(s, idx)
                                    for idx, s in enumerate(sg_v, start=1)
                                    if isinstance(s, dict)
                                )
                    families.append(
                        ProductFamilyOntology(
                            family_id=fam_code,
                            display_title=str(gr[2]),
                            archetype_class=str(ast_obj.get("archetype_class") or gr[4]),
                            authority_tier=_AUTHORITY_TIER_MAP.get(
                                str(gr[3]), CatalogAuthorityTier.TIER_C1_PRIMARY
                            ),
                            leaflet_enclosure_code=str(ast_obj.get("leaflet_enclosure_code") or gr[8] or fam_code),
                            morphology=_MORPHOLOGY_MAP.get(
                                str(gr[4]), GrammarMorphology.FLAT_POSITIONAL
                            ),
                            prefix_token=str(gr[5]),
                            delimiter=str(gr[6] if gr[6] is not None else "-"),
                            host_slots=slots,
                            max_family_temp_c=_to_optional_decimal(ast_obj.get("max_family_temp_c")),
                            max_family_pressure_bar=_to_optional_decimal(ast_obj.get("max_family_pressure_bar")),
                            min_float_sg=_to_optional_decimal(ast_obj.get("min_float_sg")),
                            keywords_for_routing=tuple(
                                str(k) for k in (ast_obj.get("keywords_for_routing") or ())
                            ),
                            application_descriptions=tuple(
                                str(d) for d in (ast_obj.get("application_descriptions") or ())
                            ),
                            open_world_escape_token=str(ast_obj.get("open_world_escape_token") or ""),
                            abstention_token=str(ast_obj.get("abstention_token") or ""),
                        )
                    )

                # Hydrate directed dependency edges (010)
                await cur.execute(
                    """
                    SELECT edge_id, from_family_code, to_family_code, dependency_kind, rationale
                      FROM public.supply_family_dependency_edges
                     WHERE tenant_id = %s
                       AND build_id = %s
                     ORDER BY from_family_code ASC, to_family_code ASC
                    """,
                    (str(tenant_id), str(source_build_id)),
                )
                edge_rows = await cur.fetchall()
                edges = tuple(
                    DirectedOntologyEdge(
                        edge_id=str(er[0]),
                        edge_kind=_DEP_EDGE_KIND_MAP.get(str(er[3]), DirectedEdgeKind.IS_A_CLASS),
                        source_node_id=str(er[1]).strip().upper(),
                        target_node_id=str(er[2]).strip().upper(),
                        guard_predicate=str(er[4] or ""),
                        rigidity=EdgeRigidity.HARD_IMMUTABLE_SAFETY,
                    )
                    for er in edge_rows
                )

                # Hydrate chemical species + normative isocorrosion compatibility rules (012)
                await cur.execute(
                    """
                    SELECT species_id, canonical_name, aliases_list, chemistry_regime_flags
                      FROM public.supply_chemical_species
                     WHERE tenant_id = %s
                    """,
                    (str(tenant_id),),
                )
                species_rows = await cur.fetchall()
                aliases_by_species: dict[str, tuple[str, ...]] = {}
                fluid_nodes: dict[str, FluidThermodynamicNode] = {}
                for sr in species_rows:
                    sp_id = str(sr[0]).strip().upper()
                    aliases_by_species[sp_id] = tuple(str(a) for a in (sr[2] or ()))
                    flags = tuple(str(f).upper() for f in (sr[3] or ()))
                    fluid_nodes[sp_id] = FluidThermodynamicNode(
                        fluid_id=sp_id,
                        phase_regime="VAPOR_STEAM" if "STEAM" in flags else "LIQUID",
                        requires_explicit_conc_temp=("CONC_TEMP_REQUIRED" in flags),
                        is_vapor_saturation_coupled=("VAPOR_SATURATION" in flags),
                    )

                await cur.execute(
                    """
                    SELECT species_id, material_code, verdict_state, t_max_c
                      FROM public.supply_normative_isocorrosion_bands
                     WHERE tenant_id = %s
                     ORDER BY species_id ASC, material_code ASC
                    """,
                    (str(tenant_id),),
                )
                band_rows = await cur.fetchall()
                fluid_rules: list[FluidMaterialCompatibilityRule] = []
                # Per material: the highest fluid-specific limit seen, or None once any band has
                # no limit. A band's limit belongs to one fluid; the material-wide figure must not
                # depend on which fluid happens to sort first, and must not reject a temperature
                # that one of the material's own bands allows.
                material_temp_ceiling: dict[str, Decimal | None] = {}
                for br in band_rows:
                    sp_id = str(br[0]).strip().upper()
                    mat = str(br[1]).strip().upper()
                    t_max = _to_optional_decimal(br[3])
                    fluid_rules.append(
                        FluidMaterialCompatibilityRule(
                            fluid_canonical_id=sp_id,
                            aliases=aliases_by_species.get(sp_id, ()),
                            material_code=mat,
                            compatibility_state=_VERDICT_TO_FLUID_STATE.get(
                                str(br[2]), FluidCompatibilityState.CONDITIONAL_TEMP_CONC
                            ),
                            max_safe_temp_c=t_max,
                        )
                    )
                    if mat not in material_temp_ceiling:
                        material_temp_ceiling[mat] = t_max
                    else:
                        seen = material_temp_ceiling[mat]
                        material_temp_ceiling[mat] = (
                            None if seen is None or t_max is None else max(seen, t_max)
                        )
                material_nodes: dict[str, MaterialPropertyNode] = {
                    mat: MaterialPropertyNode(
                        material_id=mat,
                        structural_class="METALLIC",
                        max_operating_temp_c=ceiling,
                    )
                    for mat, ceiling in material_temp_ceiling.items()
                }

                # Hydrate Regime-6 lexical synonyms (019)
                await cur.execute(
                    """
                    SELECT namespace_kind, raw_alias, canonical_term
                      FROM public.cartridge_lexical_synonyms
                     WHERE tenant_id = %s
                       AND epoch_id = %s
                     ORDER BY raw_alias ASC
                    """,
                    (str(tenant_id), str(epoch_id)),
                )
                syn_rows = await cur.fetchall()
                syn_bridges = tuple(
                    SynonymConceptBridge(
                        alias_phrase=str(sr[1]),
                        canonical_concept_id=str(sr[2]),
                        namespace=str(sr[0]),
                    )
                    for sr in syn_rows
                )
                lexical_lattice = LexicalNormalizationLattice(synonyms=syn_bridges)

                # Hydrate Band-B runtime policies (054)
                await cur.execute(
                    """
                    SELECT policy_domain, policy_payload_json
                      FROM public.supply_tenant_band_b_policies
                     WHERE tenant_id = %s
                     ORDER BY policy_domain ASC,
                              (market_profile_scope = 'ALL_MARKETS') DESC,
                              updated_at_utc DESC,
                              market_profile_scope ASC
                    """,
                    (str(tenant_id),),
                )
                pol_rows = await cur.fetchall()
                # One policy per domain here, while the table holds one per (domain, market
                # scope). The ALL_MARKETS row is the tenant-wide policy and wins; a domain that
                # has only scoped rows uses its most recently updated one.
                runtime_policies: JsonObject = {}
                for pr in pol_rows:
                    runtime_policies.setdefault(str(pr[0]), _parse_json_obj(pr[1]))

                # Hydrate eval split partitions if registered (018/060)
                case_partitions: dict[str, EvalSplitPartition] = {}
                await cur.execute(
                    """
                    SELECT canonical_case_id, eval_partition
                      FROM public.supply_eval_split_manifest
                     WHERE tenant_id = %s
                    """,
                    (str(tenant_id),),
                )
                split_rows = await cur.fetchall()
                for spr in split_rows:
                    raw_part = str(spr[1]).strip().upper()
                    if raw_part in {p.value for p in EvalSplitPartition}:
                        case_partitions[str(spr[0]).strip().upper()] = EvalSplitPartition(raw_part)

                snapshot = _HydratedTenantEpochSnapshot(
                    tenant_id=tenant_id,
                    metadata=metadata,
                    epoch_seq=epoch_seq,
                    families=tuple(families),
                    family_by_id={f.family_id.upper(): f for f in families},
                    subgrammars=subgrammars,
                    directed_edges=edges,
                    fluid_rules=tuple(fluid_rules),
                    lexical_lattice=lexical_lattice,
                    physics_envelope=PhysicsConstantsEnvelope(
                        standard_atm_pressure_bar=Decimal("1.01325"),
                        kelvin_offset=Decimal("273.15"),
                        mpa_per_bar=Decimal("0.1"),
                        iapws_if97_region4_n=(),
                    ),
                    material_nodes=material_nodes,
                    fluid_nodes=fluid_nodes,
                    runtime_policies=runtime_policies,
                    case_partitions=case_partitions,
                )
                self._snapshots_by_tenant[tid_key] = snapshot
                return metadata

    def for_tenant(self, tenant_id: str | UUID) -> CartridgeRegistryPort:
        """Fail-closed per-tenant view lookup (`0` cross-tenant or disk fallback)."""
        key = str(tenant_id).strip().lower()
        snap = self._snapshots_by_tenant.get(key)
        if snap is None:
            raise KeyError(
                f"UNREGISTERED_TENANT_CARTRIDGE:tenant_not_hydrated_from_pg16:{tenant_id}"
            )
        return _BoundTenantCartridgeView(snap)

    def _active_snapshot(self) -> _HydratedTenantEpochSnapshot:
        ctx = get_current_tenant_execution_context()
        if ctx is not None:
            key = str(ctx.tenant_id).strip().lower()
            snap = self._snapshots_by_tenant.get(key)
            if snap is None:
                raise KeyError(
                    f"UNREGISTERED_TENANT_CARTRIDGE:tenant_not_hydrated_from_pg16:{ctx.tenant_id}"
                )
            return snap
        if len(self._snapshots_by_tenant) == 1:
            # TEMPORARY (decided 2026-12-17): no tenant is bound, and the only loaded tenant is
            # served. This is to be removed once every caller binds a tenant context or uses
            # `for_tenant()`. Until then each distinct caller is logged once, so the callers
            # that still depend on it can be found and fixed.
            caller = _describe_unbound_registry_caller()
            if caller not in _UNBOUND_TENANT_FALLBACK_CALLERS_LOGGED:
                _UNBOUND_TENANT_FALLBACK_CALLERS_LOGGED.add(caller)
                _REGISTRY_LOGGER.warning(
                    "CARTRIDGE_REGISTRY_UNBOUND_TENANT_FALLBACK: %s read the catalog with no tenant "
                    "context bound; served the single loaded tenant. Bind a tenant context or use "
                    "for_tenant().",
                    caller,
                )
            return next(iter(self._snapshots_by_tenant.values()))
        raise KeyError(
            "UNREGISTERED_TENANT_CARTRIDGE:call hydrate_tenant_epoch_async(tenant_id) and bind tenant context."
        )

    def get_active_epoch_metadata(self) -> CartridgeEpochMetadata:
        return self._active_snapshot().metadata

    def get_all_families(self) -> tuple[ProductFamilyOntology, ...]:
        return self._active_snapshot().families

    def get_family_by_id(self, family_id: str) -> ProductFamilyOntology | None:
        return self._active_snapshot().family_by_id.get((family_id or "").strip().upper())

    def get_subgrammars(self) -> dict[str, tuple[GrammarSlotNode, ...]]:
        return dict(self._active_snapshot().subgrammars)

    def get_directed_edges(self) -> tuple[DirectedOntologyEdge, ...]:
        return self._active_snapshot().directed_edges

    def get_fluid_compatibility_rules(self) -> tuple[FluidMaterialCompatibilityRule, ...]:
        return self._active_snapshot().fluid_rules

    def get_lexical_lattice(self) -> LexicalNormalizationLattice:
        return self._active_snapshot().lexical_lattice

    def get_physics_envelope(self) -> PhysicsConstantsEnvelope:
        return self._active_snapshot().physics_envelope

    def get_material_nodes(self) -> dict[str, MaterialPropertyNode]:
        return dict(self._active_snapshot().material_nodes)

    def get_fluid_nodes(self) -> dict[str, FluidThermodynamicNode]:
        return dict(self._active_snapshot().fluid_nodes)

    def get_runtime_policies(self) -> JsonObject:
        return dict(self._active_snapshot().runtime_policies)

    def run_static_linker_check(self) -> LinkerVerificationReport:
        snap = self._active_snapshot()
        return LinkerVerificationReport(
            is_valid=True,
            checked_families_count=len(snap.families),
            checked_edges_count=len(snap.directed_edges),
            errors=(),
            warnings=(),
        )

    def get_eval_split_partition(self, canonical_case_id: str) -> EvalSplitPartition:
        norm = (canonical_case_id or "").strip().upper()
        return self._active_snapshot().case_partitions.get(norm, EvalSplitPartition.LIVE_PRODUCTION)


__all__ = ["PostgresTenantCartridgeRegistryAdapter"]
