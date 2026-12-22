"""Ring 2 Bounded Context: Consolidated Buyer RFI Pack Synthesizer & Trickle-Reply Unblocker (`Q-DS-37`).

Pure Layer 3 domain logic (`0` `src.core.ports.*` imports, `0` lateral sibling `contexts/*` imports,
`0` floats, `0` `Any`, `0` I/O). Deduplicates candidate gaps strictly by
`(spec_group_id, topic_code, missing_or_conflicting_slot_id)` and enforces `P-15` positive
allowlists before unblocking groups on partial buyer replies.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from src.core.shared_kernel.constitutional_walls import Wall1QuarantineBypassError
from src.core.shared_kernel.schedule_quotient_models import TriOrganSeverabilityVerdict

ALLOWED_RFI_REPLY_AIRLOCK_DISPOSITIONS: frozenset[str] = frozenset(
    {
        "ADMIT_TECHNICAL_EVIDENCE",
        "CHIRAL_TURNAROUND_SCHEDULE",
        "ADMIT_BUYER_ANNOTATED_REVISION",
    }
)

ALLOWED_RFI_REPLY_POST_OCR_STATES: frozenset[str] = frozenset(
    {
        "NOT_REQUIRED",
        "VERIFIED_ADMITTED",
    }
)


@dataclass(frozen=True, slots=True)
class RfiCandidateGap:
    """Single tag-level missing-fact or conflict gap feeding consolidated RFI synthesis."""

    spec_group_id: str
    topic_code: str
    missing_or_conflicting_slot_id: str
    tag_number: str
    quantity: int
    question_text: str
    engineering_impact_note: str
    source_doc_citation: str

    def __post_init__(self) -> None:
        if not self.spec_group_id.strip():
            raise ValueError("RFI_CANDIDATE_SPEC_GROUP_ID_REQUIRED")
        if not self.topic_code.strip():
            raise ValueError("RFI_CANDIDATE_TOPIC_CODE_REQUIRED")
        if not self.missing_or_conflicting_slot_id.strip():
            raise ValueError("RFI_CANDIDATE_SLOT_ID_REQUIRED")
        if not self.tag_number.strip():
            raise ValueError("RFI_CANDIDATE_TAG_NUMBER_REQUIRED")
        if isinstance(self.quantity, bool) or not isinstance(self.quantity, int) or self.quantity < 1:
            raise ValueError("RFI_CANDIDATE_QUANTITY_MUST_BE_POSITIVE_INT")


@dataclass(frozen=True, slots=True)
class SynthesizedRfiQuestionSpec:
    """Pure Layer 3 group-deduplicated buyer clarification specification (`RFI-001..`)."""

    rfi_code: str
    spec_group_id: str
    topic_code: str
    missing_or_conflicting_slot_id: str
    affected_tag_numbers: tuple[str, ...]
    affected_quantity_total: int
    question_text: str
    engineering_impact_note: str
    source_doc_citation: str


@dataclass(frozen=True, slots=True)
class RfiTrickleUnblockResult:
    """Selective group wake-up and Tri-Organ lot-severability adjudication after partial reply."""

    answered_rfi_codes: tuple[str, ...]
    remaining_open_rfi_codes: tuple[str, ...]
    unblocked_spec_group_ids: tuple[str, ...]
    still_blocked_spec_group_ids: tuple[str, ...]
    split_lot_fast_track_authorized: bool
    whole_quote_ready: bool


def synthesize_consolidated_rfi_questions(
    candidates: tuple[RfiCandidateGap, ...],
) -> tuple[SynthesizedRfiQuestionSpec, ...]:
    """Deduplicate gaps strictly by `(spec_group_id, topic_code, missing_or_conflicting_slot_id)`."""
    grouped: dict[tuple[str, str, str], list[RfiCandidateGap]] = {}
    for cand in candidates:
        key = (
            cand.spec_group_id.strip(),
            cand.topic_code.strip(),
            cand.missing_or_conflicting_slot_id.strip(),
        )
        grouped.setdefault(key, []).append(cand)

    # A question's code is derived from what it asks about, never from its position in the list,
    # so adding or removing other questions cannot move a code a buyer has already answered.
    code_by_key: dict[tuple[str, str, str], str] = {}
    taken_codes: set[str] = set()
    for key in sorted(grouped):
        digest = hashlib.sha256("\x1f".join(key).encode("utf-8")).hexdigest().upper()
        width = 6
        while f"RFI-{digest[:width]}" in taken_codes and width < len(digest):
            width += 2
        code_by_key[key] = f"RFI-{digest[:width]}"
        taken_codes.add(code_by_key[key])

    synthesized: list[SynthesizedRfiQuestionSpec] = []
    for key in sorted(grouped):
        items = grouped[key]
        spec_group_id, topic_code, slot_id = key
        sorted_tags = tuple(sorted({item.tag_number.strip() for item in items}))
        total_qty = sum(item.quantity for item in items)
        sorted_citations = sorted({item.source_doc_citation.strip() for item in items if item.source_doc_citation.strip()})
        question_text = next(
            (item.question_text.strip() for item in items if item.question_text.strip()),
            f"Please confirm {slot_id} for {spec_group_id}.",
        )
        impact_note = next(
            (item.engineering_impact_note.strip() for item in items if item.engineering_impact_note.strip()),
            "Required prior to final sizing and quotation release.",
        )
        synthesized.append(
            SynthesizedRfiQuestionSpec(
                rfi_code=code_by_key[key],
                spec_group_id=spec_group_id,
                topic_code=topic_code,
                missing_or_conflicting_slot_id=slot_id,
                affected_tag_numbers=sorted_tags,
                affected_quantity_total=total_qty,
                question_text=question_text,
                engineering_impact_note=impact_note,
                source_doc_citation="; ".join(sorted_citations),
            )
        )
    return tuple(synthesized)


def evaluate_trickle_reply_unblocking(
    *,
    open_items: tuple[SynthesizedRfiQuestionSpec, ...],
    answered_rfi_codes: frozenset[str] | tuple[str, ...],
    severability_verdict: TriOrganSeverabilityVerdict,
    airlock_disposition: str = "ADMIT_BUYER_ANNOTATED_REVISION",
    post_ocr_state: str = "NOT_REQUIRED",
) -> RfiTrickleUnblockResult:
    """Enforce P-15 positive allowlist and compute selective group wake-ups on partial buyer reply."""
    norm_disposition = str(airlock_disposition).strip()
    norm_post_ocr = str(post_ocr_state).strip()
    if norm_disposition not in ALLOWED_RFI_REPLY_AIRLOCK_DISPOSITIONS:
        raise Wall1QuarantineBypassError(
            f"RFI_TRICKLE_REPLY_DISPOSITION_BLOCKED:{norm_disposition}"
        )
    if norm_post_ocr not in ALLOWED_RFI_REPLY_POST_OCR_STATES:
        raise Wall1QuarantineBypassError(
            f"RFI_TRICKLE_REPLY_POST_OCR_UNVERIFIED:{norm_post_ocr}"
        )

    answered_set = frozenset(code.strip() for code in answered_rfi_codes if code.strip())
    known_open_codes = {item.rfi_code for item in open_items}
    matched_answered = tuple(sorted(answered_set & known_open_codes))
    remaining_open = tuple(
        sorted(item.rfi_code for item in open_items if item.rfi_code not in answered_set)
    )

    all_groups = {item.spec_group_id for item in open_items}
    still_blocked_groups = {
        item.spec_group_id for item in open_items if item.rfi_code not in answered_set
    }
    unblocked_groups = tuple(sorted(all_groups - still_blocked_groups))
    still_blocked_sorted = tuple(sorted(still_blocked_groups))
    whole_quote_ready = len(still_blocked_sorted) == 0

    return RfiTrickleUnblockResult(
        answered_rfi_codes=matched_answered,
        remaining_open_rfi_codes=remaining_open,
        unblocked_spec_group_ids=unblocked_groups,
        still_blocked_spec_group_ids=still_blocked_sorted,
        split_lot_fast_track_authorized=severability_verdict.split_lot_fast_track_authorized,
        whole_quote_ready=whole_quote_ready,
    )


__all__: tuple[str, ...] = (
    "ALLOWED_RFI_REPLY_AIRLOCK_DISPOSITIONS",
    "ALLOWED_RFI_REPLY_POST_OCR_STATES",
    "RfiCandidateGap",
    "RfiTrickleUnblockResult",
    "SynthesizedRfiQuestionSpec",
    "evaluate_trickle_reply_unblocking",
    "synthesize_consolidated_rfi_questions",
)
