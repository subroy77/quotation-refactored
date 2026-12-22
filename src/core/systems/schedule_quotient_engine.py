"""Ring 1 Functional Engineering Grouping, Two-Tier Quotient Refinement & Tri-Organ Severability Engine (`Q-DS-08`).

Pure Python stdlib + `shared_kernel` algebraic quotient engine (`0` I/O, `0` floats, `0` `math`,
`0` `Any`, `0` upward imports into `contexts` or `ports`, `0` mutable `ClassVar`s).
Enforces:
- Conjunctive Post-Gate-0 Wall-1 buyer-demand allowlist (`Wall1QuarantineBypassError`)
- `FunctionalEngineeringGroup` operating & hazardous-area envelope inheritance
- Refinement-compatible Two-Tier Quotient Lattice (`~_phys <= ~_deontic`) with C-11 stripped
  `PhysicalSubCluster`s and `100%` lossless `ReverseFanOutBinding` preserving incoming `LexoRank`s
- Tri-Organ Pre-Split Lot Severability Guard (`1A` physical disjointness AND `1B` deontic permission
  AND `2.5` lot-pool/commercial severability)
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
import hashlib
import json
from uuid import UUID

from src.core.shared_kernel.constitutional_walls import Wall1QuarantineBypassError
from src.core.shared_kernel.primitives import LexoRank
from src.core.shared_kernel.schedule_quotient_models import (
    DeonticReviewCluster,
    FunctionalEngineeringGroup,
    HazardousAreaEnvelope,
    NormalizedRequirementLine,
    OperatingEnvironmentEnvelope,
    PhysicalSubCluster,
    ReverseFanOutBinding,
    TriOrganSeverabilityVerdict,
    TwoTierQuotientPlan,
)
from src.core.shared_kernel.scope_routing_models import LineScopeDisposition

ADMITTED_BUYER_DISPOSITIONS: frozenset[str] = frozenset(
    {
        "ADMIT_TECHNICAL_EVIDENCE",
        "CHIRAL_TURNAROUND_SCHEDULE",
        "ADMIT_BUYER_ANNOTATED_REVISION",
    }
)

ADMITTED_POST_OCR_STATES: frozenset[str] = frozenset(
    {
        "NOT_REQUIRED",
        "VERIFIED_ADMITTED",
    }
)

_EMPTY_OPERATING_ENVELOPE = OperatingEnvironmentEnvelope(
    medium_canonical_id=None,
    phase_regime=None,
    operating_temp_min_c=None,
    operating_temp_max_c=None,
    operating_pressure_min_bar_g=None,
    operating_pressure_max_bar_g=None,
    specific_gravity_min=None,
    specific_gravity_max=None,
)

_EMPTY_HAZARDOUS_ENVELOPE = HazardousAreaEnvelope(
    zone_code=None,
    gas_group_code=None,
    temp_class_code=None,
    protection_concept_code=None,
)


def _norm_token(val: str | None) -> str:
    if val is None or not isinstance(val, str):
        return ""
    return val.strip().upper()


def _dec_str(val: Decimal | None) -> str | None:
    if val is None:
        return None
    if not isinstance(val, Decimal) or not val.is_finite():
        raise ValueError(f"QUOTIENT_NON_FINITE_DECIMAL:{val!r}")
    return format(val.normalize(), "f")


def _canonical_sha256(payload: object) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _serialize_operating_envelope(env: OperatingEnvironmentEnvelope) -> dict[str, str | None]:
    return {
        "medium_canonical_id": env.medium_canonical_id.strip().upper() if env.medium_canonical_id else None,
        "phase_regime": env.phase_regime.strip().upper() if env.phase_regime else None,
        "operating_temp_min_c": _dec_str(env.operating_temp_min_c),
        "operating_temp_max_c": _dec_str(env.operating_temp_max_c),
        "operating_pressure_min_bar_g": _dec_str(env.operating_pressure_min_bar_g),
        "operating_pressure_max_bar_g": _dec_str(env.operating_pressure_max_bar_g),
        "specific_gravity_min": _dec_str(env.specific_gravity_min),
        "specific_gravity_max": _dec_str(env.specific_gravity_max),
    }


def _serialize_hazardous_envelope(env: HazardousAreaEnvelope) -> dict[str, str | None]:
    return {
        "zone_code": env.zone_code.strip().upper() if env.zone_code else None,
        "gas_group_code": env.gas_group_code.strip().upper() if env.gas_group_code else None,
        "temp_class_code": env.temp_class_code.strip().upper() if env.temp_class_code else None,
        "protection_concept_code": (
            env.protection_concept_code.strip().upper() if env.protection_concept_code else None
        ),
    }


class TriOrganSeverabilityGuard:
    """Evaluates the Tri-Organ Pre-Split Lot Severability conjunction (physical AND deontic AND lot-pool/commercial)."""

    @staticmethod
    def evaluate(
        *,
        physical_topology_disjoint: bool,
        deontic_partial_bid_permitted: bool,
        lot_pool_and_commercial_severable: bool,
        extra_blocking_reasons: tuple[str, ...] = (),
    ) -> TriOrganSeverabilityVerdict:
        """Fails closed unless all three orthogonal organs authorize split-lot fast-track."""
        reasons: list[str] = []
        if not physical_topology_disjoint:
            reasons.append("PHYSICAL_TOPOLOGY_COUPLED_BOUNDARY")
        if not deontic_partial_bid_permitted:
            reasons.append("DEONTIC_PARTIAL_BID_FORBIDDEN")
        if not lot_pool_and_commercial_severable:
            reasons.append("LOT_POOL_OR_COMMERCIAL_UNSEVERABLE")
        for extra in extra_blocking_reasons:
            cleaned = extra.strip()
            if cleaned and cleaned not in reasons:
                reasons.append(cleaned)
        return TriOrganSeverabilityVerdict(
            physical_topology_disjoint=bool(physical_topology_disjoint),
            deontic_partial_bid_permitted=bool(deontic_partial_bid_permitted),
            lot_pool_and_commercial_severable=bool(lot_pool_and_commercial_severable),
            blocking_reason_codes=tuple(reasons),
        )


class FunctionalGroupingAndQuotientEngine:
    """Stateless refinement-compatible Two-Tier Quotient engine preserving dense LexoRank keys."""

    @staticmethod
    def assert_buyer_demand_admitted(
        *,
        airlock_disposition: str | None,
        post_ocr_state: str | None,
    ) -> None:
        """Fail-closed Post-Gate-0 Wall-1 allowlist guard preventing quarantined or sub-vendor ingress."""
        disp_norm = _norm_token(airlock_disposition)
        ocr_norm = _norm_token(post_ocr_state)
        if disp_norm not in ADMITTED_BUYER_DISPOSITIONS:
            raise Wall1QuarantineBypassError(
                f"SCHEDULE_QUOTIENT_UNADMITTED_DISPOSITION:{airlock_disposition!r}"
            )
        if ocr_norm not in ADMITTED_POST_OCR_STATES:
            raise Wall1QuarantineBypassError(
                f"SCHEDULE_QUOTIENT_UNADMITTED_POST_OCR_STATE:{post_ocr_state!r}"
            )

    @staticmethod
    def inherit_group_envelopes(
        *,
        line_operating: OperatingEnvironmentEnvelope | None,
        line_hazardous: HazardousAreaEnvelope | None,
        group: FunctionalEngineeringGroup | None,
    ) -> tuple[OperatingEnvironmentEnvelope, HazardousAreaEnvelope]:
        """Inherits missing operating and hazardous-area fields from parent FunctionalEngineeringGroup."""
        base_op = line_operating or _EMPTY_OPERATING_ENVELOPE
        base_ex = line_hazardous or _EMPTY_HAZARDOUS_ENVELOPE
        if group is None:
            return base_op, base_ex

        grp_op = group.inherited_fluid_envelope
        grp_ex = group.inherited_ex_envelope
        merged_op = OperatingEnvironmentEnvelope(
            medium_canonical_id=(
                base_op.medium_canonical_id
                if base_op.medium_canonical_id is not None
                else grp_op.medium_canonical_id
            ),
            phase_regime=(
                base_op.phase_regime
                if base_op.phase_regime is not None
                else grp_op.phase_regime
            ),
            operating_temp_min_c=(
                base_op.operating_temp_min_c
                if base_op.operating_temp_min_c is not None
                else grp_op.operating_temp_min_c
            ),
            operating_temp_max_c=(
                base_op.operating_temp_max_c
                if base_op.operating_temp_max_c is not None
                else grp_op.operating_temp_max_c
            ),
            operating_pressure_min_bar_g=(
                base_op.operating_pressure_min_bar_g
                if base_op.operating_pressure_min_bar_g is not None
                else grp_op.operating_pressure_min_bar_g
            ),
            operating_pressure_max_bar_g=(
                base_op.operating_pressure_max_bar_g
                if base_op.operating_pressure_max_bar_g is not None
                else grp_op.operating_pressure_max_bar_g
            ),
            specific_gravity_min=(
                base_op.specific_gravity_min
                if base_op.specific_gravity_min is not None
                else grp_op.specific_gravity_min
            ),
            specific_gravity_max=(
                base_op.specific_gravity_max
                if base_op.specific_gravity_max is not None
                else grp_op.specific_gravity_max
            ),
        )
        merged_ex = HazardousAreaEnvelope(
            zone_code=base_ex.zone_code if base_ex.zone_code is not None else grp_ex.zone_code,
            gas_group_code=(
                base_ex.gas_group_code if base_ex.gas_group_code is not None else grp_ex.gas_group_code
            ),
            temp_class_code=(
                base_ex.temp_class_code if base_ex.temp_class_code is not None else grp_ex.temp_class_code
            ),
            protection_concept_code=(
                base_ex.protection_concept_code
                if base_ex.protection_concept_code is not None
                else grp_ex.protection_concept_code
            ),
        )
        return merged_op, merged_ex

    @classmethod
    def build_two_tier_quotient(
        cls,
        *,
        lines: tuple[NormalizedRequirementLine, ...],
        groups: tuple[FunctionalEngineeringGroup, ...],
        line_operating_envelopes: Mapping[UUID, OperatingEnvironmentEnvelope] | None = None,
        line_hazardous_envelopes: Mapping[UUID, HazardousAreaEnvelope] | None = None,
        line_family_candidates: Mapping[UUID, str | None] | None = None,
        line_quantized_dims_mm: Mapping[UUID, tuple[tuple[str, Decimal], ...]] | None = None,
        line_splice_counts: Mapping[UUID, int] | None = None,
        line_flange_and_moc_signatures: Mapping[UUID, str] | None = None,
        line_qap_modifier_codes: Mapping[UUID, tuple[str, ...]] | None = None,
        line_governing_spec_ids: Mapping[UUID, tuple[str, ...]] | None = None,
        line_missing_fact_codes: Mapping[UUID, tuple[str, ...]] | None = None,
        line_authority_conflict_ids: Mapping[UUID, tuple[str, ...]] | None = None,
        lot_severability: TriOrganSeverabilityVerdict | None = None,
        include_scope_dispositions: frozenset[LineScopeDisposition] = frozenset(
            {LineScopeDisposition.IN_HOUSE_CATALOG}
        ),
        airlock_disposition: str | None = "ADMIT_TECHNICAL_EVIDENCE",
        post_ocr_state: str | None = "NOT_REQUIRED",
    ) -> TwoTierQuotientPlan:
        """Compacts buyer schedule lines into refinement-compatible SC-m.p -> SC-m clusters preserving LexoRank."""
        cls.assert_buyer_demand_admitted(
            airlock_disposition=airlock_disposition,
            post_ocr_state=post_ocr_state,
        )

        verdict = lot_severability or TriOrganSeverabilityGuard.evaluate(
            physical_topology_disjoint=False,
            deontic_partial_bid_permitted=False,
            lot_pool_and_commercial_severable=False,
        )
        group_by_id: dict[str, FunctionalEngineeringGroup] = {g.group_id: g for g in groups}
        op_map = line_operating_envelopes or {}
        ex_map = line_hazardous_envelopes or {}
        fam_map = line_family_candidates or {}
        dims_map = line_quantized_dims_mm or {}
        splice_map = line_splice_counts or {}
        flange_map = line_flange_and_moc_signatures or {}
        qap_map = line_qap_modifier_codes or {}
        spec_map = line_governing_spec_ids or {}
        missing_map = line_missing_fact_codes or {}
        conflict_map = line_authority_conflict_ids or {}

        # Preserve incoming LexoRank ordering deterministically without re-indexing keys.
        admitted_lines = sorted(
            (ln for ln in lines if ln.scope_disposition in include_scope_dispositions),
            key=lambda ln: (ln.lexo_rank, str(ln.line_uuid)),
        )

        deontic_order: list[str] = []
        deontic_meta: dict[str, tuple[str, tuple[str, ...], tuple[str, ...]]] = {}
        deontic_to_phys_hashes: dict[str, list[str]] = {}
        phys_members: dict[str, list[UUID]] = {}
        phys_spec: dict[
            str,
            tuple[
                str,
                str | None,
                OperatingEnvironmentEnvelope,
                HazardousAreaEnvelope,
                tuple[tuple[str, Decimal], ...],
                int,
                str,
                tuple[str, ...],
            ],
        ] = {}

        for ln in admitted_lines:
            if not isinstance(ln.lexo_rank, LexoRank):
                raise ValueError(f"QUOTIENT_INVALID_LEXORANK:{ln.line_uuid}")
            grp = group_by_id.get(ln.functional_group_id)
            eff_op, eff_ex = cls.inherit_group_envelopes(
                line_operating=op_map.get(ln.line_uuid),
                line_hazardous=ex_map.get(ln.line_uuid),
                group=grp,
            )
            fam_raw = fam_map.get(ln.line_uuid)
            fam_code = fam_raw.strip().upper() if isinstance(fam_raw, str) and fam_raw.strip() else None

            raw_dims = dims_map.get(ln.line_uuid, ())
            sorted_dims = tuple(
                sorted(
                    (k.strip().lower(), v)
                    for k, v in raw_dims
                    if k.strip()
                )
            )
            splice_cnt = splice_map.get(ln.line_uuid, 1)
            if isinstance(splice_cnt, bool) or not isinstance(splice_cnt, int) or splice_cnt < 1:
                raise ValueError(f"QUOTIENT_INVALID_SPLICE_COUNT:{splice_cnt!r}")
            flange_sig = flange_map.get(ln.line_uuid, "").strip().upper()
            qap_codes = tuple(sorted({c.strip().upper() for c in qap_map.get(ln.line_uuid, ()) if c.strip()}))
            gov_specs = tuple(sorted({s.strip().upper() for s in spec_map.get(ln.line_uuid, ()) if s.strip()}))
            missing_codes = tuple(sorted({m.strip().upper() for m in missing_map.get(ln.line_uuid, ()) if m.strip()}))
            conflict_ids = tuple(sorted({c.strip() for c in conflict_map.get(ln.line_uuid, ()) if c.strip()}))

            deontic_hash = _canonical_sha256(
                {
                    "functional_group_id": ln.functional_group_id.strip(),
                    "family_candidate_code": fam_code,
                    "operating_envelope": _serialize_operating_envelope(eff_op),
                    "governing_spec_ids": list(gov_specs),
                    "unresolved_missing_fact_codes": list(missing_codes),
                    "authority_conflict_ids": list(conflict_ids),
                }
            )
            # Physical equivalence hash strictly refines deontic_hash (~_phys <= ~_deontic).
            phys_hash = _canonical_sha256(
                {
                    "deontic_equivalence_hash": deontic_hash,
                    "quantized_dims_mm": [[k, _dec_str(v)] for k, v in sorted_dims],
                    "splice_section_count": splice_cnt,
                    "flange_and_moc_signature": flange_sig,
                    "hazardous_envelope": _serialize_hazardous_envelope(eff_ex),
                    "qap_modifier_codes": list(qap_codes),
                }
            )

            if deontic_hash not in deontic_meta:
                deontic_order.append(deontic_hash)
                deontic_meta[deontic_hash] = (
                    ln.functional_group_id.strip(),
                    missing_codes,
                    conflict_ids,
                )
                deontic_to_phys_hashes[deontic_hash] = []

            if phys_hash not in phys_members:
                deontic_to_phys_hashes[deontic_hash].append(phys_hash)
                phys_members[phys_hash] = []
                phys_spec[phys_hash] = (
                    deontic_hash,
                    fam_code,
                    eff_op,
                    eff_ex,
                    sorted_dims,
                    splice_cnt,
                    flange_sig,
                    qap_codes,
                )
            phys_members[phys_hash].append(ln.line_uuid)

        deontic_clusters: list[DeonticReviewCluster] = []
        physical_subclusters: list[PhysicalSubCluster] = []
        fan_out_bindings: list[ReverseFanOutBinding] = []

        for d_idx, d_hash in enumerate(deontic_order, start=1):
            deontic_id = f"SC-{d_idx}"
            child_ids: list[str] = []
            for p_idx, p_hash in enumerate(deontic_to_phys_hashes[d_hash], start=1):
                sub_id = f"{deontic_id}.{p_idx}"
                child_ids.append(sub_id)
                (
                    _dh,
                    fam_code,
                    eff_op,
                    eff_ex,
                    sorted_dims,
                    splice_cnt,
                    flange_sig,
                    qap_codes,
                ) = phys_spec[p_hash]
                physical_subclusters.append(
                    PhysicalSubCluster(
                        sub_cluster_id=sub_id,
                        parent_deontic_cluster_id=deontic_id,
                        deontic_equivalence_hash=d_hash,
                        physical_equivalence_hash=p_hash,
                        family_candidate_code=fam_code,
                        operating_envelope=eff_op,
                        hazardous_envelope=eff_ex,
                        quantized_dims_mm=sorted_dims,
                        splice_section_count=splice_cnt,
                        flange_and_moc_signature=flange_sig,
                        qap_modifier_codes=qap_codes,
                    )
                )
                fan_out_bindings.append(
                    ReverseFanOutBinding(
                        sub_cluster_id=sub_id,
                        member_line_uuids=tuple(phys_members[p_hash]),
                    )
                )

            fg_id, missing_codes, conflict_ids = deontic_meta[d_hash]
            deontic_clusters.append(
                DeonticReviewCluster(
                    deontic_cluster_id=deontic_id,
                    deontic_equivalence_hash=d_hash,
                    functional_group_id=fg_id,
                    child_sub_cluster_ids=tuple(child_ids),
                    unresolved_missing_fact_codes=missing_codes,
                    authority_conflict_ids=conflict_ids,
                )
            )

        return TwoTierQuotientPlan(
            physical_subclusters=tuple(physical_subclusters),
            deontic_clusters=tuple(deontic_clusters),
            reverse_fan_out_bindings=tuple(fan_out_bindings),
            lot_severability=verdict,
        )


__all__: tuple[str, ...] = (
    "ADMITTED_BUYER_DISPOSITIONS",
    "ADMITTED_POST_OCR_STATES",
    "FunctionalGroupingAndQuotientEngine",
    "TriOrganSeverabilityGuard",
)
