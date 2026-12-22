"""Ring 2 Bounded Context: Scope-Tailored Warranty, Bill-To Tax Routing & Agent Suppression (`Q-DS-15`, `Q-DS-22`).

Pure jurisdiction-neutral deterministic sub-evaluator inside sole `v_terms` writer
`commercial_terms_risk` (`0` country/tax acronyms, `0` floats, `0` `Any`, `0` lateral imports).
"""

from __future__ import annotations

from dataclasses import dataclass

from src.core.shared_kernel.compliance_precedence_contracts import (
    CasePartyGraph,
    CasePartyRole,
    CommercialHandoffClausePointer,
)
from src.core.shared_kernel.proposal_release_contracts import (
    TaxRegimeDetermination,
    WarrantyClauseSelection,
)
from src.core.shared_kernel.scope_routing_models import LineScopeDisposition


@dataclass(frozen=True, slots=True)
class WarrantyPolicyEntry:
    """Declarative scope-keyed warranty policy record loaded from cartridge runtime policy."""

    scope_disposition: LineScopeDisposition
    warranty_clause_code: str
    warranty_duration_days: int
    return_to_base_required: bool
    rendered_clause_text: str
    aligned_certificate_clause_text: str

    def __post_init__(self) -> None:
        if not self.warranty_clause_code.strip():
            raise ValueError("WARRANTY_CLAUSE_CODE_REQUIRED")
        if (
            isinstance(self.warranty_duration_days, bool)
            or not isinstance(self.warranty_duration_days, int)
            or self.warranty_duration_days < 0
        ):
            raise ValueError("WARRANTY_DURATION_DAYS_INVALID")


@dataclass(frozen=True, slots=True)
class TaxRegimeRoutingPolicy:
    """Jurisdiction-neutral tax-regime routing policy loaded from cartridge runtime policy."""

    seller_country_iso2: str
    seller_subdivision_code: str
    intra_subdivision_regime_code: str
    intra_subdivision_clause_text: str
    inter_subdivision_regime_code: str
    inter_subdivision_clause_text: str
    export_zero_rated_regime_code: str
    export_zero_rated_clause_text: str

    def __post_init__(self) -> None:
        if len(self.seller_country_iso2.strip()) != 2:
            raise ValueError("SELLER_COUNTRY_ISO2_MUST_BE_2_CHARS")
        if not self.seller_subdivision_code.strip():
            raise ValueError("SELLER_SUBDIVISION_CODE_REQUIRED")


def select_scope_tailored_warranty(
    *,
    scope_dispositions: tuple[LineScopeDisposition, ...] | frozenset[LineScopeDisposition],
    warranty_policy_entries: tuple[WarrantyPolicyEntry, ...],
) -> tuple[WarrantyClauseSelection, ...]:
    """Select deterministic scope-tailored warranty and aligned certificate clauses per disposition."""
    policy_by_scope = {entry.scope_disposition: entry for entry in warranty_policy_entries}
    unique_dispositions = sorted(set(scope_dispositions), key=lambda d: d.value)
    selections: list[WarrantyClauseSelection] = []
    for disposition in unique_dispositions:
        entry = policy_by_scope.get(disposition)
        if entry is None:
            raise ValueError(f"MISSING_WARRANTY_POLICY_FOR_SCOPE:{disposition.value}")
        selections.append(
            WarrantyClauseSelection(
                scope_disposition_code=disposition.value,
                warranty_clause_code=entry.warranty_clause_code,
                warranty_duration_days=entry.warranty_duration_days,
                return_to_base_required=entry.return_to_base_required,
                rendered_clause_text=entry.rendered_clause_text,
                aligned_certificate_clause_text=entry.aligned_certificate_clause_text,
            )
        )
    return tuple(selections)


def route_bill_to_tax_regime(
    *,
    party_graph: CasePartyGraph,
    tax_policy: TaxRegimeRoutingPolicy,
) -> TaxRegimeDetermination:
    """Route tax regime strictly from `ORDERING_BILL_TO` (never `CONSIGNEE_DELIVER_TO`), failing closed if absent."""
    bill_to_party = None
    for party in party_graph.parties:
        if party.party_role is CasePartyRole.ORDERING_BILL_TO:
            bill_to_party = party
            break
    if bill_to_party is None:
        raise ValueError("MISSING_ORDERING_BILL_TO_PARTY")

    seller_country = tax_policy.seller_country_iso2.strip().upper()
    seller_subdivision = tax_policy.seller_subdivision_code.strip().upper()
    bill_to_country = bill_to_party.country_iso2.strip().upper()
    bill_to_subdivision = (bill_to_party.tax_jurisdiction_subdivision_code or "").strip().upper()

    # A blank or malformed country is unknown, not foreign: it must not select the export regime.
    if len(bill_to_country) != 2 or not bill_to_country.isalpha():
        raise ValueError("MISSING_BILL_TO_COUNTRY")
    if bill_to_country != seller_country:
        routed_code = tax_policy.export_zero_rated_regime_code
        rendered_clause = tax_policy.export_zero_rated_clause_text
    elif not bill_to_subdivision:
        raise ValueError("MISSING_BILL_TO_TAX_SUBDIVISION_FOR_DOMESTIC_SUPPLY")
    elif bill_to_subdivision == seller_subdivision:
        routed_code = tax_policy.intra_subdivision_regime_code
        rendered_clause = tax_policy.intra_subdivision_clause_text
    else:
        routed_code = tax_policy.inter_subdivision_regime_code
        rendered_clause = tax_policy.inter_subdivision_clause_text

    return TaxRegimeDetermination(
        seller_country_iso2=seller_country,
        seller_subdivision_code=seller_subdivision,
        bill_to_country_iso2=bill_to_country,
        bill_to_subdivision_code=bill_to_subdivision,
        routed_regime_code=routed_code,
        rendered_tax_clause_text=rendered_clause,
    )


def evaluate_local_agent_suppression(
    *,
    handoff_pointers: tuple[CommercialHandoffClausePointer, ...],
    default_suppress: bool = False,
) -> bool:
    """Return True if any general-terms handoff clause mandates suppressing local-agent footers."""
    return default_suppress or any(ptr.suppress_local_agent_footer for ptr in handoff_pointers)


__all__: tuple[str, ...] = (
    "TaxRegimeRoutingPolicy",
    "WarrantyPolicyEntry",
    "evaluate_local_agent_suppression",
    "route_bill_to_tax_regime",
    "select_scope_tailored_warranty",
)
