"""Pure Core Hexagon Corporate Output Template Contracts & Check C8 Verifier (`Q-SS-11` / `CA-08` / `Q-DS-20`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 5: System of Compliance x Col 1: Pure In-Engine Symbolic Kernel (`0` SDK Imports, `0` Floats, `0` Any, `0` Stored Mutable Dicts, `0` Tenant Nouns)]
- Is It a Sidecar?: NO (`100%` pure Python stdlib domain contracts enforced by `FG-01` & `FG-09`).

Core Invariants:
1. Two-Tier Fallback Stationery Resolution (`TIER_1_STEWARD_UPLOADED_WORM_ASSET ▷ TIER_2_BUILT_IN_CANONICAL_PACK`):
   Empty corporate stationery folders on Day 1 never block proposal issuance; Steward-uploaded WORM assets
   override built-in canonical stationery without Python code changes (`INV-2.5`).
2. Compile-Time `Check C8` Mandatory 6-Anchor Safety Proof (`CA-08.4` + `Q-SS-11` aliases):
   Proves every active technical offer `.docx` and `ISA-20` `.html` template exposes all `6` non-hidden safety,
   uncertainty, clarification, statutory-cert, v1-scope-exclusion, and WORM-Merkle audit anchors before sealing.
3. Wall 1 Enforcement (`DEFERRED_COMMERCIAL_BOQ_DOCX`): Commercial pricing stationery remains explicitly parked
   while `pricing_in_scope = False` (compatibility alias `PHASE2_COMMERCIAL_BOQ_DOCX` leased under
   `LEASE-HB02-DEFERRED-BOQ-SLOT-ALIAS`, `expires_at_epoch="epoch_0015"`).
4. OWASP Spreadsheet Cell Neutralization (`escape_spreadsheet_formula_cell`): Neutralizes `= + - @ \\t \\r`
   prefixes before any untrusted text enters `.xlsx` output or EPC buyer turnaround sheets.
5. `ADV-SS-02` Multi-Channel Binding Scope (`LEASE-ADV-SS-02-LEGACY-SCOPE-ALIAS`, `expires_at_epoch="epoch_0015"`):
   Accepts canonical `MarketProfileScope` enum values or `^[A-Z0-9][A-Z0-9_]{1,47}$` channel binding codes
   with deeply immutable composite `(lens_binding_code, slot_role)` manifest storage.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import InitVar, dataclass
from enum import StrEnum
import hashlib
import json
import re
from types import MappingProxyType

MAX_TEMPLATE_ARCHIVE_BYTES: int = 15 * 1024 * 1024      # 15 MiB compressed ceiling (CA-08.2 / 017.sql)
MAX_TEMPLATE_UNCOMPRESSED_BYTES: int = 60 * 1024 * 1024 # 60 MiB uncompressed bomb ceiling
MAX_TEMPLATE_HTML_BYTES: int = 2 * 1024 * 1024          # 2 MiB paged-HTML ceiling
MAX_ZIP_COMPRESSION_RATIO: int = 100
MAX_OUTBOX_PAYLOAD_BYTES: int = 32_768

SUPPLY_WORM_TEMPLATES_CONTAINER: str = "supply-worm-templates"
TEMPLATE_SLOT_TOKEN_RE = re.compile(r"\{\{\s*SLOT\s*:\s*([A-Za-z0-9_]+)\s*\}\}")
CANONICAL_CHANNEL_BINDING_CODE_RE = re.compile(r"\A[A-Z0-9][A-Z0-9_]{1,47}\Z", re.ASCII)
_SHA256_HEX_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_FLAT_WORM_TEMPLATE_URI_RE = re.compile(r"\Ablob://supply-worm-templates/[0-9a-f]{64}\Z", re.ASCII)

type JsonScalar = str | int | bool | None
type JsonValue = JsonScalar | list[JsonValue] | dict[str, JsonValue]


class TemplateArtifactSlot(StrEnum):
    """Canonical corporate output stationery slots bound into a Cartridge Template Pack."""

    TECH_OFFER_LETTERHEAD_DOCX = "TECH_OFFER_LETTERHEAD_DOCX"
    ISA20_DATASHEET_PAGED_HTML = "ISA20_DATASHEET_PAGED_HTML"
    STANDARD_QAP_ANNEXURE_DOCX = "STANDARD_QAP_ANNEXURE_DOCX"
    MASTER_SCHEDULE_AND_TQ_XLSX = "MASTER_SCHEDULE_AND_TQ_XLSX"
    DEFERRED_COMMERCIAL_BOQ_DOCX = "PHASE2_COMMERCIAL_BOQ_DOCX"
    # LEASE-HB02-DEFERRED-BOQ-SLOT-ALIAS (expires_at_epoch="epoch_0015"): value-alias preserving sealed 017.sql & test_ca08
    PHASE2_COMMERCIAL_BOQ_DOCX = "PHASE2_COMMERCIAL_BOQ_DOCX"


class TemplateResolutionTier(StrEnum):
    """Two-tier resolution hierarchy: Steward WORM upload supersedes Day-1 built-in canonical pack."""

    TIER_1_STEWARD_UPLOADED_WORM_ASSET = "TIER_1_STEWARD_UPLOADED_WORM_ASSET"
    TIER_2_BUILT_IN_CANONICAL_PACK = "TIER_2_BUILT_IN_CANONICAL_PACK"


class MarketProfileScope(StrEnum):
    """Channel/region stationery scope (`Q-SS-11` / `Q-SS-38` / `Q-DS-20`)."""

    ALL_MARKETS = "ALL_MARKETS"
    DOMESTIC_INDIA = "DOMESTIC_INDIA"
    EXPORT_INTERNATIONAL = "EXPORT_INTERNATIONAL"


def _scope_str(scope: MarketProfileScope | str) -> str:
    raw = scope.value if isinstance(scope, MarketProfileScope) else str(scope)
    norm = raw.strip().upper()
    if not CANONICAL_CHANNEL_BINDING_CODE_RE.fullmatch(norm):
        raise ValueError(f"INVALID_MARKET_CHANNEL_BINDING_CODE:{scope!r}")
    return norm


def normalize_channel_binding_scope(
    scope: MarketProfileScope | str,
    *,
    default_domestic_binding_code: str = "ALL_MARKETS",
) -> str:
    """ACL normalizer (`LEASE-ADV-SS-02-LEGACY-SCOPE-ALIAS`, `expires_at_epoch="epoch_0015"`).

    Maps sealed `017.sql`-era `'EXPORT_INTERNATIONAL'` <-> `'EXPORT_OVERSEAS'` and `'DOMESTIC_DEFAULT'`
    to the caller-provided tenant default binding code while passing valid `^[A-Z0-9][A-Z0-9_]{1,47}$` codes cleanly.
    """
    norm = _scope_str(scope)
    if norm == "EXPORT_INTERNATIONAL":
        return "EXPORT_OVERSEAS"
    if norm == "DOMESTIC_DEFAULT":
        return _scope_str(default_domestic_binding_code)
    return norm


class MandatorySafetyAnchorSlot(StrEnum):
    """All `6` mandatory visible safety, epistemic, scope & WORM anchors verified by `Check C8` (`CA-08.4`)."""

    SAFETY_VETO_OR_AMBER_BANNER = "safety_veto_or_amber_banner"
    PINPOINT_TQ_SCHEDULE = "pinpoint_tq_schedule"
    STATUTORY_CERT_CITATIONS = "statutory_cert_citations"
    EPISTEMIC_SPECIFY_OR_O_FLAGS = "epistemic_specify_or_o_flags"
    V1_PRICING_SCOPE_EXCLUSION_NOTICE = "v1_pricing_scope_exclusion_notice"
    CARTRIDGE_WORM_MERKLE_FOOTER = "cartridge_worm_merkle_footer"


MANDATORY_SAFETY_ANCHOR_LABELS: Mapping[MandatorySafetyAnchorSlot, str] = MappingProxyType(
    {
        MandatorySafetyAnchorSlot.SAFETY_VETO_OR_AMBER_BANNER: "Safety Veto & Amber Warrant Banner",
        MandatorySafetyAnchorSlot.PINPOINT_TQ_SCHEDULE: "Pinpoint Technical Query (TQ) & Hold Schedule",
        MandatorySafetyAnchorSlot.STATUTORY_CERT_CITATIONS: "Statutory Certificate & Compliance Citations",
        MandatorySafetyAnchorSlot.EPISTEMIC_SPECIFY_OR_O_FLAGS: "Epistemic 'Specify' & Open-World 'O' Flags",
        MandatorySafetyAnchorSlot.V1_PRICING_SCOPE_EXCLUSION_NOTICE: "v1 Technical-Only Scope Exclusion Notice (Wall 1)",
        MandatorySafetyAnchorSlot.CARTRIDGE_WORM_MERKLE_FOOTER: "Cartridge Epoch & WORM Hash-Chain Audit Footer",
    }
)

MANDATORY_SAFETY_ANCHOR_DESCRIPTIONS: Mapping[MandatorySafetyAnchorSlot, str] = MappingProxyType(
    {
        MandatorySafetyAnchorSlot.SAFETY_VETO_OR_AMBER_BANNER: (
            "Displays corrosion, pressure-temperature, or buyer-material warrant warnings prominently so no "
            "safety disclaimer can silently vanish during letterhead edits."
        ),
        MandatorySafetyAnchorSlot.PINPOINT_TQ_SCHEDULE: (
            "Lists every unresolved engineering clarification (TQ) and assumption the buyer must confirm "
            "before placing a Purchase Order."
        ),
        MandatorySafetyAnchorSlot.STATUTORY_CERT_CITATIONS: (
            "Binds hazardous-area, boiler, and pressure-code certificate numbers and validity status onto the offer."
        ),
        MandatorySafetyAnchorSlot.EPISTEMIC_SPECIFY_OR_O_FLAGS: (
            "Preserves explicit 'Specify' abstentions and open-world 'O' custom-engineering flags (Wall 3 — zero guessing)."
        ),
        MandatorySafetyAnchorSlot.V1_PRICING_SCOPE_EXCLUSION_NOTICE: (
            "States explicitly that commercial pricing is quoted separately outside the v1 technical offer (Wall 1)."
        ),
        MandatorySafetyAnchorSlot.CARTRIDGE_WORM_MERKLE_FOOTER: (
            "Stamps the pinned rulebook Merkle root and WORM snapshot SHA-256 on every page for 7-year audit replay."
        ),
    }
)

_ANCHOR_ALIAS_MAP: Mapping[str, tuple[MandatorySafetyAnchorSlot, ...]] = MappingProxyType(
    {
        "safety_veto_or_amber_banner": (MandatorySafetyAnchorSlot.SAFETY_VETO_OR_AMBER_BANNER,),
        "pinpoint_tq_schedule": (MandatorySafetyAnchorSlot.PINPOINT_TQ_SCHEDULE,),
        "statutory_cert_citations": (MandatorySafetyAnchorSlot.STATUTORY_CERT_CITATIONS,),
        "epistemic_specify_or_o_flags": (MandatorySafetyAnchorSlot.EPISTEMIC_SPECIFY_OR_O_FLAGS,),
        "v1_pricing_scope_exclusion_notice": (MandatorySafetyAnchorSlot.V1_PRICING_SCOPE_EXCLUSION_NOTICE,),
        "cartridge_worm_merkle_footer": (MandatorySafetyAnchorSlot.CARTRIDGE_WORM_MERKLE_FOOTER,),
        "amber_warrant_and_assumption_banner": (MandatorySafetyAnchorSlot.SAFETY_VETO_OR_AMBER_BANNER,),
        "amber_safety_warning_banner": (MandatorySafetyAnchorSlot.SAFETY_VETO_OR_AMBER_BANNER,),
        "pinpoint_tq_and_hold_schedule": (MandatorySafetyAnchorSlot.PINPOINT_TQ_SCHEDULE,),
        "statutory_cert_and_ibr_pedigree_block": (MandatorySafetyAnchorSlot.STATUTORY_CERT_CITATIONS,),
        "spec_cluster_and_tag_repeat": (MandatorySafetyAnchorSlot.EPISTEMIC_SPECIFY_OR_O_FLAGS,),
        "commercial_scope_and_worm_sha256_footer": (
            MandatorySafetyAnchorSlot.V1_PRICING_SCOPE_EXCLUSION_NOTICE,
            MandatorySafetyAnchorSlot.CARTRIDGE_WORM_MERKLE_FOOTER,
        ),
        "worm_hash_footer": (MandatorySafetyAnchorSlot.CARTRIDGE_WORM_MERKLE_FOOTER,),
    }
)

EXPECTED_MEDIA_TYPE_BY_SLOT: Mapping[TemplateArtifactSlot, str] = MappingProxyType(
    {
        TemplateArtifactSlot.TECH_OFFER_LETTERHEAD_DOCX: (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
        TemplateArtifactSlot.ISA20_DATASHEET_PAGED_HTML: "text/html; charset=utf-8",
        TemplateArtifactSlot.STANDARD_QAP_ANNEXURE_DOCX: (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
        TemplateArtifactSlot.MASTER_SCHEDULE_AND_TQ_XLSX: (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
        TemplateArtifactSlot.DEFERRED_COMMERCIAL_BOQ_DOCX: (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
    }
)

EXPECTED_EXTENSION_BY_SLOT: Mapping[TemplateArtifactSlot, str] = MappingProxyType(
    {
        TemplateArtifactSlot.TECH_OFFER_LETTERHEAD_DOCX: ".docx",
        TemplateArtifactSlot.ISA20_DATASHEET_PAGED_HTML: ".html",
        TemplateArtifactSlot.STANDARD_QAP_ANNEXURE_DOCX: ".docx",
        TemplateArtifactSlot.MASTER_SCHEDULE_AND_TQ_XLSX: ".xlsx",
        TemplateArtifactSlot.DEFERRED_COMMERCIAL_BOQ_DOCX: ".docx",
    }
)

CHECK_C8_ENFORCED_SLOTS: frozenset[TemplateArtifactSlot] = frozenset(
    {
        TemplateArtifactSlot.TECH_OFFER_LETTERHEAD_DOCX,
        TemplateArtifactSlot.ISA20_DATASHEET_PAGED_HTML,
    }
)


def normalize_anchor_slot_name(raw_token: str) -> tuple[MandatorySafetyAnchorSlot, ...]:
    """Resolves a raw `{{SLOT:...}}` or `<w:tag w:val="SLOT:..."/>` token to canonical `Check C8` safety anchor(s)."""
    cleaned = (raw_token or "").strip()
    if cleaned.upper().startswith("SLOT:"):
        cleaned = cleaned[5:].strip()
    return _ANCHOR_ALIAS_MAP.get(cleaned.lower(), ())


def canonicalize_detected_safety_anchors(
    detected_anchor_slots: frozenset[str] | tuple[str, ...] | set[str],
) -> frozenset[str]:
    """Maps raw detected placeholder tokens to the canonical set of `MandatorySafetyAnchorSlot` values."""
    out: set[str] = set()
    for raw in detected_anchor_slots:
        for anchor in normalize_anchor_slot_name(raw):
            out.add(anchor.value)
    return frozenset(out)


def escape_spreadsheet_formula_cell(value: object) -> str:
    """OWASP CSV/Excel Formula-Injection neutralizer (`=`, `+`, `-`, `@`, `\\t`, `\\r` prefixed with `'`)."""
    text = str(value if value is not None else "")
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


def build_flat_worm_template_uri(asset_sha256: str) -> str:
    """Constructs the `004.sql` & `017.sql` flat Claim-Check URI `blob://supply-worm-templates/{sha256}`."""
    norm = (asset_sha256 or "").strip().lower()
    if not _SHA256_HEX_RE.fullmatch(norm):
        raise ValueError(f"Invalid 64-hex SHA-256 digest: '{asset_sha256}'.")
    return f"blob://{SUPPLY_WORM_TEMPLATES_CONTAINER}/{norm}"


def is_valid_flat_worm_template_uri(uri: str) -> bool:
    return bool(_FLAT_WORM_TEMPLATE_URI_RE.fullmatch((uri or "").strip()))


@dataclass(frozen=True, slots=True)
class CoalescedPlaceholderRecord:
    """Auditable trace of a placeholder discovered/healed during `Stage W2` sanitization."""

    raw_token: str
    canonical_anchors: tuple[str, ...]
    location_part: str
    was_split_across_runs: bool = False
    is_hidden_violation: bool = False
    hidden_reason: str | None = None

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "raw_token": self.raw_token,
            "canonical_anchors": list(self.canonical_anchors),
            "location_part": self.location_part,
            "was_split_across_runs": self.was_split_across_runs,
            "is_hidden_violation": self.is_hidden_violation,
            "hidden_reason": self.hidden_reason,
        }


@dataclass(frozen=True, slots=True)
class TemplateSanitizationVerdict:
    """Deterministic outcome of `OpenXmlTemplateSanitizerGate` (`Stage W2`, `0` OCR calls)."""

    is_safe: bool
    template_slot_role: TemplateArtifactSlot
    media_type: str
    sanitized_bytes: bytes | None
    asset_sha256: str | None
    size_bytes: int
    detected_anchor_slots: frozenset[str]
    canonical_safety_anchors: frozenset[str]
    hidden_anchor_violations: tuple[str, ...]
    coalesced_placeholders: tuple[CoalescedPlaceholderRecord, ...]
    rejection_reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CorporateTemplateAssetDescriptor:
    """Immutable metadata descriptor for one corporate stationery asset (`Tier 1` or `Tier 2`)."""

    template_asset_id: str
    template_slot_role: TemplateArtifactSlot
    tier_kind: TemplateResolutionTier
    original_filename: str
    media_type: str
    asset_sha256: str
    size_bytes: int
    worm_blob_uri: str
    detected_anchor_slots: frozenset[str]
    coalesced_placeholders: tuple[CoalescedPlaceholderRecord, ...] = ()
    worm_blob_version_id: str | None = None
    market_profile_scope: MarketProfileScope | str = MarketProfileScope.ALL_MARKETS
    uploaded_by_display: str = "System Built-In Canonical Pack"
    created_at_utc: str = ""
    worm_governance_event_id: str | None = None

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "template_asset_id": self.template_asset_id,
            "template_slot_role": self.template_slot_role.value,
            "tier_kind": self.tier_kind.value,
            "original_filename": self.original_filename,
            "media_type": self.media_type,
            "asset_sha256": self.asset_sha256,
            "size_bytes": self.size_bytes,
            "worm_blob_uri": self.worm_blob_uri,
            "worm_blob_version_id": self.worm_blob_version_id,
            "detected_anchor_slots": sorted(self.detected_anchor_slots),
            "canonical_safety_anchors": sorted(canonicalize_detected_safety_anchors(self.detected_anchor_slots)),
            "coalesced_placeholders": [p.to_dict() for p in self.coalesced_placeholders],
            "market_profile_scope": _scope_str(self.market_profile_scope),
            "uploaded_by_display": self.uploaded_by_display,
            "created_at_utc": self.created_at_utc,
            "worm_governance_event_id": self.worm_governance_event_id,
        }


@dataclass(frozen=True, slots=True)
class CompositeTemplateSlotEntry:
    """Deeply immutable composite `(lens_binding_code, slot_role)` binding inside a template pack (`Q-DS-20`)."""

    lens_binding_code: str
    slot_role: TemplateArtifactSlot
    descriptor: CorporateTemplateAssetDescriptor

    def __post_init__(self) -> None:
        object.__setattr__(self, "lens_binding_code", _scope_str(self.lens_binding_code))


@dataclass(frozen=True, slots=True)
class CheckC8SlotAuditItem:
    """Per-anchor audit row surfaced in `Screen 5B` `Check C8` safety-anchor checklist."""

    anchor_key: str
    display_label: str
    description: str
    present_in_docx: bool
    present_in_html: bool
    hidden_violation: bool
    status: str  # "PASS" | "MISSING" | "HIDDEN_VIOLATION"

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "anchor_key": self.anchor_key,
            "display_label": self.display_label,
            "description": self.description,
            "present_in_docx": self.present_in_docx,
            "present_in_html": self.present_in_html,
            "hidden_violation": self.hidden_violation,
            "status": self.status,
        }


@dataclass(frozen=True, slots=True)
class CheckC8VerificationReport:
    """Compile-time `Check C8` safety-anchor proof (`6/6` mandatory visible slots)."""

    passed: bool
    verified_anchor_count: int
    required_anchor_count: int
    items: tuple[CheckC8SlotAuditItem, ...]
    diagnostics: tuple[str, ...]
    pricing_in_scope: bool = False

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "passed": self.passed,
            "verified_anchor_count": self.verified_anchor_count,
            "required_anchor_count": self.required_anchor_count,
            "pricing_in_scope": self.pricing_in_scope,
            "items": [i.to_dict() for i in self.items],
            "diagnostics": list(self.diagnostics),
        }


@dataclass(frozen=True, slots=True)
class CorporateTemplatePackManifest:
    """Merkle-ready deeply immutable corporate stationery pack manifest hashed into `leaf_policy_sha256` (`Q-SS-11` / `Q-DS-20`)."""

    schema_version: str
    tenant_id: str
    market_profile_scope: MarketProfileScope | str
    composite_slot_entries: tuple[CompositeTemplateSlotEntry, ...] = ()
    active_slots: InitVar[Mapping[TemplateArtifactSlot, CorporateTemplateAssetDescriptor] | None] = None

    def __post_init__(
        self,
        active_slots: Mapping[TemplateArtifactSlot, CorporateTemplateAssetDescriptor] | None,
    ) -> None:
        scope_code = _scope_str(self.market_profile_scope)
        if isinstance(active_slots, Mapping) and not self.composite_slot_entries:
            frozen_entries = tuple(
                CompositeTemplateSlotEntry(
                    lens_binding_code=scope_code,
                    slot_role=slot,
                    descriptor=desc,
                )
                for slot, desc in sorted(active_slots.items(), key=lambda kv: kv[0].value)
            )
            object.__setattr__(self, "composite_slot_entries", frozen_entries)

    @property
    def active_slots(self) -> MappingProxyType[TemplateArtifactSlot, CorporateTemplateAssetDescriptor]:
        """Read-only per-slot view for `self.market_profile_scope` with `ALL_MARKETS` fallback (`0` mutable dict)."""
        scope_code = _scope_str(self.market_profile_scope)
        resolved: dict[TemplateArtifactSlot, CorporateTemplateAssetDescriptor] = {}
        for entry in self.composite_slot_entries:
            if entry.lens_binding_code == MarketProfileScope.ALL_MARKETS.value and entry.slot_role not in resolved:
                resolved[entry.slot_role] = entry.descriptor
        for entry in self.composite_slot_entries:
            if entry.lens_binding_code == scope_code:
                resolved[entry.slot_role] = entry.descriptor
        if not resolved:
            for entry in self.composite_slot_entries:
                resolved[entry.slot_role] = entry.descriptor
        return MappingProxyType(resolved)

    def resolve_slot_for_lens(
        self,
        lens_binding_code: MarketProfileScope | str,
        slot_role: TemplateArtifactSlot,
    ) -> CorporateTemplateAssetDescriptor | None:
        """Resolves `(lens_binding_code, slot_role)` with deterministic fallback to `(ALL_MARKETS, slot_role)`."""
        lens_code = _scope_str(lens_binding_code)
        fallback_all: CorporateTemplateAssetDescriptor | None = None
        for entry in self.composite_slot_entries:
            if entry.slot_role is not slot_role:
                continue
            if entry.lens_binding_code == lens_code:
                return entry.descriptor
            if entry.lens_binding_code == MarketProfileScope.ALL_MARKETS.value:
                fallback_all = entry.descriptor
        return fallback_all

    def canonical_payload_dict(self) -> dict[str, JsonValue]:
        active = self.active_slots
        return {
            "schema_version": self.schema_version,
            "tenant_id": self.tenant_id,
            "market_profile_scope": _scope_str(self.market_profile_scope),
            "active_slots": {
                slot.value: {
                    "tier_kind": desc.tier_kind.value,
                    "asset_sha256": desc.asset_sha256,
                    "worm_blob_uri": desc.worm_blob_uri,
                    "media_type": desc.media_type,
                    "detected_anchor_slots": sorted(desc.detected_anchor_slots),
                    "market_profile_scope": _scope_str(desc.market_profile_scope),
                }
                for slot, desc in sorted(active.items(), key=lambda kv: kv[0].value)
            },
        }

    def canonical_sha256(self) -> str:
        raw = json.dumps(self.canonical_payload_dict(), sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def to_dict(self) -> dict[str, JsonValue]:
        active = self.active_slots
        return {
            "schema_version": self.schema_version,
            "tenant_id": self.tenant_id,
            "market_profile_scope": _scope_str(self.market_profile_scope),
            "pack_sha256": self.canonical_sha256(),
            "active_slots": {
                slot.value: desc.to_dict()
                for slot, desc in sorted(active.items(), key=lambda kv: kv[0].value)
            },
        }


@dataclass(frozen=True, slots=True)
class TemplatePackBindingRecord:
    """Persisted or default-resolved corporate template pack binding (`migrations/017` + `060`)."""

    pack_binding_id: str
    tenant_id: str
    build_id: str | None
    cartridge_epoch_sha: str | None
    market_profile_scope: MarketProfileScope | str
    is_active_draft: bool
    manifest: CorporateTemplatePackManifest
    pack_sha256: str
    check_c8_report: CheckC8VerificationReport
    check_c8_verified_at_utc: str
    bound_by_display: str
    worm_governance_event_id: str | None = None

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "pack_binding_id": self.pack_binding_id,
            "tenant_id": self.tenant_id,
            "build_id": self.build_id,
            "cartridge_epoch_sha": self.cartridge_epoch_sha,
            "market_profile_scope": _scope_str(self.market_profile_scope),
            "is_active_draft": self.is_active_draft,
            "pack_sha256": self.pack_sha256,
            "check_c8_verified_at_utc": self.check_c8_verified_at_utc,
            "bound_by_display": self.bound_by_display,
            "worm_governance_event_id": self.worm_governance_event_id,
            "manifest": self.manifest.to_dict(),
            "check_c8_report": self.check_c8_report.to_dict(),
        }


@dataclass(frozen=True, slots=True)
class BuyerTurnaroundCellMapping:
    """Single explicitly mapped vendor-response cell for Demand-Side EPC / Ariba `.xlsx` turnaround filling."""

    sheet_name: str
    cell_coord: str
    value: object
    provenance_note: str = ""


@dataclass(frozen=True, slots=True)
class BuyerTurnaroundCellAuditEntry:
    """Per-cell provenance receipt emitted for every filled cell in an EPC / Ariba buyer workbook."""

    sheet_name: str
    cell_coord: str
    value_kind: str  # "INT" | "DECIMAL" | "FLOAT" | "STR" | "EMPTY"
    owasp_escaped: bool
    provenance_note: str = ""

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "sheet_name": self.sheet_name,
            "cell_coord": self.cell_coord,
            "value_kind": self.value_kind,
            "owasp_escaped": self.owasp_escaped,
            "provenance_note": self.provenance_note,
        }


@dataclass(frozen=True, slots=True)
class BuyerTurnaroundFillReport:
    """Deterministic audit receipt emitted by `BuyerTurnaroundSheetFillerPort` (`Q-SS-11 § 2.6`)."""

    filled_cells_count: int
    preserved_formula_cells_count: int
    owasp_escaped_cells_count: int
    sheet_names: tuple[str, ...]
    output_sha256: str
    cell_audit_log: tuple[BuyerTurnaroundCellAuditEntry, ...] = ()


def verify_single_template_asset_check_c8(
    template_slot_role: TemplateArtifactSlot,
    detected_anchor_slots: frozenset[str],
    hidden_anchor_violations: tuple[str, ...] = (),
) -> CheckC8VerificationReport:
    """Verifies a single uploaded template asset against all `6` visible `Check C8` safety anchors (`CA-08.4`)."""
    if template_slot_role not in CHECK_C8_ENFORCED_SLOTS:
        return CheckC8VerificationReport(
            passed=len(hidden_anchor_violations) == 0,
            verified_anchor_count=len(MandatorySafetyAnchorSlot),
            required_anchor_count=len(MandatorySafetyAnchorSlot),
            items=(),
            diagnostics=hidden_anchor_violations,
            pricing_in_scope=False,
        )

    canonical_found = canonicalize_detected_safety_anchors(detected_anchor_slots)
    hidden_canon: set[str] = set()
    for h_msg in hidden_anchor_violations:
        low_msg = h_msg.lower()
        for slot in MandatorySafetyAnchorSlot:
            if slot.value in low_msg:
                hidden_canon.add(slot.value)

    diagnostics: list[str] = list(hidden_anchor_violations)
    items: list[CheckC8SlotAuditItem] = []
    verified = 0
    is_docx = template_slot_role is TemplateArtifactSlot.TECH_OFFER_LETTERHEAD_DOCX
    is_html = template_slot_role is TemplateArtifactSlot.ISA20_DATASHEET_PAGED_HTML

    for anchor in MandatorySafetyAnchorSlot:
        present = anchor.value in canonical_found
        is_hidden = anchor.value in hidden_canon
        if is_hidden:
            status = "HIDDEN_VIOLATION"
            diagnostics.append(
                f"CHECK_C8_HIDDEN_SAFETY_ANCHOR on {template_slot_role.value}: "
                f"anchor '{anchor.value}' uses hidden styling and is rejected."
            )
        elif not present:
            status = "MISSING"
            diagnostics.append(
                f"CHECK_C8_MISSING_SAFETY_ANCHOR on {template_slot_role.value}: "
                f"missing required visible anchor '{{{{SLOT:{anchor.value}}}}}'."
            )
        else:
            status = "PASS"
            verified += 1

        items.append(
            CheckC8SlotAuditItem(
                anchor_key=anchor.value,
                display_label=MANDATORY_SAFETY_ANCHOR_LABELS[anchor],
                description=MANDATORY_SAFETY_ANCHOR_DESCRIPTIONS[anchor],
                present_in_docx=present if is_docx else True,
                present_in_html=present if is_html else True,
                hidden_violation=is_hidden,
                status=status,
            )
        )

    return CheckC8VerificationReport(
        passed=(len(diagnostics) == 0 and verified == len(MandatorySafetyAnchorSlot)),
        verified_anchor_count=verified,
        required_anchor_count=len(MandatorySafetyAnchorSlot),
        items=tuple(items),
        diagnostics=tuple(diagnostics),
        pricing_in_scope=False,
    )


def verify_check_c8_template_pack_safety_and_closure(
    manifest: CorporateTemplatePackManifest,
    *,
    pricing_in_scope: bool = False,
) -> CheckC8VerificationReport:
    """`Stage W7` `StaticCartridgeLinker Check C8`: proves all `6` visible anchors across active pack."""
    diagnostics: list[str] = []
    active_slots = manifest.active_slots
    required_roles: list[TemplateArtifactSlot] = [
        TemplateArtifactSlot.TECH_OFFER_LETTERHEAD_DOCX,
        TemplateArtifactSlot.ISA20_DATASHEET_PAGED_HTML,
        TemplateArtifactSlot.MASTER_SCHEDULE_AND_TQ_XLSX,
    ]
    if pricing_in_scope:
        required_roles.append(TemplateArtifactSlot.DEFERRED_COMMERCIAL_BOQ_DOCX)
    elif TemplateArtifactSlot.DEFERRED_COMMERCIAL_BOQ_DOCX in active_slots:
        diagnostics.append(
            "WALL_1_PRICING_SCOPE_VIOLATION: DEFERRED_COMMERCIAL_BOQ_DOCX must remain parked while pricing_in_scope=False."
        )

    for role in required_roles:
        desc = active_slots.get(role)
        if desc is None:
            diagnostics.append(f"CHECK_C8_MISSING_SLOT_DESCRIPTOR: missing active template for {role.value}.")
            continue
        if not _SHA256_HEX_RE.fullmatch(desc.asset_sha256):
            diagnostics.append(f"CHECK_C8_INVALID_SHA256: invalid asset_sha256 on {role.value}.")
        if not is_valid_flat_worm_template_uri(desc.worm_blob_uri):
            diagnostics.append(
                f"CHECK_C8_INVALID_WORM_URI: {role.value} URI '{desc.worm_blob_uri}' must match blob://supply-worm-templates/<sha256>."
            )

    docx_desc = active_slots.get(TemplateArtifactSlot.TECH_OFFER_LETTERHEAD_DOCX)
    html_desc = active_slots.get(TemplateArtifactSlot.ISA20_DATASHEET_PAGED_HTML)
    docx_canon = (
        canonicalize_detected_safety_anchors(docx_desc.detected_anchor_slots) if docx_desc else frozenset()
    )
    html_canon = (
        canonicalize_detected_safety_anchors(html_desc.detected_anchor_slots) if html_desc else frozenset()
    )

    hidden_anchors: set[str] = set()
    for desc in (docx_desc, html_desc):
        if desc is None:
            continue
        for ph in desc.coalesced_placeholders:
            if ph.is_hidden_violation:
                hidden_anchors.update(ph.canonical_anchors)

    items: list[CheckC8SlotAuditItem] = []
    verified_count = 0
    for anchor in MandatorySafetyAnchorSlot:
        in_docx = anchor.value in docx_canon
        in_html = anchor.value in html_canon
        is_hidden = anchor.value in hidden_anchors
        if is_hidden:
            status = "HIDDEN_VIOLATION"
            diagnostics.append(
                f"CHECK_C8_HIDDEN_SAFETY_ANCHOR: mandatory anchor '{anchor.value}' uses hidden styling."
            )
        elif in_docx and in_html:
            status = "PASS"
            verified_count += 1
        else:
            status = "MISSING"
            missing_in = []
            if not in_docx:
                missing_in.append(TemplateArtifactSlot.TECH_OFFER_LETTERHEAD_DOCX.value)
            if not in_html:
                missing_in.append(TemplateArtifactSlot.ISA20_DATASHEET_PAGED_HTML.value)
            diagnostics.append(
                f"CHECK_C8_MISSING_SAFETY_ANCHOR: anchor '{anchor.value}' missing from {', '.join(missing_in)}."
            )

        items.append(
            CheckC8SlotAuditItem(
                anchor_key=anchor.value,
                display_label=MANDATORY_SAFETY_ANCHOR_LABELS[anchor],
                description=MANDATORY_SAFETY_ANCHOR_DESCRIPTIONS[anchor],
                present_in_docx=in_docx,
                present_in_html=in_html,
                hidden_violation=is_hidden,
                status=status,
            )
        )

    return CheckC8VerificationReport(
        passed=(len(diagnostics) == 0 and verified_count == len(MandatorySafetyAnchorSlot)),
        verified_anchor_count=verified_count,
        required_anchor_count=len(MandatorySafetyAnchorSlot),
        items=tuple(items),
        diagnostics=tuple(diagnostics),
        pricing_in_scope=pricing_in_scope,
    )


def build_template_asset_staged_outbox_payload(
    *,
    tenant_id: str,
    pack_binding_id: str,
    pack_sha256: str,
    template_slot_role: TemplateArtifactSlot,
    tier_kind: TemplateResolutionTier,
    asset_sha256: str,
    worm_blob_uri: str,
    market_profile_scope: MarketProfileScope | str,
    check_c8_verified: bool,
    actor_display: str,
) -> tuple[str, dict[str, JsonValue]]:
    """Builds a `<= 32 KB` deterministic `TEMPLATE_ASSET_STAGED` outbox payload (`005.sql` `5`-species outbox)."""
    scope_code = _scope_str(market_profile_scope)
    payload: dict[str, JsonValue] = {
        "schema_version": "supply_template_staged_v1",
        "tenant_id": tenant_id,
        "pack_binding_id": pack_binding_id,
        "pack_sha256": pack_sha256,
        "template_slot_role": template_slot_role.value,
        "tier_kind": tier_kind.value,
        "asset_sha256": asset_sha256,
        "worm_blob_uri": worm_blob_uri,
        "market_profile_scope": scope_code,
        "check_c8_verified": bool(check_c8_verified),
        "actor_display": actor_display,
    }
    raw_bytes = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if len(raw_bytes) > MAX_OUTBOX_PAYLOAD_BYTES:
        raise ValueError(
            f"TEMPLATE_ASSET_STAGED outbox payload ({len(raw_bytes)} B) exceeds {MAX_OUTBOX_PAYLOAD_BYTES} B cap."
        )
    idem_key = hashlib.sha256(
        f"TEMPLATE_ASSET_STAGED|{tenant_id}|{pack_binding_id}|{pack_sha256}|{template_slot_role.value}|{asset_sha256}".encode(
            "utf-8"
        )
    ).hexdigest()
    return idem_key, payload


__all__ = [
    "BuyerTurnaroundCellAuditEntry",
    "BuyerTurnaroundCellMapping",
    "BuyerTurnaroundFillReport",
    "CANONICAL_CHANNEL_BINDING_CODE_RE",
    "CHECK_C8_ENFORCED_SLOTS",
    "CheckC8SlotAuditItem",
    "CheckC8VerificationReport",
    "CoalescedPlaceholderRecord",
    "CompositeTemplateSlotEntry",
    "CorporateTemplateAssetDescriptor",
    "CorporateTemplatePackManifest",
    "EXPECTED_EXTENSION_BY_SLOT",
    "EXPECTED_MEDIA_TYPE_BY_SLOT",
    "JsonScalar",
    "JsonValue",
    "MANDATORY_SAFETY_ANCHOR_DESCRIPTIONS",
    "MANDATORY_SAFETY_ANCHOR_LABELS",
    "MAX_OUTBOX_PAYLOAD_BYTES",
    "MAX_TEMPLATE_ARCHIVE_BYTES",
    "MAX_TEMPLATE_HTML_BYTES",
    "MAX_TEMPLATE_UNCOMPRESSED_BYTES",
    "MAX_ZIP_COMPRESSION_RATIO",
    "MandatorySafetyAnchorSlot",
    "MarketProfileScope",
    "SUPPLY_WORM_TEMPLATES_CONTAINER",
    "TEMPLATE_SLOT_TOKEN_RE",
    "TemplateArtifactSlot",
    "TemplatePackBindingRecord",
    "TemplateResolutionTier",
    "TemplateSanitizationVerdict",
    "build_flat_worm_template_uri",
    "build_template_asset_staged_outbox_payload",
    "canonicalize_detected_safety_anchors",
    "escape_spreadsheet_formula_cell",
    "is_valid_flat_worm_template_uri",
    "normalize_anchor_slot_name",
    "normalize_channel_binding_scope",
    "verify_check_c8_template_pack_safety_and_closure",
    "verify_single_template_asset_check_c8",
]
