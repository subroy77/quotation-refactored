"""Pure Core Market Channel Lenses & Zero-Code Multi-Tenancy (`Q-SS-38` / `Q-DS-20`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 5: System of Compliance x Col 1: In-Engine Pure Symbolic Core (`Track 1`)]
- Is It a Sidecar?: NO (`0` SDKs, `0` floats, `0` Any, `0` stored mutable dicts, `0` tenant/domain strings).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import InitVar, dataclass
from types import MappingProxyType


@dataclass(frozen=True, slots=True)
class TenantBootstrapProfile:
    """Zero-code `Mode I` onboarding record for a new industrial manufacturer tenant (`Q-SS-38 § 3.1`)."""

    tenant_id: str
    tenant_slug: str
    display_name: str
    home_jurisdiction_code: str
    default_market_channel_code: str
    corporate_letterhead_title: str
    active_notary_key_id: str


@dataclass(frozen=True, slots=True)
class MarketChannelLensSpec:
    """Declarative commercial/regulatory channel lens (`Domestic`, `Export`, `Partner OEM`) (`Q-SS-38` / `Q-DS-20`)."""

    channel_code: str
    display_label: str
    allowed_family_codes: frozenset[str]  # Empty or {"*"} means all active families unless in excluded_family_codes
    excluded_family_codes: frozenset[str] = frozenset()
    default_packing_spec_code: str = "STANDARD_DOMESTIC_CORRUGATED"
    default_inspection_plan_code: str = "INTERNAL_QAP_STANDARD"
    default_warranty_months: int = 12
    default_statutory_regime_codes: tuple[str, ...] = ()
    partner_rebrand_prefix_map: tuple[tuple[str, str], ...] = ()
    is_default_channel: bool = False
    required_whitelist_scope_tag: str | None = None
    excluded_scope_tags: tuple[str, ...] = ()
    default_unqualified_ex_jurisdiction: str = "IN_PESO_IS_IEC"
    auto_promote_boiler_jurisdiction: str | None = None
    template_pack_binding_code: str = "ALL_MARKETS"


@dataclass(frozen=True, slots=True)
class EffectiveChannelResolution:
    """Deeply immutable resolved non-price offer defaults (`Buyer RFQ > EPC Consultant > MarketChannelLens`)."""

    channel_code: str
    packing_spec_code: str
    inspection_plan_code: str
    warranty_months: int
    statutory_regime_codes: tuple[str, ...]
    rebranded_model_prefix_pairs: tuple[tuple[str, str], ...] = ()
    rebranded_model_prefix_map: InitVar[Mapping[str, str] | None] = None

    def __post_init__(self, rebranded_model_prefix_map: Mapping[str, str] | None) -> None:
        if isinstance(rebranded_model_prefix_map, Mapping) and not self.rebranded_model_prefix_pairs:
            frozen = tuple(sorted((str(k), str(v)) for k, v in rebranded_model_prefix_map.items()))
            object.__setattr__(self, "rebranded_model_prefix_pairs", frozen)

    @property
    def rebranded_model_prefix_map(self) -> MappingProxyType[str, str]:
        """Read-only view preserving backwards-compatible dict access without storing a mutable `dict`."""
        return MappingProxyType(dict(self.rebranded_model_prefix_pairs))


def is_family_visible_under_market_lens(
    family_code: str,
    lens: MarketChannelLensSpec,
) -> bool:
    """Determines whether `family_code` is quotable under `lens` (`excluded` overrides wildcard `allowed`)."""
    fam_u = family_code.strip().upper()
    if not fam_u:
        return False
    excluded_u = {f.strip().upper() for f in lens.excluded_family_codes if f.strip()}
    if fam_u in excluded_u:
        return False
    allowed_u = {f.strip().upper() for f in lens.allowed_family_codes if f.strip()}
    if not allowed_u or "*" in allowed_u:
        return True
    return fam_u in allowed_u


# Scope tag of a source document that applies to every market (`MarketScopeTag.GLOBAL_ALL`).
ALL_MARKETS_SCOPE_TAG: str = "GLOBAL_ALL"


def lens_filters_by_scope_tag(lens: MarketChannelLensSpec) -> bool:
    """True when `lens` restricts families by the market scope tags of their source documents."""
    if (lens.required_whitelist_scope_tag or "").strip():
        return True
    return any(t.strip() for t in lens.excluded_scope_tags)


def is_family_scope_visible_under_market_lens(
    family_scope_tags: Iterable[str],
    lens: MarketChannelLensSpec,
) -> bool:
    """Scope-tag half of lens visibility (decided 2026-12-17).

    A family carries the market scope tags of the active source documents it was compiled from.
    It is visible when at least one of those tags is accepted by the lens: the tag is not in
    `excluded_scope_tags`, and, when the lens names a `required_whitelist_scope_tag`, the tag is
    that tag or the all-markets tag. A family with no recorded tag counts as all-markets.
    """
    tags = {t.strip().upper() for t in family_scope_tags if t and t.strip()} or {ALL_MARKETS_SCOPE_TAG}
    required = (lens.required_whitelist_scope_tag or "").strip().upper()
    excluded = {t.strip().upper() for t in lens.excluded_scope_tags if t.strip()}
    for tag in tags:
        if tag in excluded:
            continue
        if not required or tag == required or tag == ALL_MARKETS_SCOPE_TAG:
            return True
    return False


def apply_partner_model_prefix_rebrand(
    canonical_model_code: str,
    lens: MarketChannelLensSpec,
) -> str:
    """Applies OEM white-label model-prefix substitution without mutating ontology ASTs."""
    code_clean = canonical_model_code.strip()
    for internal_prefix, partner_prefix in lens.partner_rebrand_prefix_map:
        src_p = internal_prefix.strip()
        dst_p = partner_prefix.strip()
        if not src_p or not dst_p:
            continue
        if code_clean.upper() == src_p.upper():
            return dst_p
        if code_clean.upper().startswith(src_p.upper() + "-"):
            return dst_p + code_clean[len(src_p) :]
    return code_clean


def resolve_effective_quote_channel_defaults(
    *,
    lens: MarketChannelLensSpec,
    epc_consultant_overrides: Mapping[str, object] | None = None,
    buyer_rfq_explicit_overrides: Mapping[str, object] | None = None,
) -> EffectiveChannelResolution:
    """Resolves `Buyer RFQ > EPC Consultant > MarketChannelLens` precedence (`Q-SS-38 § 2.3`)."""
    epc = epc_consultant_overrides or {}
    rfq = buyer_rfq_explicit_overrides or {}

    packing = str(
        rfq.get("packing_spec_code")
        or epc.get("packing_spec_code")
        or lens.default_packing_spec_code
    )
    inspection = str(
        rfq.get("inspection_plan_code")
        or epc.get("inspection_plan_code")
        or lens.default_inspection_plan_code
    )
    warranty_raw = (
        rfq.get("warranty_months")
        if rfq.get("warranty_months") is not None
        else (
            epc.get("warranty_months")
            if epc.get("warranty_months") is not None
            else lens.default_warranty_months
        )
    )
    warranty = int(str(warranty_raw))

    stat_codes = list(lens.default_statutory_regime_codes)
    for extra_src in (epc.get("statutory_regime_codes"), rfq.get("statutory_regime_codes")):
        if isinstance(extra_src, (list, tuple)):
            for item in extra_src:
                tok = str(item).strip().upper()
                if tok and tok not in stat_codes:
                    stat_codes.append(tok)

    rebrand_pairs = tuple(
        sorted(
            (k.strip().upper(), v.strip())
            for k, v in lens.partner_rebrand_prefix_map
            if k.strip() and v.strip()
        )
    )
    return EffectiveChannelResolution(
        channel_code=lens.channel_code,
        packing_spec_code=packing,
        inspection_plan_code=inspection,
        warranty_months=warranty,
        statutory_regime_codes=tuple(stat_codes),
        rebranded_model_prefix_pairs=rebrand_pairs,
    )


__all__ = [
    "EffectiveChannelResolution",
    "MarketChannelLensSpec",
    "TenantBootstrapProfile",
    "apply_partner_model_prefix_rebrand",
    "ALL_MARKETS_SCOPE_TAG",
    "is_family_scope_visible_under_market_lens",
    "is_family_visible_under_market_lens",
    "lens_filters_by_scope_tag",
    "resolve_effective_quote_channel_defaults",
]
