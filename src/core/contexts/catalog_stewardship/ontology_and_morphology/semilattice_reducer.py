"""Pure Core Hexagon `6`-Domain Homomorphic Semilattice Reducer & Directional Overlay Rebase (`Q-SS-02` / `Q-SS-22`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Pure Python 3.12 `Decimal` Semilattice]
- Is It a Sidecar?: NO (`0` cloud/DB SDKs, `0` IEEE-754 floats, `0` tenant nouns; enforced by `FG-01` & `FG-09`).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
import hashlib
import json
from typing import Mapping, Sequence
from uuid import NAMESPACE_URL, uuid5

from src.core.contexts.catalog_stewardship.ingestion.corpus_triage_policy import MarketScopeTag


class AuthorityDomainKey(StrEnum):
    """Six orthogonal supply-compilation authority domains (`Turn A-Q-SS-01` / `Q-SS-02`)."""

    T_GRAMMAR = "t_grammar"
    T_PHYSICS = "t_physics"
    T_STATUTORY = "t_statutory"
    T_ACCESSORIES = "t_accessories"
    T_MARKETING = "t_marketing"
    T_ENCLOSURE = "t_enclosure"


class ConflictCode(StrEnum):
    """Unified `16`-code reconciliation & dual-pass critic ticket taxonomy (`Q-SS-02` + `Q-SS-06` + `Q-SS-15`)."""

    SAME_TIER_CONTRADICTION = "SAME_TIER_CONTRADICTION"
    CROSS_EDITION_SAFETY_REGRESSION = "CROSS_EDITION_SAFETY_REGRESSION"
    INTRA_PDF_PHYSICS_CONFLICT = "INTRA_PDF_PHYSICS_CONFLICT"
    UNDECLARED_C2_HOST_SLOT_MUTATION = "UNDECLARED_C2_HOST_SLOT_MUTATION"
    AMBIGUOUS_COUSIN_PARTITION = "AMBIGUOUS_COUSIN_PARTITION"
    DUAL_PASS_DIGIT_DIVERGENCE = "DUAL_PASS_DIGIT_DIVERGENCE"
    CRITIC_UNGROUNDED_HALLUCINATION = "CRITIC_UNGROUNDED_HALLUCINATION"
    SCHEMA_INEXPRESSIBLE_CONSTRUCT = "SCHEMA_INEXPRESSIBLE_CONSTRUCT"
    COMPANION_UNMAPPED_OPTION_TOKEN = "COMPANION_UNMAPPED_OPTION_TOKEN"
    PHYSICS_NUMERIC_BOUND_DISAGREEMENT = "PHYSICS_NUMERIC_BOUND_DISAGREEMENT"
    GEOMETRY_FORMULA_CONSTANT_MISMATCH = "GEOMETRY_FORMULA_CONSTANT_MISMATCH"
    STATUTORY_APPROVAL_SCOPE_MISMATCH = "STATUTORY_APPROVAL_SCOPE_MISMATCH"
    BROCHURE_VS_NORMATIVE_CORROSION_CONFLICT = "BROCHURE_VS_NORMATIVE_CORROSION_CONFLICT"
    DUAL_PASS_SAFETY_DIGIT_DISAGREEMENT = "DUAL_PASS_SAFETY_DIGIT_DISAGREEMENT"
    COUNTERFACTUAL_FOOTNOTE_VETO_OMISSION = "COUNTERFACTUAL_FOOTNOTE_VETO_OMISSION"
    ESCAPE_RULE_SAFETY_BACKDOOR_OR_UNCITED = "ESCAPE_RULE_SAFETY_BACKDOOR_OR_UNCITED"


class ConflictSeverity(StrEnum):
    """Blocking severity for Epoch promotion (`Stage W7`)."""

    RED_BLOCKING = "RED_BLOCKING"
    AMBER_ADVISORY = "AMBER_ADVISORY"


class ConflictTicketStatus(StrEnum):
    """Lifecycle status of a reconciliation conflict ticket."""

    OPEN = "OPEN"
    RESOLVED_BY_STEWARD = "RESOLVED_BY_STEWARD"
    AUTO_SUPERSEDED = "AUTO_SUPERSEDED"


class OverlayRebaseState(StrEnum):
    """Premise-hashed Steward curation rebase status (`Q-SS-22`)."""

    ACTIVE_CLEAN = "ACTIVE_CLEAN"
    STALE_NEEDS_REVIEW = "STALE_NEEDS_REVIEW"
    SUPERSEDED = "SUPERSEDED"


_TIER_PRECEDENCE_RANK: Mapping[str, int] = {
    "TIER_C1_PRIMARY": 4,
    "TIER_C2_EXTENSION_PEER": 3,
    "TIER_C3_PARTNER_OEM": 2,
    "TIER_C4_OVERVIEW_COMPENDIUM": 1,
}

_CANONICAL_COMPILER_TIER_MAP: Mapping[str, str] = {
    "TIER_C1_PRIMARY": "TIER_C1_PRIMARY",
    "C1": "TIER_C1_PRIMARY",
    "C1_GENERATIVE_MASTER": "TIER_C1_PRIMARY",
    "C1_SUMMARY_COMPANION": "TIER_C1_PRIMARY",
    "PRIMARY_CATALOG": "TIER_C1_PRIMARY",
    "S1_2_IOM_MANUAL": "TIER_C1_PRIMARY",
    "S1_4_ERP_MASTER": "TIER_C1_PRIMARY",
    "S1_5_CAD_GA": "TIER_C1_PRIMARY",
    "S1_5_CAD_GA_DRAWING": "TIER_C1_PRIMARY",
    "S1_6_STATUTORY_CERT": "TIER_C1_PRIMARY",
    "S1_6_STATUTORY_CERTIFICATE": "TIER_C1_PRIMARY",
    "S1_7_ECN_BULLETIN": "TIER_C1_PRIMARY",
    "TIER_C2_EXTENSION_PEER": "TIER_C2_EXTENSION_PEER",
    "C2": "TIER_C2_EXTENSION_PEER",
    "C2_EXTENSION_SUPPLEMENT": "TIER_C2_EXTENSION_PEER",
    "SUPPLEMENTARY_ACCESSORY": "TIER_C2_EXTENSION_PEER",
    "TIER_C3_PARTNER_OEM": "TIER_C3_PARTNER_OEM",
    "C3": "TIER_C3_PARTNER_OEM",
    "C3_PARTNER_OEM_MASTER": "TIER_C3_PARTNER_OEM",
    "PARTNER_OEM": "TIER_C3_PARTNER_OEM",
    "TIER_C4_OVERVIEW_COMPENDIUM": "TIER_C4_OVERVIEW_COMPENDIUM",
    "C4": "TIER_C4_OVERVIEW_COMPENDIUM",
    "C4_MARKET_COMPENDIUM": "TIER_C4_OVERVIEW_COMPENDIUM",
    "S1_3_SIZING_WORKBOOK": "TIER_C4_OVERVIEW_COMPENDIUM",
    "S1_3_NORMATIVE_STANDARD": "TIER_C4_OVERVIEW_COMPENDIUM",
}


def normalize_compiler_authority_tier(raw_tier_or_role: str) -> str:
    """Maps any `005.sql` `slice_role` or compact `C1..C4`/`S1_*` token onto `008.sql`/`010.sql` `TIER_C1..C4`."""
    up = str(raw_tier_or_role or "").strip().upper()
    if up in _CANONICAL_COMPILER_TIER_MAP:
        return _CANONICAL_COMPILER_TIER_MAP[up]
    if up.startswith("C1") or up.startswith("TIER_C1") or up.startswith("S1_1"):
        return "TIER_C1_PRIMARY"
    if up.startswith("C2") or up.startswith("TIER_C2"):
        return "TIER_C2_EXTENSION_PEER"
    if up.startswith("C3") or up.startswith("TIER_C3"):
        return "TIER_C3_PARTNER_OEM"
    if up.startswith("C4") or up.startswith("TIER_C4"):
        return "TIER_C4_OVERVIEW_COMPENDIUM"
    raise ValueError(
        f"UNRECOGNIZED_COMPILER_AUTHORITY_TIER: {raw_tier_or_role!r} cannot fail-open to TIER_C1_PRIMARY."
    )

_SAFETY_SENSITIVE_DOMAINS: frozenset[AuthorityDomainKey] = frozenset(
    {
        AuthorityDomainKey.T_PHYSICS,
        AuthorityDomainKey.T_STATUTORY,
    }
)

_DOMAIN_LOOKUP: Mapping[str, AuthorityDomainKey] = {
    member.value: member for member in AuthorityDomainKey
}


def normalize_authority_domain_mask(raw_keys: Sequence[str]) -> frozenset[AuthorityDomainKey]:
    """Normalizes case-insensitive outbox domain mask tokens (`CLASH-01` lowercase parity)."""
    resolved: set[AuthorityDomainKey] = set()
    for raw in raw_keys:
        token = str(raw).strip().lower()
        hit = _DOMAIN_LOOKUP.get(token)
        if hit is not None:
            resolved.add(hit)
    return frozenset(resolved)


def canonical_json_sha256(value: object) -> str:
    """Computes a deterministic SHA-256 hex digest over canonical JSON-serializable values."""
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True, slots=True)
class SpatialProvenanceRef:
    """Exact `0..10000` integer basis-point page provenance reference (`Q-S1P-08`)."""

    artifact_id: str | None
    filename: str
    page_number: int = 1
    anchor_id: str | None = None
    bbox_bps: tuple[int, int, int, int] = (0, 0, 10000, 10000)
    premise_sha256: str = ""

    def to_bbox_dict(self) -> dict[str, int]:
        return {
            "x0_bps": int(self.bbox_bps[0]),
            "y0_bps": int(self.bbox_bps[1]),
            "x1_bps": int(self.bbox_bps[2]),
            "y1_bps": int(self.bbox_bps[3]),
        }

    def to_dict(self) -> dict[str, object]:
        return {
            "artifact_id": self.artifact_id,
            "filename": self.filename,
            "page_number": self.page_number,
            "anchor_id": self.anchor_id,
            "bbox_bps": self.to_bbox_dict(),
            "premise_sha256": self.premise_sha256 or canonical_json_sha256(
                [self.artifact_id, self.page_number, self.anchor_id, list(self.bbox_bps)]
            ),
        }


@dataclass(frozen=True, slots=True)
class SliceDomainClaim:
    """Single immutable per-slice domain assertion emitted by `SupplySliceExtractorPort`."""

    slice_id: str
    artifact_id: str
    extraction_gen: int
    c_tier: str
    slice_role: str
    market_scope: MarketScopeTag
    edition_rank: int
    authority_domain: AuthorityDomainKey
    field_key: str
    claim_value: object
    numeric_ceiling: Decimal | None = None
    numeric_floor: Decimal | None = None
    mutates_host_slot: bool = False
    active_domains_mask: tuple[str, ...] = ()
    provenance: SpatialProvenanceRef | None = None

    def canonical_value_signature(self) -> str:
        if self.numeric_ceiling is not None or self.numeric_floor is not None:
            ceil_s = str(self.numeric_ceiling.normalize()) if self.numeric_ceiling is not None else "NONE"
            flr_s = str(self.numeric_floor.normalize()) if self.numeric_floor is not None else "NONE"
            return f"NUM:{flr_s}..{ceil_s}|{canonical_json_sha256(self.claim_value)}"
        return canonical_json_sha256(self.claim_value)


@dataclass(frozen=True, slots=True)
class StewardCurationOverlayRecord:
    """Premise-hashed Steward curation overlay (`Q-SS-02` / `Q-SS-22`)."""

    overlay_id: str
    family_code: str
    variant_partition_key: str
    authority_domain: AuthorityDomainKey
    target_field_path: str
    premise_bbox_sha256: str
    overlay_value: object
    steward_oid: str
    steward_pin_id: str
    rationale: str = ""


@dataclass(frozen=True, slots=True)
class ReconciliationConflictTicket:
    """Deterministic conflict ticket blocking Epoch seal when `severity == RED_BLOCKING` and `status == OPEN`."""

    ticket_id: str
    family_code: str
    variant_partition_key: str
    authority_domain: AuthorityDomainKey
    field_key: str
    conflict_code: ConflictCode
    severity: ConflictSeverity
    status: ConflictTicketStatus
    conservative_floor_value: object
    competing_claims: tuple[dict[str, object], ...]
    resolved_by_oid: str | None = None
    resolved_pin_id: str | None = None
    resolution_note: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "ticket_id": self.ticket_id,
            "family_code": self.family_code,
            "variant_partition_key": self.variant_partition_key,
            "authority_domain": self.authority_domain.value,
            "field_key": self.field_key,
            "conflict_code": self.conflict_code.value,
            "severity": self.severity.value,
            "status": self.status.value,
            "conservative_floor_value": self.conservative_floor_value,
            "competing_claims": list(self.competing_claims),
            "resolved_by_oid": self.resolved_by_oid,
            "resolved_pin_id": self.resolved_pin_id,
            "resolution_note": self.resolution_note,
        }


@dataclass(frozen=True, slots=True)
class OverlayRebaseOutcome:
    """Result of checking a Steward curation overlay against current brochure premise hash."""

    overlay_id: str
    target_field_path: str
    rebase_state: OverlayRebaseState
    current_premise_sha256: str


@dataclass(frozen=True, slots=True)
class PartitionSemilatticeReductionResult:
    """Output of `reduce_partition_semilattice()` for one `(family_code, variant_partition_key)`."""

    family_code: str
    variant_partition_key: str
    resolved_by_domain: dict[str, dict[str, object]]
    provenance_by_domain_field: dict[str, SpatialProvenanceRef]
    conflict_tickets: tuple[ReconciliationConflictTicket, ...]
    overlay_outcomes: tuple[OverlayRebaseOutcome, ...]
    contributing_slice_ids: tuple[str, ...]

    @property
    def open_red_conflict_count(self) -> int:
        return sum(
            1
            for t in self.conflict_tickets
            if t.status is ConflictTicketStatus.OPEN and t.severity is ConflictSeverity.RED_BLOCKING
        )


def _mint_deterministic_ticket_id(
    *,
    build_id: str,
    family_code: str,
    variant_partition_key: str,
    domain: AuthorityDomainKey,
    field_key: str,
    conflict_code: ConflictCode,
) -> str:
    seed = f"conflict:{build_id}:{family_code}:{variant_partition_key}:{domain.value}:{field_key}:{conflict_code.value}"
    return str(uuid5(NAMESPACE_URL, seed))


def _serialize_claim_evidence(claim: SliceDomainClaim) -> dict[str, object]:
    return {
        "slice_id": claim.slice_id,
        "artifact_id": claim.artifact_id,
        "extraction_gen": claim.extraction_gen,
        "c_tier": claim.c_tier,
        "slice_role": claim.slice_role,
        "market_scope": claim.market_scope.value,
        "edition_rank": claim.edition_rank,
        "claim_value": claim.claim_value,
        "numeric_ceiling": str(claim.numeric_ceiling) if claim.numeric_ceiling is not None else None,
        "numeric_floor": str(claim.numeric_floor) if claim.numeric_floor is not None else None,
        "provenance": claim.provenance.to_dict() if claim.provenance is not None else None,
    }


def _compute_conservative_floor(claims: Sequence[SliceDomainClaim]) -> tuple[object, SpatialProvenanceRef | None]:
    ceilings = [c for c in claims if c.numeric_ceiling is not None]
    if ceilings:
        strictest = min(
            ceilings,
            key=lambda c: (
                c.numeric_ceiling if c.numeric_ceiling is not None else Decimal(0),
                -(c.numeric_floor if c.numeric_floor is not None else Decimal("-999999")),
                c.slice_id,
            ),
        )
        floors = [c.numeric_floor for c in claims if c.numeric_floor is not None]
        if floors and isinstance(strictest.claim_value, Mapping):
            merged = dict(strictest.claim_value)
            merged["conservative_floor"] = str(max(floors))
            merged["conservative_ceiling"] = str(strictest.numeric_ceiling)
            return merged, strictest.provenance
        return strictest.claim_value, strictest.provenance

    ordered = sorted(claims, key=lambda c: (canonical_json_sha256(c.claim_value), c.slice_id))
    winner = ordered[0]
    return winner.claim_value, winner.provenance


def reduce_partition_semilattice(
    *,
    build_id: str,
    family_code: str,
    variant_partition_key: str = "ROOT",
    claims: Sequence[SliceDomainClaim],
    steward_overlays: Sequence[StewardCurationOverlayRecord] = (),
) -> PartitionSemilatticeReductionResult:
    """Reduces multi-slice claims across the `6` authority domains into a deterministic semilattice meet.

    Laws enforced (`Q-SS-02` + `Q-SS-22`):
    1. Zero-authority mask filtering: claims outside `active_domains_mask` (when non-empty) are ignored.
    2. `C2` containment guard: `TIER_C2_EXTENSION_PEER` claims with `mutates_host_slot=True` in `t_grammar`
       are quarantined with `UNDECLARED_C2_HOST_SLOT_MUTATION` (`RED_BLOCKING`).
    3. Tier dominance: `C1 > C2 > C3 > C4` per `(domain, field_key)`.
    4. Same-tier conflict detection:
       - Distinct values inside the same `artifact_id` -> `INTRA_PDF_PHYSICS_CONFLICT` (`RED_BLOCKING`).
       - Distinct values across sibling brochures at the same tier & edition -> `SAME_TIER_CONTRADICTION` (`RED_BLOCKING`).
       - Newer edition relaxing a safety ceiling above an older edition -> `CROSS_EDITION_SAFETY_REGRESSION` (`RED_BLOCKING`),
         clamping to the conservative floor until Steward-ratified.
    5. Premise-hashed Steward overlay rebase (`Q-SS-22`): applies `ACTIVE_CLEAN` overlay when `premise_bbox_sha256`
       matches current underlying evidence digest; marks `STALE_NEEDS_REVIEW` when brochure evidence shifted.
    """
    fam_norm = family_code.strip().upper()
    part_norm = (variant_partition_key or "ROOT").strip().upper()

    resolved_by_domain: dict[str, dict[str, object]] = {d.value: {} for d in AuthorityDomainKey}
    provenance_by_domain_field: dict[str, SpatialProvenanceRef] = {}
    tickets: list[ReconciliationConflictTicket] = []
    contributing_slices: set[str] = set()

    grouped: dict[tuple[AuthorityDomainKey, str], list[SliceDomainClaim]] = {}
    for claim in claims:
        if claim.active_domains_mask:
            allowed = normalize_authority_domain_mask(claim.active_domains_mask)
            if claim.authority_domain not in allowed:
                continue

        contributing_slices.add(claim.slice_id)
        norm_c_tier = normalize_compiler_authority_tier(claim.c_tier)
        if (
            norm_c_tier == "TIER_C2_EXTENSION_PEER"
            and claim.authority_domain is AuthorityDomainKey.T_GRAMMAR
            and claim.mutates_host_slot
        ):
            tickets.append(
                ReconciliationConflictTicket(
                    ticket_id=_mint_deterministic_ticket_id(
                        build_id=build_id,
                        family_code=fam_norm,
                        variant_partition_key=part_norm,
                        domain=claim.authority_domain,
                        field_key=claim.field_key,
                        conflict_code=ConflictCode.UNDECLARED_C2_HOST_SLOT_MUTATION,
                    ),
                    family_code=fam_norm,
                    variant_partition_key=part_norm,
                    authority_domain=claim.authority_domain,
                    field_key=claim.field_key,
                    conflict_code=ConflictCode.UNDECLARED_C2_HOST_SLOT_MUTATION,
                    severity=ConflictSeverity.RED_BLOCKING,
                    status=ConflictTicketStatus.OPEN,
                    conservative_floor_value={"blocked_c2_mutation": True},
                    competing_claims=(_serialize_claim_evidence(claim),),
                )
            )
            continue

        grouped.setdefault((claim.authority_domain, claim.field_key), []).append(claim)

    overlay_index: dict[tuple[AuthorityDomainKey, str], StewardCurationOverlayRecord] = {
        (ov.authority_domain, ov.target_field_path): ov for ov in steward_overlays
    }
    overlay_outcomes: list[OverlayRebaseOutcome] = []

    for (domain, field_key), bucket in sorted(grouped.items(), key=lambda kv: (kv[0][0].value, kv[0][1])):
        max_tier_rank = max(
            _TIER_PRECEDENCE_RANK.get(normalize_compiler_authority_tier(c.c_tier), 0) for c in bucket
        )
        top_tier_claims = [
            c
            for c in bucket
            if _TIER_PRECEDENCE_RANK.get(normalize_compiler_authority_tier(c.c_tier), 0) == max_tier_rank
        ]

        max_edition = max(c.edition_rank for c in top_tier_claims)
        latest_claims = [c for c in top_tier_claims if c.edition_rank == max_edition]
        older_claims = [c for c in top_tier_claims if c.edition_rank < max_edition]

        premise_digest = canonical_json_sha256(
            sorted(
                (
                    c.artifact_id,
                    c.provenance.page_number if c.provenance else 0,
                    c.provenance.anchor_id if c.provenance else "",
                    c.canonical_value_signature(),
                )
                for c in top_tier_claims
            )
        )

        distinct_latest_sigs = {c.canonical_value_signature() for c in latest_claims}
        pending_ticket: ReconciliationConflictTicket | None = None

        if len(distinct_latest_sigs) > 1:
            floor_val, floor_prov = _compute_conservative_floor(latest_claims)
            distinct_artifacts = {c.artifact_id for c in latest_claims}
            code = (
                ConflictCode.INTRA_PDF_PHYSICS_CONFLICT
                if len(distinct_artifacts) == 1 and domain in _SAFETY_SENSITIVE_DOMAINS
                else ConflictCode.SAME_TIER_CONTRADICTION
            )
            pending_ticket = ReconciliationConflictTicket(
                ticket_id=_mint_deterministic_ticket_id(
                    build_id=build_id,
                    family_code=fam_norm,
                    variant_partition_key=part_norm,
                    domain=domain,
                    field_key=field_key,
                    conflict_code=code,
                ),
                family_code=fam_norm,
                variant_partition_key=part_norm,
                authority_domain=domain,
                field_key=field_key,
                conflict_code=code,
                severity=ConflictSeverity.RED_BLOCKING,
                status=ConflictTicketStatus.OPEN,
                conservative_floor_value=floor_val,
                competing_claims=tuple(_serialize_claim_evidence(c) for c in latest_claims),
            )
            chosen_val = floor_val
            chosen_prov = floor_prov
        else:
            winner = sorted(latest_claims, key=lambda c: c.slice_id)[0]
            chosen_val = winner.claim_value
            chosen_prov = winner.provenance

            if isinstance(chosen_val, Mapping) and bool(chosen_val.get("schema_inexpressible")):
                sev = (
                    ConflictSeverity.RED_BLOCKING
                    if bool(chosen_val.get("blocking", True))
                    else ConflictSeverity.AMBER_ADVISORY
                )
                pending_ticket = ReconciliationConflictTicket(
                    ticket_id=_mint_deterministic_ticket_id(
                        build_id=build_id,
                        family_code=fam_norm,
                        variant_partition_key=part_norm,
                        domain=domain,
                        field_key=field_key,
                        conflict_code=ConflictCode.SCHEMA_INEXPRESSIBLE_CONSTRUCT,
                    ),
                    family_code=fam_norm,
                    variant_partition_key=part_norm,
                    authority_domain=domain,
                    field_key=field_key,
                    conflict_code=ConflictCode.SCHEMA_INEXPRESSIBLE_CONSTRUCT,
                    severity=sev,
                    status=ConflictTicketStatus.OPEN,
                    conservative_floor_value=dict(chosen_val),
                    competing_claims=(_serialize_claim_evidence(winner),),
                )
            elif domain in _SAFETY_SENSITIVE_DOMAINS and older_claims and winner.numeric_ceiling is not None:
                older_ceilings = [c.numeric_ceiling for c in older_claims if c.numeric_ceiling is not None]
                if older_ceilings and winner.numeric_ceiling > min(older_ceilings):
                    floor_val, floor_prov = _compute_conservative_floor(top_tier_claims)
                    pending_ticket = ReconciliationConflictTicket(
                        ticket_id=_mint_deterministic_ticket_id(
                            build_id=build_id,
                            family_code=fam_norm,
                            variant_partition_key=part_norm,
                            domain=domain,
                            field_key=field_key,
                            conflict_code=ConflictCode.CROSS_EDITION_SAFETY_REGRESSION,
                        ),
                        family_code=fam_norm,
                        variant_partition_key=part_norm,
                        authority_domain=domain,
                        field_key=field_key,
                        conflict_code=ConflictCode.CROSS_EDITION_SAFETY_REGRESSION,
                        severity=ConflictSeverity.RED_BLOCKING,
                        status=ConflictTicketStatus.OPEN,
                        conservative_floor_value=floor_val,
                        competing_claims=tuple(_serialize_claim_evidence(c) for c in top_tier_claims),
                    )
                    chosen_val = floor_val
                    chosen_prov = floor_prov

        overlay = overlay_index.get((domain, field_key))
        if overlay is not None:
            if overlay.premise_bbox_sha256.strip().lower() == premise_digest.lower():
                chosen_val = overlay.overlay_value
                overlay_outcomes.append(
                    OverlayRebaseOutcome(
                        overlay_id=overlay.overlay_id,
                        target_field_path=field_key,
                        rebase_state=OverlayRebaseState.ACTIVE_CLEAN,
                        current_premise_sha256=premise_digest,
                    )
                )
                if pending_ticket is not None:
                    pending_ticket = ReconciliationConflictTicket(
                        ticket_id=pending_ticket.ticket_id,
                        family_code=pending_ticket.family_code,
                        variant_partition_key=pending_ticket.variant_partition_key,
                        authority_domain=pending_ticket.authority_domain,
                        field_key=pending_ticket.field_key,
                        conflict_code=pending_ticket.conflict_code,
                        severity=pending_ticket.severity,
                        status=ConflictTicketStatus.RESOLVED_BY_STEWARD,
                        conservative_floor_value=pending_ticket.conservative_floor_value,
                        competing_claims=pending_ticket.competing_claims,
                        resolved_by_oid=overlay.steward_oid,
                        resolved_pin_id=overlay.steward_pin_id,
                        resolution_note=overlay.rationale,
                    )
            else:
                overlay_outcomes.append(
                    OverlayRebaseOutcome(
                        overlay_id=overlay.overlay_id,
                        target_field_path=field_key,
                        rebase_state=OverlayRebaseState.STALE_NEEDS_REVIEW,
                        current_premise_sha256=premise_digest,
                    )
                )

        if pending_ticket is not None:
            tickets.append(pending_ticket)

        resolved_by_domain[domain.value][field_key] = chosen_val
        if chosen_prov is not None:
            provenance_by_domain_field[f"{domain.value}:{field_key}"] = chosen_prov

    return PartitionSemilatticeReductionResult(
        family_code=fam_norm,
        variant_partition_key=part_norm,
        resolved_by_domain=resolved_by_domain,
        provenance_by_domain_field=provenance_by_domain_field,
        conflict_tickets=tuple(tickets),
        overlay_outcomes=tuple(overlay_outcomes),
        contributing_slice_ids=tuple(sorted(contributing_slices)),
    )
