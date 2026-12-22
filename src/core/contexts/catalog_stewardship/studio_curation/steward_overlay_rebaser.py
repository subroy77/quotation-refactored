"""Pure Core Hexagon 5-Case Directional Steward Overlay Rebaser & Citation Badge (`Q-SS-22`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Pure Python 3.12 Stdlib Symbolic Engine]
- Is It a Sidecar?: NO (`0` external SDKs, `0` floats, `0` LLM calls, `0` tenant/domain strings).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import hashlib
from uuid import UUID

from src.core.shared_kernel.catalog_studio_signing_contracts import (
    assert_non_forged_ed25519_sig_hex,
)
from src.core.shared_kernel.override_and_epoch_governance import (
    OverlayCitationBadge as OverlayCitationBadge,
)
from src.core.shared_kernel.supply.supply_overlay_and_studio_contracts import (
    OverlayDomainKind as OverlayDomainKind,
    OverlayPremiseMode as OverlayPremiseMode,
    OverlayRebaseVerdict as OverlayRebaseVerdict,
    OverlaySafetyRebaseInput,
    evaluate_overlay_rebase_with_safety_precedence,
)


@dataclass(frozen=True, slots=True)
class StewardCurationOverlayRecord:
    overlay_id: UUID
    family_code: str
    variant_partition_key: str
    overlay_domain: OverlayDomainKind
    premise_mode: OverlayPremiseMode
    target_field_path: str
    overlay_lexorank: str
    composite_semantic_premise_sha256: str
    referenced_slot_tokens: tuple[tuple[str, str], ...]
    base_extracted_canonical_val: str | None
    steward_patched_canonical_val: str
    pinned_upper_safety_bound: Decimal | None
    pinned_lower_safety_bound: Decimal | None
    is_safety_widening_or_bound: bool
    steward_role_badge: str
    rationale_summary: str
    ed25519_sig_hex: str
    hover_anchor_id: UUID | None = None

    def to_citation_badge(self) -> OverlayCitationBadge:
        sig_clean = assert_non_forged_ed25519_sig_hex(
            self.ed25519_sig_hex,
            field_label="StewardCurationOverlayRecord.ed25519_sig_hex",
        )[:16]
        return OverlayCitationBadge(
            overlay_id=self.overlay_id,
            family_code=self.family_code,
            target_field_path=self.target_field_path,
            brochure_hover_anchor_id=self.hover_anchor_id,
            steward_role_badge=self.steward_role_badge,
            rationale_summary=self.rationale_summary,
            ed25519_sig_prefix16=sig_clean,
        )


def normalize_ocr_glyph_premise_text(raw_text: str) -> str:
    """Layout/margin/page-shift invariant text canonicalizer for Pass-2A anchor glyphs."""
    collapsed = " ".join(raw_text.strip().lower().split())
    return collapsed.replace("–", "-").replace("—", "-")


def compute_composite_semantic_premise_sha256(
    *,
    target_field_path: str,
    target_cell_glyph_text: str,
    linked_footnote_glyph_texts: tuple[str, ...],
    canonical_base_value: str,
) -> str:
    """Hashes cell text + sorted linked footnotes + base symbolic value (0 X/Y coordinate sensitivity!)."""
    norm_cell = normalize_ocr_glyph_premise_text(target_cell_glyph_text)
    norm_notes = "||".join(sorted(normalize_ocr_glyph_premise_text(fn) for fn in linked_footnote_glyph_texts))
    payload = f"{target_field_path}|{norm_cell}|{norm_notes}|{canonical_base_value.strip()}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def evaluate_overlay_directional_rebase(
    overlay: StewardCurationOverlayRecord,
    *,
    available_slot_tokens: frozenset[tuple[str, str]],
    new_semantic_premise_sha256: str | None,
    new_extracted_canonical_val: str | None,
    new_extracted_upper_safety_bound: Decimal | None = None,
    new_extracted_lower_safety_bound: Decimal | None = None,
    target_schema_removed: bool = False,
) -> tuple[OverlayRebaseVerdict, bool]:
    """Pure <0.1 ms 5-Case Safety-First Directional Rebase Classifier (`Case 5 -> Case 4 -> Premise`)."""
    result = evaluate_overlay_rebase_with_safety_precedence(
        OverlaySafetyRebaseInput(
            overlay_id=str(overlay.overlay_id),
            family_code=overlay.family_code,
            variant_partition_key=overlay.variant_partition_key,
            overlay_domain=overlay.overlay_domain,
            premise_mode=overlay.premise_mode,
            target_field_path=overlay.target_field_path,
            overlay_lexorank=overlay.overlay_lexorank,
            composite_semantic_premise_sha256=overlay.composite_semantic_premise_sha256,
            referenced_slot_tokens=overlay.referenced_slot_tokens,
            steward_patched_canonical_val=overlay.steward_patched_canonical_val,
            pinned_upper_safety_bound=overlay.pinned_upper_safety_bound,
            pinned_lower_safety_bound=overlay.pinned_lower_safety_bound,
            is_safety_widening_or_bound=overlay.is_safety_widening_or_bound,
            ed25519_sig_hex=overlay.ed25519_sig_hex,
            available_slot_tokens=tuple(sorted(available_slot_tokens)),
            target_schema_removed=target_schema_removed,
            new_semantic_premise_sha256=new_semantic_premise_sha256,
            new_extracted_canonical_val=new_extracted_canonical_val,
            new_extracted_upper_safety_bound=new_extracted_upper_safety_bound,
            new_extracted_lower_safety_bound=new_extracted_lower_safety_bound,
        )
    )
    return (result.rebase_verdict, result.requires_safety_approver)


def sort_carried_overlays_deterministically(
    overlays: tuple[StewardCurationOverlayRecord, ...],
) -> tuple[StewardCurationOverlayRecord, ...]:
    """Guarantees byte-identical AST output across 1,000 re-compilations (`INV-1.4`)."""
    return tuple(sorted(overlays, key=lambda o: (o.overlay_lexorank, str(o.overlay_id))))
