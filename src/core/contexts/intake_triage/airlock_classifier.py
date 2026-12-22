"""Ring 2 Bounded Context: Two-Stage Gate-0 Intake Hygiene Airlock Classifiers (`Q-DS-03`).

Pure Python 3.12 symbolic pre-OCR and post-OCR title-block adjudicators
(`0` external SDKs, `0` floats, `0` `Any`, `0` lateral context imports, `0` tenant nouns).
"""

from __future__ import annotations

import re
from uuid import UUID

from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    AirlockPolicyConfig,
    ChiralRedactionReceipt,
    PostOcrTitleBlockVerdict,
    PostOcrVerificationState,
    PreOcrArtifactClassification,
)

_BUYER_RFQ_HEADER_CUE_RE = re.compile(
    r"\b(?:rfq|enq(?:uiry)?|tender|request\s+for\s+quotation|invitation\s+to\s+bid|bidding\s+document)\b",
    re.IGNORECASE | re.ASCII,
)
_CORRESPONDENCE_HEADER_LINE_RE = re.compile(
    r"(?:subject|fw|fwd|re|outlook|enq(?:uiry)?|qtn|quote|ref(?:erence)?)\s*[:|\-]",
    re.IGNORECASE | re.ASCII,
)
_DIMENSION_UNIT_SUFFIX_RE = re.compile(
    r"^\s*(?:mm|cm|m|bar|barg|kg|psi|deg|c|f|k|rpm|hz|vac|vdc|ma|nb|dn|#)\b",
    re.IGNORECASE | re.ASCII,
)
_SPREADSHEET_EXTENSIONS: frozenset[str] = frozenset({".xlsx", ".xls", ".csv"})


def _require_non_negative_strict_int(field_name: str, value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"STRICT_NON_NEGATIVE_INT_REQUIRED:{field_name}")


def _extract_canonical_case_digits(raw_token: str, policy: AirlockPolicyConfig) -> str:
    cleaned = raw_token.strip()
    if not cleaned:
        return ""
    for pattern in (policy.case_id_stem_regex, policy.case_id_fallback_regex):
        if not pattern:
            continue
        match = re.search(pattern, cleaned, re.IGNORECASE)
        if match is not None and match.lastindex and match.lastindex >= 1:
            digits = match.group(1).lstrip("0")
            if digits:
                return digits
    digit_match = re.search(r"\d{4,6}", cleaned, re.ASCII)
    if digit_match is not None:
        return digit_match.group(0).lstrip("0")
    return cleaned.upper()


def _text_contains_case_code(text: str, canonical_case_digits: str) -> bool:
    if not canonical_case_digits or not text:
        return False
    pattern = re.compile(rf"(?<!\d)0*{re.escape(canonical_case_digits)}(?!\d)", re.ASCII)
    return pattern.search(text) is not None


def _detect_foreign_case_ref_in_text(
    text: str,
    active_case_digits: str,
    policy: AirlockPolicyConfig,
    *,
    require_header_context: bool,
) -> str | None:
    if not text or not active_case_digits or not policy.case_id_fallback_regex:
        return None
    if _text_contains_case_code(text, active_case_digits):
        return None
    fallback_re = re.compile(policy.case_id_fallback_regex, re.IGNORECASE)
    po_wo_re = re.compile(policy.title_block_po_wo_regex, re.IGNORECASE) if policy.title_block_po_wo_regex else None
    lines = text.splitlines() if text else ()
    for line in lines:
        if po_wo_re is not None and po_wo_re.search(line) is not None:
            continue
        if require_header_context and _CORRESPONDENCE_HEADER_LINE_RE.search(line) is None:
            continue
        for match in fallback_re.finditer(line):
            if not match.lastindex or match.lastindex < 1:
                continue
            trailing = line[match.end() : match.end() + 12]
            if _DIMENSION_UNIT_SUFFIX_RE.match(trailing) is not None:
                continue
            candidate_digits = match.group(1).lstrip("0")
            if candidate_digits and candidate_digits != active_case_digits:
                return candidate_digits
    return None


def _matches_addressee_to_tenant(preview_text: str, policy: AirlockPolicyConfig) -> bool:
    if not preview_text:
        return False
    patterns = tuple(p.strip() for p in policy.tenant_legal_name_patterns if p.strip())
    if not patterns:
        return False
    joined = "|".join(re.escape(p) for p in patterns)
    addressee_re = re.compile(rf"\bto[:,\s]+(?:{joined})", re.IGNORECASE)
    return addressee_re.search(preview_text) is not None


def _is_os_noise_artifact(
    filename: str,
    payload_size_bytes: int | None,
    policy: AirlockPolicyConfig,
) -> bool:
    if payload_size_bytes is not None and payload_size_bytes == 0:
        return True
    fname_lower = filename.strip().lower()
    if not fname_lower:
        return True
    if any(fname_lower.startswith(prefix.lower()) for prefix in policy.os_noise_prefixes if prefix):
        return True
    if fname_lower in {name.lower() for name in policy.os_noise_filenames if name}:
        return True
    if any(fname_lower.endswith(ext.lower()) for ext in policy.os_noise_extensions if ext):
        return True
    return False


def _file_extension(filename: str) -> str:
    lower = filename.strip().lower()
    dot_idx = lower.rfind(".")
    return lower[dot_idx:] if dot_idx >= 0 else ""


class PreOcrIntakeClassifier:
    """Deterministic Stage-0A pre-OCR artifact classifier enforcing canonical ordering."""

    @staticmethod
    def classify_pre_ocr(
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        artifact_id: str,
        original_filename: str,
        normalized_relative_path: str,
        doc_sha256: str,
        quarantine_blob_uri: str,
        active_enquiry_code: str,
        policy: AirlockPolicyConfig,
        raw_sanitized_blob_uri: str | None = None,
        is_corrupt_or_unsafe: bool = False,
        unsafe_reason_code: str | None = None,
        payload_size_bytes: int | None = None,
        extracted_preview_text: str = "",
        non_link_annots_count: int = 0,
        chiral_receipt: ChiralRedactionReceipt | None = None,
        is_spreadsheet_with_pricing_only: bool = False,
        is_subvendor_offer: bool = False,
        detected_foreign_case_ref: str | None = None,
        requires_stage_0b_title_block: bool = False,
    ) -> PreOcrArtifactClassification:
        """Classify a staged artifact prior to any paid optical or LLM step."""
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_AIRLOCK")
        _require_non_negative_strict_int("non_link_annots_count", non_link_annots_count)
        if payload_size_bytes is not None:
            _require_non_negative_strict_int("payload_size_bytes", payload_size_bytes)

        # (1) Unsafe / corrupt containers always fail closed.
        if is_corrupt_or_unsafe:
            return PreOcrArtifactClassification(
                tenant_id=tenant_id,
                quote_case_uuid=quote_case_uuid,
                artifact_id=artifact_id,
                original_filename=original_filename,
                normalized_relative_path=normalized_relative_path,
                doc_sha256=doc_sha256,
                quarantine_blob_uri=quarantine_blob_uri,
                raw_sanitized_blob_uri=None,
                redacted_projection_blob_uri=None,
                disposition=AirlockDisposition.REJECT_UNSAFE_OR_UNSUPPORTED,
                post_ocr_state=PostOcrVerificationState.NOT_REQUIRED,
                non_link_annots_count=non_link_annots_count,
                chiral_receipt=None,
                diagnostic_code=unsafe_reason_code or "REJECT_UNSAFE_OR_CORRUPT_ARTIFACT",
            )

        # (2) OS lock/noise clutter and zero-byte files.
        if _is_os_noise_artifact(original_filename, payload_size_bytes, policy):
            return PreOcrArtifactClassification(
                tenant_id=tenant_id,
                quote_case_uuid=quote_case_uuid,
                artifact_id=artifact_id,
                original_filename=original_filename,
                normalized_relative_path=normalized_relative_path,
                doc_sha256=doc_sha256,
                quarantine_blob_uri=quarantine_blob_uri,
                raw_sanitized_blob_uri=None,
                redacted_projection_blob_uri=None,
                disposition=AirlockDisposition.QUARANTINE_OS_NOISE,
                post_ocr_state=PostOcrVerificationState.NOT_REQUIRED,
                non_link_annots_count=0,
                chiral_receipt=None,
                diagnostic_code="OS_LOCK_OR_NOISE",
            )

        active_digits = _extract_canonical_case_digits(active_enquiry_code, policy)
        fname_lower = original_filename.strip().lower()
        preview_lower = extracted_preview_text.lower()
        ext = _file_extension(original_filename)
        po_wo_re = re.compile(policy.title_block_po_wo_regex, re.IGNORECASE) if policy.title_block_po_wo_regex else None
        has_prior_po_wo = bool(
            po_wo_re is not None
            and (po_wo_re.search(original_filename) is not None or po_wo_re.search(extracted_preview_text) is not None)
        )

        # (3) Cross-case misfile guard (header correspondence or stem mismatch with zero active match).
        foreign_ref: str | None = None
        if detected_foreign_case_ref is not None and detected_foreign_case_ref.strip():
            cand_digits = _extract_canonical_case_digits(detected_foreign_case_ref, policy)
            if cand_digits and cand_digits != active_digits and not _text_contains_case_code(extracted_preview_text, active_digits):
                foreign_ref = cand_digits
        if foreign_ref is None and active_digits:
            foreign_ref = _detect_foreign_case_ref_in_text(
                extracted_preview_text,
                active_digits,
                policy,
                require_header_context=True,
            )
        if foreign_ref is None and active_digits and not has_prior_po_wo and policy.case_id_stem_regex:
            stem_match = re.search(policy.case_id_stem_regex, original_filename, re.IGNORECASE)
            if stem_match is not None and stem_match.lastindex and stem_match.lastindex >= 1:
                stem_digits = stem_match.group(1).lstrip("0")
                if (
                    stem_digits
                    and stem_digits != active_digits
                    and not _text_contains_case_code(original_filename, active_digits)
                    and not _text_contains_case_code(extracted_preview_text, active_digits)
                ):
                    foreign_ref = stem_digits
        if foreign_ref is not None:
            return PreOcrArtifactClassification(
                tenant_id=tenant_id,
                quote_case_uuid=quote_case_uuid,
                artifact_id=artifact_id,
                original_filename=original_filename,
                normalized_relative_path=normalized_relative_path,
                doc_sha256=doc_sha256,
                quarantine_blob_uri=quarantine_blob_uri,
                raw_sanitized_blob_uri=None,
                redacted_projection_blob_uri=None,
                disposition=AirlockDisposition.QUARANTINE_CROSS_CASE_MISFILE,
                post_ocr_state=PostOcrVerificationState.NOT_REQUIRED,
                non_link_annots_count=non_link_annots_count,
                chiral_receipt=None,
                diagnostic_code=f"CROSS_CASE_MISFILE:{foreign_ref}",
            )

        # (4) Four-format Wall-1 internal costing and ERP screenshot quarantine.
        has_erp_marker = any(
            marker.lower() in fname_lower or marker.lower() in preview_lower
            for marker in policy.internal_erp_screenshot_markers
            if marker.strip()
        )
        has_costing_filename_token = any(
            tok.lower() in fname_lower
            for tok in policy.internal_costing_filename_tokens
            if tok
        )
        is_chiral_spreadsheet = chiral_receipt is not None and ext in _SPREADSHEET_EXTENSIONS
        if has_erp_marker or (not is_chiral_spreadsheet and (is_spreadsheet_with_pricing_only or has_costing_filename_token)):
            diag = (
                "INTERNAL_ERP_SCREENSHOT_MARKER"
                if has_erp_marker
                else (
                    "INTERNAL_PRICING_ONLY_SPREADSHEET"
                    if is_spreadsheet_with_pricing_only
                    else "INTERNAL_COSTING_FILENAME_TOKEN"
                )
            )
            return PreOcrArtifactClassification(
                tenant_id=tenant_id,
                quote_case_uuid=quote_case_uuid,
                artifact_id=artifact_id,
                original_filename=original_filename,
                normalized_relative_path=normalized_relative_path,
                doc_sha256=doc_sha256,
                quarantine_blob_uri=quarantine_blob_uri,
                raw_sanitized_blob_uri=None,
                redacted_projection_blob_uri=None,
                disposition=AirlockDisposition.QUARANTINE_INTERNAL_COSTING,
                post_ocr_state=PostOcrVerificationState.NOT_REQUIRED,
                non_link_annots_count=0,
                chiral_receipt=None,
                diagnostic_code=diag,
            )

        # (5) Buyer-annotated revisions strictly BEFORE current-quote output sealing.
        if non_link_annots_count >= 1:
            return PreOcrArtifactClassification(
                tenant_id=tenant_id,
                quote_case_uuid=quote_case_uuid,
                artifact_id=artifact_id,
                original_filename=original_filename,
                normalized_relative_path=normalized_relative_path,
                doc_sha256=doc_sha256,
                quarantine_blob_uri=quarantine_blob_uri,
                raw_sanitized_blob_uri=raw_sanitized_blob_uri,
                redacted_projection_blob_uri=None,
                disposition=AirlockDisposition.ADMIT_BUYER_ANNOTATED_REVISION,
                post_ocr_state=PostOcrVerificationState.NOT_REQUIRED,
                non_link_annots_count=non_link_annots_count,
                chiral_receipt=None,
                diagnostic_code="BUYER_ANNOTATED_REVISION_ADMITTED",
            )

        # (6) Structural "To[:,\s]+<tenant_legal_name_patterns>" addressee guard
        # separating buyer RFQs / sub-vendor offers from tenant current-quote outputs.
        addressed_to_tenant = _matches_addressee_to_tenant(extracted_preview_text, policy)
        matches_gt_sub = any(
            sub.lower() in fname_lower
            for sub in policy.ariba_gt_filename_substrings
            if sub.strip()
        )
        matches_docx_gt = bool(
            policy.docx_gt_filename_regex
            and re.search(policy.docx_gt_filename_regex, original_filename, re.IGNORECASE) is not None
        )
        matches_pdf_gt = bool(
            policy.pdf_gt_filename_regex
            and re.search(policy.pdf_gt_filename_regex, original_filename, re.IGNORECASE) is not None
        )
        matches_offer_marker = any(
            marker.lower() in preview_lower
            for marker in policy.offer_xml_markers
            if marker.strip()
        )
        matches_offer_prefix = any(
            prefix.lower() in preview_lower
            for prefix in policy.tenant_offer_prefix_patterns
            if prefix.strip()
        )
        matches_qtn_title = bool(
            policy.title_block_qtn_regex
            and re.search(policy.title_block_qtn_regex, extracted_preview_text, re.IGNORECASE) is not None
        )
        if (
            not addressed_to_tenant
            and not is_subvendor_offer
            and not has_prior_po_wo
            and not is_chiral_spreadsheet
            and (
                matches_gt_sub
                or matches_docx_gt
                or matches_pdf_gt
                or matches_offer_marker
                or matches_offer_prefix
                or matches_qtn_title
            )
        ):
            return PreOcrArtifactClassification(
                tenant_id=tenant_id,
                quote_case_uuid=quote_case_uuid,
                artifact_id=artifact_id,
                original_filename=original_filename,
                normalized_relative_path=normalized_relative_path,
                doc_sha256=doc_sha256,
                quarantine_blob_uri=quarantine_blob_uri,
                raw_sanitized_blob_uri=None,
                redacted_projection_blob_uri=None,
                disposition=AirlockDisposition.QUARANTINE_CURRENT_QUOTE_OUTPUT,
                post_ocr_state=PostOcrVerificationState.NOT_REQUIRED,
                non_link_annots_count=0,
                chiral_receipt=None,
                diagnostic_code="CURRENT_QUOTE_OUTPUT_SEALED",
            )

        # (7) Sub-vendor technical offer addressed to tenant (excluding explicit buyer RFQs).
        has_buyer_rfq_cue = (
            _BUYER_RFQ_HEADER_CUE_RE.search(original_filename) is not None
            or _BUYER_RFQ_HEADER_CUE_RE.search(extracted_preview_text) is not None
        )
        if is_subvendor_offer or (addressed_to_tenant and not has_buyer_rfq_cue):
            return PreOcrArtifactClassification(
                tenant_id=tenant_id,
                quote_case_uuid=quote_case_uuid,
                artifact_id=artifact_id,
                original_filename=original_filename,
                normalized_relative_path=normalized_relative_path,
                doc_sha256=doc_sha256,
                quarantine_blob_uri=quarantine_blob_uri,
                raw_sanitized_blob_uri=raw_sanitized_blob_uri,
                redacted_projection_blob_uri=None,
                disposition=AirlockDisposition.ADMIT_SUBVENDOR_TECHNICAL_OFFER,
                post_ocr_state=PostOcrVerificationState.NOT_REQUIRED,
                non_link_annots_count=0,
                chiral_receipt=None,
                diagnostic_code="SUBVENDOR_TECHNICAL_OFFER_ADMITTED",
            )

        # (8) Chiral turnaround schedule carrying verified redaction receipt.
        if chiral_receipt is not None:
            return PreOcrArtifactClassification(
                tenant_id=tenant_id,
                quote_case_uuid=quote_case_uuid,
                artifact_id=artifact_id,
                original_filename=original_filename,
                normalized_relative_path=normalized_relative_path,
                doc_sha256=doc_sha256,
                quarantine_blob_uri=quarantine_blob_uri,
                raw_sanitized_blob_uri=raw_sanitized_blob_uri,
                redacted_projection_blob_uri=chiral_receipt.redacted_projection_blob_uri,
                disposition=AirlockDisposition.CHIRAL_TURNAROUND_SCHEDULE,
                post_ocr_state=PostOcrVerificationState.NOT_REQUIRED,
                non_link_annots_count=0,
                chiral_receipt=chiral_receipt,
                diagnostic_code="CHIRAL_TURNAROUND_SCHEDULE_REDACTED",
            )

        # (9) Default clean buyer technical evidence (fenced if post-OCR title-block check needed).
        post_ocr_state = (
            PostOcrVerificationState.PENDING_POST_OCR_VERIFICATION
            if requires_stage_0b_title_block
            else PostOcrVerificationState.NOT_REQUIRED
        )
        diag_code = (
            "PENDING_POST_OCR_TITLE_BLOCK_VERIFICATION"
            if requires_stage_0b_title_block
            else "ADMITTED_TECHNICAL_EVIDENCE"
        )
        return PreOcrArtifactClassification(
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            artifact_id=artifact_id,
            original_filename=original_filename,
            normalized_relative_path=normalized_relative_path,
            doc_sha256=doc_sha256,
            quarantine_blob_uri=quarantine_blob_uri,
            raw_sanitized_blob_uri=raw_sanitized_blob_uri,
            redacted_projection_blob_uri=None,
            disposition=AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE,
            post_ocr_state=post_ocr_state,
            non_link_annots_count=0,
            chiral_receipt=None,
            diagnostic_code=diag_code,
        )


class PostOcrTitleBlockVerifier:
    """Deterministic post-OCR title-block adjudicator for scanned drawings and headers."""

    @staticmethod
    def verify_title_block(
        *,
        pre_ocr: PreOcrArtifactClassification,
        active_enquiry_code: str,
        extracted_header_text: str,
        title_block_ocr_conf_bps: int,
        policy: AirlockPolicyConfig,
    ) -> PostOcrTitleBlockVerdict:
        """Adjudicate title-block OCR output strictly fail-closed below policy confidence floor."""
        if (
            isinstance(title_block_ocr_conf_bps, bool)
            or not isinstance(title_block_ocr_conf_bps, int)
            or not (0 <= title_block_ocr_conf_bps <= 10_000)
        ):
            raise ValueError("TITLE_BLOCK_OCR_CONF_BPS_MUST_BE_INT_IN_0_10000")

        # (1) Fail-closed below configured confidence floor (default 8500 bps).
        if title_block_ocr_conf_bps < policy.min_title_block_ocr_conf_bps:
            return PostOcrTitleBlockVerdict(
                artifact_id=pre_ocr.artifact_id,
                doc_sha256=pre_ocr.doc_sha256,
                final_disposition=AirlockDisposition.QUARANTINE_CURRENT_QUOTE_OUTPUT,
                post_ocr_state=PostOcrVerificationState.VERIFIED_QUARANTINED,
                detected_qtn_ref=None,
                detected_po_or_wo_ref=None,
                foreign_case_ref=None,
                title_block_ocr_conf_bps=title_block_ocr_conf_bps,
                diagnostic_code="FAIL_CLOSED_LOW_TITLE_BLOCK_CONF",
            )

        active_digits = _extract_canonical_case_digits(active_enquiry_code, policy)
        po_wo_match = (
            re.search(policy.title_block_po_wo_regex, extracted_header_text, re.IGNORECASE)
            if policy.title_block_po_wo_regex
            else None
        )
        qtn_match = (
            re.search(policy.title_block_qtn_regex, extracted_header_text, re.IGNORECASE)
            if policy.title_block_qtn_regex
            else None
        )
        detected_qtn = qtn_match.group(0).strip() if qtn_match is not None else None
        detected_po_wo = po_wo_match.group(0).strip() if po_wo_match is not None else None

        # (2) Prior PO / WO match proves a lawful historical repeat drawing.
        if detected_po_wo is not None:
            return PostOcrTitleBlockVerdict(
                artifact_id=pre_ocr.artifact_id,
                doc_sha256=pre_ocr.doc_sha256,
                final_disposition=AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE,
                post_ocr_state=PostOcrVerificationState.VERIFIED_ADMITTED,
                detected_qtn_ref=detected_qtn,
                detected_po_or_wo_ref=detected_po_wo,
                foreign_case_ref=None,
                title_block_ocr_conf_bps=title_block_ocr_conf_bps,
                diagnostic_code="POST_OCR_PRIOR_PO_WO_REPEAT_ADMITTED",
            )

        # (3) Active QTN NO match quarantines current-quote output answer keys.
        if detected_qtn is not None and (
            not active_digits or _text_contains_case_code(extracted_header_text, active_digits)
        ):
            return PostOcrTitleBlockVerdict(
                artifact_id=pre_ocr.artifact_id,
                doc_sha256=pre_ocr.doc_sha256,
                final_disposition=AirlockDisposition.QUARANTINE_CURRENT_QUOTE_OUTPUT,
                post_ocr_state=PostOcrVerificationState.VERIFIED_QUARANTINED,
                detected_qtn_ref=detected_qtn,
                detected_po_or_wo_ref=None,
                foreign_case_ref=None,
                title_block_ocr_conf_bps=title_block_ocr_conf_bps,
                diagnostic_code="POST_OCR_ACTIVE_QTN_OUTPUT_QUARANTINED",
            )

        # (4) Foreign case reference quarantines cross-case misfiles.
        foreign_ref = _detect_foreign_case_ref_in_text(
            extracted_header_text,
            active_digits,
            policy,
            require_header_context=False,
        )
        if foreign_ref is not None:
            return PostOcrTitleBlockVerdict(
                artifact_id=pre_ocr.artifact_id,
                doc_sha256=pre_ocr.doc_sha256,
                final_disposition=AirlockDisposition.QUARANTINE_CROSS_CASE_MISFILE,
                post_ocr_state=PostOcrVerificationState.VERIFIED_QUARANTINED,
                detected_qtn_ref=detected_qtn,
                detected_po_or_wo_ref=None,
                foreign_case_ref=foreign_ref,
                title_block_ocr_conf_bps=title_block_ocr_conf_bps,
                diagnostic_code=f"POST_OCR_FOREIGN_CASE_MISFILE:{foreign_ref}",
            )

        # Unmatched tenant QTN title block still fails closed to quote-output quarantine.
        if detected_qtn is not None:
            return PostOcrTitleBlockVerdict(
                artifact_id=pre_ocr.artifact_id,
                doc_sha256=pre_ocr.doc_sha256,
                final_disposition=AirlockDisposition.QUARANTINE_CURRENT_QUOTE_OUTPUT,
                post_ocr_state=PostOcrVerificationState.VERIFIED_QUARANTINED,
                detected_qtn_ref=detected_qtn,
                detected_po_or_wo_ref=None,
                foreign_case_ref=None,
                title_block_ocr_conf_bps=title_block_ocr_conf_bps,
                diagnostic_code="POST_OCR_QTN_TITLE_BLOCK_QUARANTINED",
            )

        # (5) Clean technical evidence verified post-OCR.
        return PostOcrTitleBlockVerdict(
            artifact_id=pre_ocr.artifact_id,
            doc_sha256=pre_ocr.doc_sha256,
            final_disposition=AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE,
            post_ocr_state=PostOcrVerificationState.VERIFIED_ADMITTED,
            detected_qtn_ref=None,
            detected_po_or_wo_ref=None,
            foreign_case_ref=None,
            title_block_ocr_conf_bps=title_block_ocr_conf_bps,
            diagnostic_code="POST_OCR_TITLE_BLOCK_VERIFIED_ADMITTED",
        )


__all__: tuple[str, ...] = (
    "PostOcrTitleBlockVerifier",
    "PreOcrIntakeClassifier",
)
