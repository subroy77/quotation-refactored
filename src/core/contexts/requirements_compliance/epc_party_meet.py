"""Ring 2 Bounded Context: Four-Party EPC Strictest-Safety Meet & Dual-Date Cert Validity (`Q-DS-07`).

Pure Python 3.12 monotone safety-meet algebra and injected-clock certificate expiry evaluator
(`0` SDKs, `0` floats, `0` `math`, `0` `Any`, `0` ambient clock, `0` lateral context imports).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from src.core.shared_kernel.compliance_precedence_contracts import (
    CasePartyGraph,
    CasePartyNode,
    CasePartyRole,
    CertificateMetadataProjection,
    CertificateSpeciesKind,
    CertificateValidityCheckResult,
    CertificateValidityStatus,
)


def _validate_optional_decimal(name: str, val: Decimal | None) -> None:
    if val is not None and (not isinstance(val, Decimal) or not val.is_finite()):
        raise ValueError(f"EPC_MEET_NON_FINITE_DECIMAL:{name}")


def resolve_epc_strictest_safety_meet(
    *,
    leaf_c2_bound: Decimal | None,
    explicit_buyer_bound: Decimal | None,
    end_user_bound: Decimal | None,
    consultant_bound: Decimal | None,
    channel_lens_bound: Decimal | None,
    house_pref_bound: Decimal | None,
    strictest_is_max: bool = True,
) -> tuple[Decimal | None, str]:
    """Resolve bound precedence: Leaf C2 > Explicit Buyer > (End-User ⊓ Consultant) > ChannelLens > House."""
    _validate_optional_decimal("leaf_c2_bound", leaf_c2_bound)
    _validate_optional_decimal("explicit_buyer_bound", explicit_buyer_bound)
    _validate_optional_decimal("end_user_bound", end_user_bound)
    _validate_optional_decimal("consultant_bound", consultant_bound)
    _validate_optional_decimal("channel_lens_bound", channel_lens_bound)
    _validate_optional_decimal("house_pref_bound", house_pref_bound)

    if leaf_c2_bound is not None:
        return (leaf_c2_bound, "LEAF_C2_HARD_SAFETY")
    if explicit_buyer_bound is not None:
        return (explicit_buyer_bound, "EXPLICIT_BUYER")
    if end_user_bound is not None and consultant_bound is not None:
        meet_val = (
            max(end_user_bound, consultant_bound)
            if strictest_is_max
            else min(end_user_bound, consultant_bound)
        )
        return (meet_val, "END_USER_CONSULTANT_MEET")
    if end_user_bound is not None:
        return (end_user_bound, "END_USER_OWNER")
    if consultant_bound is not None:
        return (consultant_bound, "CONSULTANT_PMC")
    if channel_lens_bound is not None:
        return (channel_lens_bound, "MARKET_CHANNEL_LENS")
    if house_pref_bound is not None:
        return (house_pref_bound, "HOUSE_PREFERENCE")
    return (None, "UNSPECIFIED")


def evaluate_certificate_dual_date_validity(
    *,
    cert: CertificateMetadataProjection | None,
    required_species: CertificateSpeciesKind,
    required_scheme_code: str | None,
    evaluation_date_utc: date,
    quote_valid_until_date: date,
    expiry_warning_window_days: int = 60,
) -> CertificateValidityCheckResult:
    """Evaluate dual-date certificate validity purely from injected dates (zero ambient clock)."""
    if (
        isinstance(expiry_warning_window_days, bool)
        or not isinstance(expiry_warning_window_days, int)
        or expiry_warning_window_days < 0
    ):
        raise ValueError("EXPIRY_WARNING_WINDOW_DAYS_INVALID")

    if cert is None:
        return CertificateValidityCheckResult(
            cert_id=None,
            certificate_species=required_species,
            scheme_code=required_scheme_code,
            status=CertificateValidityStatus.RED_EXPIRED_OR_MISSING,
            days_remaining_from_evaluation=None,
            days_margin_past_quote_validity=None,
        )

    scheme_mismatch = (
        required_scheme_code is not None
        and (cert.scheme_code or "").strip().upper() != required_scheme_code.strip().upper()
    )
    if (
        cert.certificate_species is not required_species
        or scheme_mismatch
        or cert.lifecycle_status.strip().upper() != "ACTIVE"
        or evaluation_date_utc < cert.valid_from_date
    ):
        return CertificateValidityCheckResult(
            cert_id=cert.cert_id,
            certificate_species=cert.certificate_species,
            scheme_code=cert.scheme_code,
            status=CertificateValidityStatus.RED_EXPIRED_OR_MISSING,
            days_remaining_from_evaluation=None,
            days_margin_past_quote_validity=None,
        )

    if cert.valid_until_date is None:
        return CertificateValidityCheckResult(
            cert_id=cert.cert_id,
            certificate_species=cert.certificate_species,
            scheme_code=cert.scheme_code,
            status=CertificateValidityStatus.GREEN_ACTIVE_CLEAR,
            days_remaining_from_evaluation=None,
            days_margin_past_quote_validity=None,
        )

    days_from_eval = (cert.valid_until_date - evaluation_date_utc).days
    days_past_quote = (cert.valid_until_date - quote_valid_until_date).days

    if evaluation_date_utc > cert.valid_until_date:
        status = CertificateValidityStatus.RED_EXPIRED_OR_MISSING
    elif cert.valid_until_date < quote_valid_until_date:
        status = CertificateValidityStatus.RED_EXPIRES_BEFORE_QUOTE_VALIDITY
    elif 0 <= days_past_quote <= expiry_warning_window_days:
        status = CertificateValidityStatus.AMBER_EXPIRING_SOON
    else:
        status = CertificateValidityStatus.GREEN_ACTIVE_CLEAR

    return CertificateValidityCheckResult(
        cert_id=cert.cert_id,
        certificate_species=cert.certificate_species,
        scheme_code=cert.scheme_code,
        status=status,
        days_remaining_from_evaluation=days_from_eval,
        days_margin_past_quote_validity=days_past_quote,
    )


def get_party_by_role(graph: CasePartyGraph, role: CasePartyRole) -> CasePartyNode | None:
    """Return the party node bound to `role` inside a four-party EPC graph, if present."""
    for party in graph.parties:
        if party.party_role is role:
            return party
    return None


__all__: tuple[str, ...] = (
    "evaluate_certificate_dual_date_validity",
    "get_party_by_role",
    "resolve_epc_strictest_safety_meet",
)
