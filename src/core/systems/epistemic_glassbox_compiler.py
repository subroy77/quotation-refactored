"""Ring 1 Receipt-Compiled 5-Facet Epistemic Glassbox Compiler & FactBoundProseGate (`Q-DS-34`).

Pure Python stdlib + `shared_kernel` symbolic verifier (`0` I/O, `0` LLM CoT, `0` floats,
`0` `math`, `0` `Any`, `0` upward imports into `contexts` or `ports`). Enforces conjunctive
Post-Gate-0 buyer citation verification (`Wall1QuarantineBypassError`), closed receipt-token
grounding (`FactBoundProseGate`), non-excludable safety attribution locking
(`SafetyAttributionImmutableError`), and `> 56,320 B` Claim-Check overflow triggering.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
import re
from uuid import UUID

from src.core.shared_kernel.constitutional_walls import Wall1QuarantineBypassError
from src.core.shared_kernel.demand.demand_copilot_enums import TurnExecutionStatus
from src.core.shared_kernel.demand.demand_glassbox_models import (
    GLASSBOX_INLINE_OVERFLOW_TRIGGER_BYTES,
    AppliedFeedbackAttribution,
    BlindSpotRadarItem,
    EngineerAssistPromptCard,
    EvidenceSourceKind,
    PhysicsProofWitness,
    ProseGateStatus,
    SpatialEvidenceCitation,
    TurnGlassboxEnvelope,
    VerifiedBuyerCitationReceipt,
)
from src.core.shared_kernel.primitives import CompositeVersionVector

_PROSE_STOP_ACRONYMS: frozenset[str] = frozenset(
    {
        "AND",
        "FOR",
        "THE",
        "NOT",
        "ALL",
        "YES",
        "VIA",
        "PER",
        "NO",
        "OR",
        "IF",
        "IN",
        "ON",
        "AT",
        "TO",
        "BY",
        "AS",
        "OF",
        "IS",
        "OK",
        "VS",
    }
)

_GROUNDED_TOKEN_RE = re.compile(
    r"(?:"
    r"\bEx\s+(?:d|e|i[abc]?|n[A-Za-z]?|m|p|q|o)(?:\s+(?:I{1,3}[ABC]?|T[1-6]))*\b"
    r"|\b(?!(?:AND|FOR|THE|NOT|ALL|YES|VIA|PER|NO|OR|IF|IN|ON|AT|TO|BY|AS|OF|IS|OK|VS)\b)"
    r"[A-Z]{2,5}\s+[A-Z]{0,3}\d+(?:[./-][A-Z0-9]+)*\b"
    r"|\bp\.\s*\d+\b"
    r"|(?<![A-Za-z0-9_])-?\d+(?:\.\d+)?"
    r"(?:\s*(?:bar_g|barg|bar|mmWC|mm|°C|degC|C|SG|kg/cm²|kg/cm2|bps|wks|NB|MPa|kPa|psi))?"
    r"(?![A-Za-z0-9_])"
    r"|\b[A-Z]{1,6}[-/][A-Z0-9]{1,10}(?:[-/][A-Z0-9]{1,10})*\b"
    r"|\b[A-Z]{1,5}\d+[A-Z0-9]*\b"
    r"|\b(?=[0-9a-f]{8,64}\b)(?=[0-9]*[a-f])(?=[a-f]*\d)[0-9a-f]{8,64}\b"
    r"|\b[A-Z]{2,8}\b"
    r")"
)


class SafetyAttributionImmutableError(ValueError):
    """Raised when a caller attempts to exclude a non-excludable safety attribution."""


@dataclass(frozen=True, slots=True)
class FactBoundProseVerificationResult:
    """Deterministic verification outcome enforcing prose containment inside receipt tokens."""

    status: ProseGateStatus
    final_summary_lines: tuple[str, ...]
    ungrounded_tokens: tuple[str, ...]


def extract_grounded_tokens(text: str) -> tuple[str, ...]:
    """Extract normalized factual engineering, numeric, standard, Ex-zone, page, and SHA tokens."""
    extracted: list[str] = []
    for match in _GROUNDED_TOKEN_RE.findall(text):
        tok = " ".join(match.strip().split())
        if tok and tok not in _PROSE_STOP_ACRONYMS:
            extracted.append(tok)
    return tuple(extracted)


def _append_citation_corpus(
    corpus_parts: list[str],
    citations: tuple[SpatialEvidenceCitation, ...],
) -> None:
    for cite in citations:
        corpus_parts.append(cite.document_id)
        corpus_parts.append(cite.document_label)
        corpus_parts.append(f"p. {cite.page_number}")
        corpus_parts.append(cite.verbatim_excerpt)


def extract_receipt_ground_truth_tokens(
    deterministic_envelope: TurnGlassboxEnvelope,
) -> frozenset[str]:
    """Build closed ground-truth token set strictly from pre-polish deterministic receipts."""
    corpus_parts: list[str] = list(deterministic_envelope.what_agent_just_did)
    corpus_parts.append(deterministic_envelope.what_agent_plans_next)
    _append_citation_corpus(corpus_parts, deterministic_envelope.causal_citations)
    for proof in deterministic_envelope.physics_proofs:
        corpus_parts.append(proof.rule_or_formula_id)
        corpus_parts.append(proof.lhs_expression)
        corpus_parts.append(str(proof.lhs_value))
        corpus_parts.append(str(proof.rhs_value))
        corpus_parts.append(proof.human_summary)
    for attr in deterministic_envelope.applied_feedback_learnings:
        corpus_parts.append(attr.source_record_id)
        corpus_parts.append(attr.digest_sha256)
        corpus_parts.append(attr.digest_sha256[:16])
        corpus_parts.append(attr.title)
        corpus_parts.append(attr.effect_summary)
        if attr.overlay_badge is not None:
            corpus_parts.append(attr.overlay_badge.family_code)
            corpus_parts.append(attr.overlay_badge.target_field_path)
            corpus_parts.append(attr.overlay_badge.steward_role_badge)
            corpus_parts.append(attr.overlay_badge.rationale_summary)
            corpus_parts.append(attr.overlay_badge.ed25519_sig_prefix16)
    for card in deterministic_envelope.prioritized_human_actions:
        corpus_parts.append(card.spec_group_id)
        corpus_parts.extend(card.affected_tag_numbers)
        corpus_parts.append(card.question_headline)
        corpus_parts.append(card.engineering_context)
        corpus_parts.extend(card.candidate_choices)
        _append_citation_corpus(corpus_parts, card.citations)
    for item in deterministic_envelope.blind_spot_radar:
        corpus_parts.append(item.headline)
        corpus_parts.append(item.detail)
        corpus_parts.extend(item.affected_spec_group_ids)
        _append_citation_corpus(corpus_parts, item.citations)

    tokens: set[str] = set()
    for chunk in corpus_parts:
        tokens.update(extract_grounded_tokens(chunk))
    return frozenset(tokens)


def verify_fact_bound_prose(
    candidate_prose_lines: tuple[str, ...],
    *,
    deterministic_fallback_lines: tuple[str, ...],
    receipt_tokens: frozenset[str],
) -> FactBoundProseVerificationResult:
    """Verify every factual engineering, numeric, material, standard, and page token is receipt-bound."""
    ungrounded: list[str] = []
    for line in candidate_prose_lines:
        for tok in extract_grounded_tokens(line):
            if tok not in receipt_tokens and tok not in ungrounded:
                ungrounded.append(tok)
    if ungrounded:
        return FactBoundProseVerificationResult(
            status=ProseGateStatus.FALLBACK_TO_DETERMINISTIC_TEMPLATE,
            final_summary_lines=deterministic_fallback_lines,
            ungrounded_tokens=tuple(ungrounded),
        )
    return FactBoundProseVerificationResult(
        status=ProseGateStatus.VERIFIED_FACT_BOUND_PROSE,
        final_summary_lines=candidate_prose_lines,
        ungrounded_tokens=(),
    )


class EpistemicGlassboxCompiler:
    """Pure Ring-1 receipt compiler (`0` LLM CoT, `0` upward contexts/ports imports)."""

    @staticmethod
    def assert_admitted_buyer_citations(
        citation_receipts: tuple[VerifiedBuyerCitationReceipt, ...],
    ) -> tuple[SpatialEvidenceCitation, ...]:
        """Fail closed unless every buyer artifact passed conjunctive P-15 admission at use_cases."""
        admitted: list[SpatialEvidenceCitation] = []
        for rec in citation_receipts:
            if rec.citation.source_kind == EvidenceSourceKind.BUYER_ARTIFACT and not (
                rec.airlock_disposition_admitted
                and rec.post_ocr_state_admitted
                and rec.uses_redacted_chiral_projection
            ):
                raise Wall1QuarantineBypassError(
                    f"GLASSBOX_P15_UNADMITTED_BUYER_CITATION:{rec.citation.document_id}"
                )
            admitted.append(rec.citation)
        return tuple(admitted)

    @staticmethod
    def assert_exclusion_allowed(attribution: AppliedFeedbackAttribution) -> None:
        """Fail closed when an engineer attempts to exclude an immutable safety attribution."""
        if not attribution.engineer_exclusion_allowed:
            raise SafetyAttributionImmutableError(
                f"SAFETY_ATTRIBUTION_IMMUTABLE:{attribution.attribution_kind.value}:{attribution.source_record_id}"
            )

    @staticmethod
    def requires_claim_check_overflow(canonical_json_byte_length: int) -> bool:
        """Trigger zstd Claim-Check above 56,320 B so PG16 jsonb::text stays <= 65,536 B."""
        if (
            isinstance(canonical_json_byte_length, bool)
            or not isinstance(canonical_json_byte_length, int)
            or canonical_json_byte_length < 0
        ):
            raise ValueError(
                f"INVALID_GLASSBOX_BYTE_LENGTH:{canonical_json_byte_length!r}"
            )
        return canonical_json_byte_length > GLASSBOX_INLINE_OVERFLOW_TRIGGER_BYTES

    def compile_turn_envelope(
        self,
        *,
        quote_case_uuid: UUID,
        revision_label: str,
        turn_seq: int,
        v_live: CompositeVersionVector,
        turn_status: TurnExecutionStatus,
        deterministic_summary_lines: tuple[str, ...],
        citation_receipts: tuple[VerifiedBuyerCitationReceipt, ...],
        physics_proofs: tuple[PhysicsProofWitness, ...],
        applied_feedback_learnings: tuple[AppliedFeedbackAttribution, ...],
        what_agent_plans_next: str,
        prioritized_human_actions: tuple[EngineerAssistPromptCard, ...],
        blind_spot_radar: tuple[BlindSpotRadarItem, ...],
        optional_polished_lines: tuple[str, ...] | None = None,
    ) -> TurnGlassboxEnvelope:
        """Compile 5-facet envelope strictly from receipts and gate any optional prose polish."""
        admitted_citations = self.assert_admitted_buyer_citations(citation_receipts)
        base_envelope = TurnGlassboxEnvelope(
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            turn_seq=turn_seq,
            v_live=v_live,
            turn_status=turn_status,
            what_agent_just_did=deterministic_summary_lines,
            causal_citations=admitted_citations,
            physics_proofs=physics_proofs,
            applied_feedback_learnings=applied_feedback_learnings,
            what_agent_plans_next=what_agent_plans_next,
            prioritized_human_actions=prioritized_human_actions,
            blind_spot_radar=blind_spot_radar,
            committed_wal_lsn=None,
            prose_gate_status=ProseGateStatus.DETERMINISTIC_TEMPLATE_ONLY,
            ungrounded_tokens_rejected=(),
        )
        if optional_polished_lines is None:
            return base_envelope
        receipt_tokens = extract_receipt_ground_truth_tokens(base_envelope)
        verdict = verify_fact_bound_prose(
            optional_polished_lines,
            deterministic_fallback_lines=deterministic_summary_lines,
            receipt_tokens=receipt_tokens,
        )
        return replace(
            base_envelope,
            what_agent_just_did=verdict.final_summary_lines,
            prose_gate_status=verdict.status,
            ungrounded_tokens_rejected=verdict.ungrounded_tokens,
        )


__all__: tuple[str, ...] = (
    "EpistemicGlassboxCompiler",
    "FactBoundProseVerificationResult",
    "SafetyAttributionImmutableError",
    "extract_grounded_tokens",
    "extract_receipt_ground_truth_tokens",
    "verify_fact_bound_prose",
)
