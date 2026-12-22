"""Demand-Side Two-Stage Document Intake Airlock & Leading-Zero Case Normalizer (`Q-DS-03` / `Q-DS-46`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance & Row 6: Ephemeral Scratchpad x Col 1: Deterministic Firewall / Col 3B: Intake Quarantine]
- Is It a Sidecar?: HYBRID — Executes declarative policy-driven pre-OCR and post-OCR airlock classification with zero
  hardcoded tenant literals, zero silent ZIP/XML catches, and fail-closed Wall-1 commercial & current-offer isolation.

Enforces:
- Leading-zero case ID canonicalization via declarative `case_id_stem_regex`
- OS & temp noise quarantine (`QUARANTINE_OS_NOISE`) & corrupt/bomb ZIP fail-closed (`REJECT_UNSAFE_OR_UNSUPPORTED`)
- PDF non-link `/Annots` check STRICTLY BEFORE offer-sealing (`ADMIT_BUYER_ANNOTATED_REVISION`)
- 4-format Wall-1 internal costing quarantine (`QUARANTINE_INTERNAL_COSTING`) & chiral spreadsheet redaction
  delegation (`CHIRAL_TURNAROUND_SCHEDULE`)
- Sub-vendor structural `"To:"` addressee guard (`ADMIT_SUBVENDOR_TECHNICAL_OFFER`)
- Outbound current-offer sealing (`QUARANTINE_CURRENT_QUOTE_OUTPUT`)
- Post-OCR scanned GA/DRG title-block verification (`< 8500 bps` fail-closed, `QTN NO` vs `PO/WO` vs cross-case misfile)
"""

from __future__ import annotations

import asyncio
import csv
from datetime import datetime, timezone
import io
import json
import logging
import os
from pathlib import Path
import re
from typing import Any, Literal
from uuid import UUID
import zipfile

from src.adapters.driven.blob_vault.claim_check_vault import (
    ClaimCheckArtifactVaultAdapter,
    sanitize_artifact_filename,
)
from src.adapters.driven.cartridge_store.catalog_cartridge_adapter import (
    discover_active_cartridge_dir,
)
from src.adapters.driven.document_intake.chiral_spreadsheet_parser import (
    DEFAULT_QUARANTINE_CONTAINER,
    DEFAULT_REDACTED_CONTAINER,
)
from src.adapters.driven.document_intake.legacy_office_and_mail_parser import (
    ArchiveSecurityFenceError,
    OLE2_MAGIC,
    ZIP_MAGIC,
    decode_text_with_cascade,
    extract_ole2_doc_preview_text,
    validate_zip_archive_fence,
)
from src.core.shared_kernel.supply.supply_track_c1_intake_and_safety_contracts import (
    SUPPLY_TRACK_C1_BUYER_RFQ_HEADER_CUE_PATTERN,
    SUPPLY_TRACK_C1_CHIRAL_HEADER_SCAN_ROWS,
    SUPPLY_TRACK_C1_OLE2_MAX_PREVIEW_CHARS,
    SUPPLY_TRACK_C1_PDF_FRONT_PAGE_COUNT,
    SUPPLY_TRACK_C1_TITLE_BLOCK_TRAILING_SLICE_CHARS,
)
from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    AirlockPolicyConfig,
    ChiralRedactionReceipt,
    PacketArtifactClassification,
    PacketArtifactRole,
    PostOcrTitleBlockVerdict,
    PostOcrVerificationState,
    PreOcrArtifactClassification,
)
from src.core.ports.driven.document_intake_ports import (
    AsyncDocumentIntakeAirlockPort,
    ChiralWorkbookRedactionPort,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import CatalogBlobVaultPort
from src.core.ports.driven.quotation_driven_ports import (
    ArtifactBlobVaultPort,
    DocumentIntakeAirlockPort,
)

_LOGGER = logging.getLogger(__name__)

# Title-block reference patterns. The keyword must end at a word boundary (so "Power", "would"
# and "quote" do not count as PO/WO/QTN) and the reference must contain a digit (so
# "quotation for" and "P.O. Box" do not count as a reference number).
_DEFAULT_TITLE_BLOCK_QTN_REGEX = (
    r"(?i)\b(?:QTN|QUOT(?:ATION)?)(?![A-Z])\s*(?:NO\.?|REF\.?|#)?\s*[:=\-]?\s*"
    r"((?=[A-Z0-9/_-]*\d)[A-Z0-9/_-]{3,32})"
)
_DEFAULT_TITLE_BLOCK_PO_WO_REGEX = (
    r"(?i)\b(?:P\.?O\.?|W\.?O\.?|WORK\s*ORDER|PURCHASE\s*ORDER)(?![A-Z])\s*(?:NO\.?|REF\.?|#)?\s*[:=\-]?\s*"
    r"((?=[A-Z0-9/_-]*\d)[A-Z0-9/_-]{3,32})"
)

# PDF annotation subtypes a reviewer adds by hand. Form widgets, popups and the like are not markup.
_PDF_REVIEW_MARKUP_SUBTYPES: frozenset[str] = frozenset(
    {
        "/Text", "/FreeText", "/Highlight", "/Underline", "/Squiggly", "/StrikeOut", "/Ink",
        "/Stamp", "/Caret", "/Line", "/Square", "/Circle", "/Polygon", "/PolyLine",
    }
)

_SHX_SUBJ_DEFAULT: str = "AUTOCAD SHX TEXT"
_BUYER_RFQ_CUE_RE: re.Pattern[str] = re.compile(SUPPLY_TRACK_C1_BUYER_RFQ_HEADER_CUE_PATTERN)
_SCANNED_GA_FILENAME_RE: re.Pattern[str] = re.compile(
    r"(?:^|[\s_\-.])(?:ga|drg|drawing|sketch)(?:[\s_\-.]|$)",
    re.IGNORECASE,
)


def _split_claim_check_uri(uri: str, *, default_container: str) -> tuple[str, str]:
    cleaned = uri.strip()
    for scheme in ("azure-blob://", "blob://", "claim-check://"):
        if cleaned.startswith(scheme):
            cleaned = cleaned[len(scheme) :]
            break
    cleaned = cleaned.lstrip("/")
    if "/" in cleaned:
        container, blob_name = cleaned.split("/", 1)
        return (container, blob_name)
    return (default_container, cleaned)


def load_airlock_policy_from_cartridge(cartridge_dir: Path | None = None) -> dict[str, Any]:
    c_dir = cartridge_dir or discover_active_cartridge_dir()
    pol_path = c_dir / "runtime_policies.json"
    raw = json.loads(pol_path.read_text(encoding="utf-8"))
    return dict(raw.get("airlock_policy") or {})


def build_airlock_policy_config_from_mapping(
    pol: Mapping[str, Any] | None = None,
) -> AirlockPolicyConfig:
    """Builds a disk-free, domain-agnostic `AirlockPolicyConfig` (`0` tenant literals, `0` disk reads)."""
    cfg = dict(pol or {})
    return AirlockPolicyConfig(
        case_id_stem_regex=str(cfg.get("case_id_stem_regex", r"^0*(\d{4,6})(?:[\s_-]*(R\d+))?(?=$|[\s_.-])")),
        case_id_fallback_regex=str(cfg.get("case_id_fallback_regex", r"0*(\d{4,6})(?:[\s_-]*(R\d+))?")),
        revision_token_regex=str(cfg.get("revision_token_regex", r"(?:^|[\s_-])(R\d+)(?=$|[\s_.-])")),
        tenant_legal_name_patterns=tuple(str(x) for x in (cfg.get("tenant_legal_name_patterns") or ())),
        tenant_offer_prefix_patterns=tuple(str(x) for x in (cfg.get("tenant_offer_prefix_patterns") or ())),
        offer_xml_markers=tuple(str(x) for x in (cfg.get("offer_xml_markers") or ())),
        internal_erp_screenshot_markers=tuple(str(x) for x in (cfg.get("internal_erp_screenshot_markers") or ())),
        internal_costing_filename_tokens=tuple(
            str(x)
            for x in (
                cfg.get("internal_costing_filename_tokens")
                or ("costing", "margin_sheet", "internal_cost", "price_calc", "bom_cost")
            )
        ),
        commercial_inspection_trigger_regex=str(
            cfg.get("commercial_inspection_trigger_regex", r"(?i)(?:price|cost|quote|boq|rate|commercial)")
        ),
        commercial_column_header_regex=str(
            cfg.get(
                "commercial_column_header_regex",
                r"(?i)(?:unit\s*price|total\s*price|unit\s*rate|rate\s*\(|basic\s*price|amount|inr|usd|eur|margin|cost)",
            )
        ),
        technical_column_header_regex=str(
            cfg.get(
                "technical_column_header_regex",
                r"(?i)(?:tag|service|medium|liquid|material|moc|flange|connection|range|c\.?c\.?|pressure|temp|spec|qty|quantity|description|model)",
            )
        ),
        min_technical_columns_for_chiral=max(1, int(cfg.get("min_technical_columns_for_chiral", 2))),
        title_block_qtn_regex=str(
            cfg.get("title_block_qtn_regex", _DEFAULT_TITLE_BLOCK_QTN_REGEX)
        ),
        title_block_po_wo_regex=str(
            cfg.get("title_block_po_wo_regex", _DEFAULT_TITLE_BLOCK_PO_WO_REGEX)
        ),
        min_title_block_ocr_conf_bps=int(cfg.get("min_title_block_ocr_conf_bps", 8_500)),
        os_noise_prefixes=tuple(str(x) for x in (cfg.get("os_noise_prefixes") or ("~$", ".~", "._"))),
        os_noise_filenames=tuple(str(x) for x in (cfg.get("os_noise_filenames") or ("thumbs.db", ".ds_store", "desktop.ini"))),
        os_noise_extensions=tuple(str(x) for x in (cfg.get("os_noise_extensions") or (".tmp", ".bak", ".lnk", ".crdownload"))),
        ariba_gt_filename_substrings=tuple(str(x) for x in (cfg.get("ariba_gt_filename_substrings") or ())),
        docx_gt_filename_regex=str(
            cfg.get("docx_gt_filename_regex", r"^0*\d{4,6}(?:[\s_-]*R\d+)?(?:\s+TECHNICAL)?\.docx$")
        ),
        pdf_gt_filename_regex=str(
            cfg.get(
                "pdf_gt_filename_regex",
                r"^0*\d{4,6}(?:[\s_-]*R\d+)?\s+(?:TECHNICAL\s+OFFER|FINAL\s+TECH\s+OFFER)\.pdf$",
            )
        ),
    )


def load_airlock_policy_config_from_cartridge(cartridge_dir: Path | None = None) -> AirlockPolicyConfig:
    """Hydrates immutable `AirlockPolicyConfig` from active Cartridge `runtime_policies.json` (`0` tenant literals)."""
    pol = load_airlock_policy_from_cartridge(cartridge_dir)
    return build_airlock_policy_config_from_mapping(pol)


def _inspect_pdf_pre_ocr_signals(raw_bytes: bytes) -> tuple[int, int, int, str]:
    """Returns `(non_link_annots_count, buyer_markup_annots_count, page1_non_ws_chars, sample_text)`."""
    import pypdf

    non_link_count = 0
    buyer_markup_count = 0
    page1_chars = 0
    text_chunks: list[str] = []
    try:
        reader = pypdf.PdfReader(io.BytesIO(raw_bytes), strict=False)
        if reader.is_encrypted:
            reader.decrypt("")
        total_pages = len(reader.pages)
        for p_idx, page in enumerate(reader.pages):
            if p_idx < SUPPLY_TRACK_C1_PDF_FRONT_PAGE_COUNT or p_idx == total_pages - 1:
                try:
                    p_txt = page.extract_text() or ""
                    if p_idx == 0:
                        page1_chars = len("".join(p_txt.split()))
                    if p_txt.strip():
                        text_chunks.append(p_txt[:8000])
                except Exception as txt_exc:
                    _LOGGER.warning("Pre-OCR PDF text probe warning on page %s: %s", p_idx + 1, txt_exc)
            annots = page.get("/Annots")
            if not annots:
                continue
            resolved = annots.get_object() if hasattr(annots, "get_object") else annots
            if not isinstance(resolved, list):
                continue
            for a_ref in resolved:
                a_obj = a_ref.get_object() if hasattr(a_ref, "get_object") else a_ref
                if not isinstance(a_obj, dict):
                    continue
                subtype = str(a_obj.get("/Subtype") or "").strip()
                if not subtype or subtype == "/Link":
                    continue
                non_link_count += 1
                subj = str(a_obj.get("/Subj") or "").strip().upper()
                if subtype in _PDF_REVIEW_MARKUP_SUBTYPES and _SHX_SUBJ_DEFAULT not in subj:
                    buyer_markup_count += 1
    except Exception as pdf_exc:
        _LOGGER.warning("Pre-OCR PDF structural inspection failed: %s", pdf_exc)
        return (-1, 0, 0, "")

    return (non_link_count, buyer_markup_count, page1_chars, "\n".join(text_chunks))


def _inspect_spreadsheet_columns(
    raw_bytes: bytes,
    *,
    source_format: Literal["XLSX", "BIFF8_XLS", "CSV"],
    policy: AirlockPolicyConfig,
) -> tuple[int, int, int]:
    """Counts `(technical_cols, commercial_cols, hidden_sheet_commercial_cols)`.

    The first two come from the best header row of the visible sheets. The third is the most
    commercial headers found on any hidden sheet: those sheets survive both raw promotion and
    chiral redaction untouched, so the caller must not admit the workbook when it is non-zero.
    """
    tech_re = re.compile(policy.technical_column_header_regex, re.IGNORECASE)
    comm_re = re.compile(policy.commercial_column_header_regex, re.IGNORECASE)

    best_tech = 0
    best_comm = 0
    hidden_comm = 0
    scan_rows = SUPPLY_TRACK_C1_CHIRAL_HEADER_SCAN_ROWS

    def _score_hidden_rows(rows: list[list[str]]) -> None:
        nonlocal hidden_comm
        for row in rows[:scan_rows]:
            hidden_comm = max(hidden_comm, sum(1 for c in row if c and comm_re.search(c)))

    def _score_rows(rows: list[list[str]]) -> None:
        nonlocal best_tech, best_comm
        for row in rows[:scan_rows]:
            t_cnt = sum(1 for c in row if c and tech_re.search(c))
            c_cnt = sum(1 for c in row if c and comm_re.search(c))
            if (c_cnt > best_comm) or (c_cnt == best_comm and t_cnt > best_tech):
                best_comm = c_cnt
                best_tech = t_cnt

    if source_format == "XLSX":
        import openpyxl

        wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=False, keep_vba=False)
        try:
            for ws in wb.worksheets:
                rows_str = [
                    [str(v).strip() if v is not None else "" for v in row]
                    for row in ws.iter_rows(max_row=scan_rows, values_only=True)
                ]
                if ws.sheet_state != "visible":
                    _score_hidden_rows(rows_str)
                else:
                    _score_rows(rows_str)
        finally:
            wb.close()
    elif source_format == "BIFF8_XLS":
        import xlrd

        try:
            wb = xlrd.open_workbook(file_contents=raw_bytes, formatting_info=False)
        except Exception as xls_exc:
            _LOGGER.warning("Pre-OCR XLS column inspection failed (fail-closed): %s", xls_exc)
            return (-1, -1, 0)
        for sheet in wb.sheets():
            rows_str = [
                [str(sheet.cell_value(r, c)).strip() for c in range(sheet.ncols)]
                for r in range(min(sheet.nrows, scan_rows))
            ]
            if getattr(sheet, "visibility", 0) != 0:
                _score_hidden_rows(rows_str)
            else:
                _score_rows(rows_str)
    else:
        txt, _codec = decode_text_with_cascade(raw_bytes)
        rows_str = [[cell.strip() for cell in row] for row in list(csv.reader(io.StringIO(txt)))[:scan_rows]]
        _score_rows(rows_str)

    return (best_tech, best_comm, hidden_comm)


def _extract_docx_plain_text_safe(raw_bytes: bytes) -> str:
    xml_chunks: list[str] = []
    with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
        for member in zf.namelist():
            if member.startswith("word/") and member.endswith(".xml"):
                xml_chunks.append(zf.read(member).decode("utf-8", errors="ignore"))
    plain = re.sub(r"<[^>]+>", " ", " ".join(xml_chunks))
    return re.sub(r"\s+", " ", plain).strip()


def _matches_subvendor_to_addressee(
    text: str,
    policy: AirlockPolicyConfig,
    *,
    filename: str = "",
) -> bool:
    """Structural `'To: <tenant_legal_name>'` addressee guard with Buyer-RFQ cue exclusion (`Q-DS-03 § 4.2`)."""
    if not text or not policy.tenant_legal_name_patterns:
        return False
    escaped_or_patterns = [p.strip() for p in policy.tenant_legal_name_patterns if p.strip()]
    if not escaped_or_patterns:
        return False
    if _BUYER_RFQ_CUE_RE.search(f"{filename}\n{text[:4000]}"):
        return False
    combined = "|".join(f"(?:{p})" for p in escaped_or_patterns)
    pat = re.compile(rf"(?im)(?:^|\n|\r)\s*To\s*[:,\-]\s*[^\n\r]{{0,120}}(?:{combined})")
    return bool(pat.search(text))


def _normalize_numeric_case_code(raw_code: str, policy: AirlockPolicyConfig) -> str:
    fb_re = re.compile(policy.case_id_fallback_regex, re.IGNORECASE)
    m = fb_re.search(raw_code or "")
    if m:
        return str(int(m.group(1)))
    digits = re.search(r"(\d{3,6})", raw_code or "")
    return str(int(digits.group(1))) if digits else raw_code.strip().upper()


class TwoStageDocumentIntakeAirlockAdapter(AsyncDocumentIntakeAirlockPort):
    """Single-mode production Driven Adapter implementing `AsyncDocumentIntakeAirlockPort` (`Q-DS-03 § 4.2–4.4`)."""

    def __init__(
        self,
        *,
        blob_vault: CatalogBlobVaultPort,
        chiral_redactor: ChiralWorkbookRedactionPort,
        quarantine_container: str = DEFAULT_QUARANTINE_CONTAINER,
        sanitized_container: str = DEFAULT_REDACTED_CONTAINER,
    ) -> None:
        if blob_vault is None:
            raise ValueError("AIRLOCK_BLOB_VAULT_REQUIRED: bound CatalogBlobVaultPort is required.")
        if chiral_redactor is None:
            raise ValueError("AIRLOCK_CHIRAL_REDACTOR_REQUIRED: bound ChiralWorkbookRedactionPort is required.")
        self._blob_vault = blob_vault
        self._chiral_redactor = chiral_redactor
        self._quarantine_container = quarantine_container
        self._sanitized_container = sanitized_container

    async def _promote_sanitized_blob(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        doc_sha256: str,
        filename: str,
        raw_bytes: bytes,
    ) -> str:
        ext = Path(filename).suffix.lower().lstrip(".") or "bin"
        safe_ext = re.sub(r"[^a-z0-9]", "", ext)[:8] or "bin"
        blob_name = f"{tenant_id}/artifacts/{quote_case_uuid}/{doc_sha256}.{safe_ext}"
        receipt = await self._blob_vault.put_claim_check_blob(
            container_name=self._sanitized_container,
            content_bytes=raw_bytes,
            content_type="application/octet-stream",
            blob_name_override=blob_name,
            tenant_id=tenant_id,
        )
        return receipt.claim_check_uri

    async def classify_pre_ocr_artifact(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        active_enquiry_code: str,
        quarantine_blob_uri: str,
        normalized_relative_path: str,
        doc_sha256: str,
        policy: AirlockPolicyConfig,
    ) -> PreOcrArtifactClassification:
        active_case_num = _normalize_numeric_case_code(active_enquiry_code, policy)
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_AIRLOCK")

        fname = normalized_relative_path.replace("\\", "/").rsplit("/", 1)[-1].strip()
        fname_lower = fname.lower()
        ext = Path(fname_lower).suffix
        artifact_id = f"art-{doc_sha256[:12]}"

        def _make_result(
            disposition: AirlockDisposition,
            *,
            post_ocr_state: PostOcrVerificationState = PostOcrVerificationState.NOT_REQUIRED,
            raw_sanitized_blob_uri: str | None = None,
            redacted_projection_blob_uri: str | None = None,
            non_link_annots_count: int = 0,
            chiral_receipt: ChiralRedactionReceipt | None = None,
            diagnostic_code: str = "OK",
        ) -> PreOcrArtifactClassification:
            return PreOcrArtifactClassification(
                tenant_id=tenant_id,
                quote_case_uuid=quote_case_uuid,
                artifact_id=artifact_id,
                original_filename=fname,
                normalized_relative_path=normalized_relative_path,
                doc_sha256=doc_sha256,
                quarantine_blob_uri=quarantine_blob_uri,
                raw_sanitized_blob_uri=raw_sanitized_blob_uri,
                redacted_projection_blob_uri=redacted_projection_blob_uri,
                disposition=disposition,
                post_ocr_state=post_ocr_state,
                non_link_annots_count=non_link_annots_count,
                chiral_receipt=chiral_receipt,
                diagnostic_code=diagnostic_code,
            )

        # 1. OS & Temp Noise Quarantine
        os_prefixes = tuple(p.lower() for p in policy.os_noise_prefixes if p)
        os_names = {n.lower() for n in policy.os_noise_filenames if n}
        os_exts = tuple(e.lower() for e in policy.os_noise_extensions if e)
        if (
            not fname
            or (os_prefixes and fname_lower.startswith(os_prefixes))
            or fname_lower in os_names
            or (os_exts and fname_lower.endswith(os_exts))
        ):
            return _make_result(AirlockDisposition.QUARANTINE_OS_NOISE, diagnostic_code="OS_NOISE_FILENAME")

        # Fetch quarantined raw bytes from claim-check blob vault
        q_container, q_blob_name = _split_claim_check_uri(
            quarantine_blob_uri,
            default_container=self._quarantine_container,
        )
        raw_bytes = await self._blob_vault.get_claim_check_bytes(
            container_name=q_container,
            blob_name=q_blob_name,
            tenant_id=tenant_id,
        )
        if not raw_bytes:
            return _make_result(AirlockDisposition.QUARANTINE_OS_NOISE, diagnostic_code="ZERO_BYTE_ARTIFACT")

        # 2. Fail-closed ZIP/OpenXML security fence (ZERO silent except: pass!)
        is_zip_expected = ext in (".docx", ".xlsx", ".xlsm") or raw_bytes.startswith(ZIP_MAGIC)
        zip_members: list[str] = []
        if is_zip_expected:
            try:
                zip_members = await asyncio.to_thread(validate_zip_archive_fence, raw_bytes)
            except ArchiveSecurityFenceError as fence_exc:
                _LOGGER.warning("Airlock rejected unsafe/corrupt ZIP %s: %s", fname, fence_exc)
                return _make_result(
                    AirlockDisposition.REJECT_UNSAFE_OR_UNSUPPORTED,
                    diagnostic_code=f"ZIP_FENCE_REJECTED:{fence_exc}",
                )

        # 3. 4-Format Wall-1 Internal Costing Quarantine (Images & Costing PDFs pre-OCR/pre-VLM)
        erp_markers = tuple(m.lower() for m in policy.internal_erp_screenshot_markers if m)
        costing_tokens = tuple(t.lower() for t in policy.internal_costing_filename_tokens if t)

        if ext in (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"):
            if any(m in fname_lower for m in erp_markers) or any(t in fname_lower for t in costing_tokens):
                return _make_result(
                    AirlockDisposition.QUARANTINE_INTERNAL_COSTING,
                    diagnostic_code="WALL1_INTERNAL_ERP_COSTING_IMAGE",
                )

        # 4. Spreadsheet inspection: Chiral Turnaround Schedule vs Internal Costing Quarantine
        is_spreadsheet = (
            ext in (".xlsx", ".xlsm", ".xls", ".csv")
            or any(m.startswith("xl/") for m in zip_members)
        )
        if is_spreadsheet:
            if any(m.startswith("xl/") for m in zip_members) or (ext in (".xlsx", ".xlsm") and raw_bytes.startswith(ZIP_MAGIC)):
                fmt: Literal["XLSX", "BIFF8_XLS", "CSV"] = "XLSX"
            elif raw_bytes.startswith(OLE2_MAGIC) or ext == ".xls":
                fmt = "BIFF8_XLS"
            else:
                fmt = "CSV"

            tech_cols, comm_cols, hidden_comm_cols = await asyncio.to_thread(
                _inspect_spreadsheet_columns,
                raw_bytes,
                source_format=fmt,
                policy=policy,
            )
            if tech_cols < 0 or comm_cols < 0:
                return _make_result(
                    AirlockDisposition.REJECT_UNSAFE_OR_UNSUPPORTED,
                    diagnostic_code="XLS_BIFF8_CORRUPT_OR_UNREADABLE",
                )
            if hidden_comm_cols >= 1:
                # Neither promotion nor chiral redaction touches hidden sheets.
                return _make_result(
                    AirlockDisposition.QUARANTINE_INTERNAL_COSTING,
                    diagnostic_code="WALL1_INTERNAL_COSTING_HIDDEN_SHEET",
                )
            has_costing_token = any(t in fname_lower for t in costing_tokens)
            has_erp_marker = any(m in fname_lower for m in erp_markers)
            comm_trigger_re = re.compile(policy.commercial_inspection_trigger_regex, re.IGNORECASE)
            triggered = comm_cols >= 1 or has_costing_token or has_erp_marker or bool(comm_trigger_re.search(fname))

            if triggered:
                if (
                    comm_cols >= 1
                    and tech_cols >= policy.min_technical_columns_for_chiral
                    and not has_erp_marker
                ):
                    receipt = await self._chiral_redactor.sanitize_chiral_workbook(
                        tenant_id=tenant_id,
                        quarantine_blob_uri=quarantine_blob_uri,
                        source_sha256=doc_sha256,
                        source_format=fmt,
                        policy=policy,
                    )
                    return _make_result(
                        AirlockDisposition.CHIRAL_TURNAROUND_SCHEDULE,
                        raw_sanitized_blob_uri=None,
                        redacted_projection_blob_uri=receipt.redacted_projection_blob_uri,
                        chiral_receipt=receipt,
                        diagnostic_code="CHIRAL_TURNAROUND_REDACTED",
                    )
                if comm_cols >= 1 or has_costing_token or has_erp_marker:
                    return _make_result(
                        AirlockDisposition.QUARANTINE_INTERNAL_COSTING,
                        diagnostic_code="WALL1_INTERNAL_COSTING_SPREADSHEET",
                    )

        # 5. PDF inspection: Check non-link /Annots STRICTLY BEFORE offer-sealing (`Q-DS-03 § 4.2` / `Q-DS-46`)!
        pdf_sample_text = ""
        non_link_annots = 0
        buyer_markup_annots = 0
        page1_chars = 0
        is_pdf = ext == ".pdf" or raw_bytes.startswith(b"%PDF")
        if is_pdf:
            if any(m in fname_lower for m in erp_markers) or any(t in fname_lower for t in costing_tokens):
                return _make_result(
                    AirlockDisposition.QUARANTINE_INTERNAL_COSTING,
                    diagnostic_code="WALL1_INTERNAL_COSTING_PDF",
                )
            non_link_annots, buyer_markup_annots, page1_chars, pdf_sample_text = await asyncio.to_thread(
                _inspect_pdf_pre_ocr_signals,
                raw_bytes,
            )
            if non_link_annots < 0:
                return _make_result(
                    AirlockDisposition.REJECT_UNSAFE_OR_UNSUPPORTED,
                    diagnostic_code="PDF_CORRUPT_OR_UNREADABLE",
                )

            # Internal-costing text is checked before any admit path, including the annotated one.
            if erp_markers and any(m in pdf_sample_text.lower() for m in erp_markers):
                return _make_result(
                    AirlockDisposition.QUARANTINE_INTERNAL_COSTING,
                    diagnostic_code="WALL1_INTERNAL_COSTING_PDF_TEXT",
                )

            # Buyer-annotated prior offer / revision check runs STRICTLY BEFORE offer-sealing!
            if buyer_markup_annots >= 1:
                sanitized_uri = await self._promote_sanitized_blob(
                    tenant_id=tenant_id,
                    quote_case_uuid=quote_case_uuid,
                    doc_sha256=doc_sha256,
                    filename=fname,
                    raw_bytes=raw_bytes,
                )
                return _make_result(
                    AirlockDisposition.ADMIT_BUYER_ANNOTATED_REVISION,
                    post_ocr_state=PostOcrVerificationState.NOT_REQUIRED,
                    raw_sanitized_blob_uri=sanitized_uri,
                    non_link_annots_count=non_link_annots,
                    diagnostic_code="BUYER_ANNOTATED_REVISION_ADMITTED_PRE_SEAL",
                )

        # 6. Extract text sample for DOCX/OLE2 .doc/TXT/EML to test sub-vendor "To:" guard & offer markers
        text_sample = pdf_sample_text
        if not text_sample and any(m.startswith("word/") for m in zip_members):
            text_sample = await asyncio.to_thread(_extract_docx_plain_text_safe, raw_bytes)
        elif (
            not text_sample
            and not is_spreadsheet
            and ext != ".msg"
            and (ext == ".doc" or raw_bytes.startswith(OLE2_MAGIC))
        ):
            text_sample = await asyncio.to_thread(
                extract_ole2_doc_preview_text,
                raw_bytes,
                SUPPLY_TRACK_C1_OLE2_MAX_PREVIEW_CHARS,
            )
        elif not text_sample and ext in (".eml", ".txt", ".csv"):
            text_sample, _ = decode_text_with_cascade(raw_bytes[:65536])

        # 7. Sub-vendor structural "To: <tenant_legal_name>" addressee guard (excluding Buyer RFQs)
        if _matches_subvendor_to_addressee(text_sample, policy, filename=fname):
            sanitized_uri = await self._promote_sanitized_blob(
                tenant_id=tenant_id,
                quote_case_uuid=quote_case_uuid,
                doc_sha256=doc_sha256,
                filename=fname,
                raw_bytes=raw_bytes,
            )
            return _make_result(
                AirlockDisposition.ADMIT_SUBVENDOR_TECHNICAL_OFFER,
                post_ocr_state=PostOcrVerificationState.NOT_REQUIRED,
                raw_sanitized_blob_uri=sanitized_uri,
                non_link_annots_count=non_link_annots,
                diagnostic_code="SUBVENDOR_TO_TENANT_ADDRESSEE_GUARD",
            )

        # 8. Format-symmetric outbound current-offer & cross-case screening (strictly AFTER Rule 5 `/Annots`!)
        ariba_subs = tuple(s.lower() for s in policy.ariba_gt_filename_substrings if s)
        docx_gt_re = re.compile(policy.docx_gt_filename_regex, re.IGNORECASE)
        pdf_gt_re = re.compile(policy.pdf_gt_filename_regex, re.IGNORECASE)
        offer_markers = tuple(m.lower() for m in policy.offer_xml_markers if m)
        offer_prefixes = tuple(p.lower() for p in policy.tenant_offer_prefix_patterns if p)
        qtn_re = re.compile(policy.title_block_qtn_regex, re.IGNORECASE)
        po_wo_re = re.compile(policy.title_block_po_wo_regex, re.IGNORECASE)
        case_re = re.compile(policy.case_id_fallback_regex, re.IGNORECASE)

        has_po_wo_repeat = bool(po_wo_re.search(text_sample) or po_wo_re.search(fname))
        has_buyer_rfq_cue = bool(_BUYER_RFQ_CUE_RE.search(f"{fname}\n{text_sample[:4000]}"))

        if not has_po_wo_repeat and text_sample:
            qtn_m = qtn_re.search(text_sample)
            if qtn_m:
                detected_qtn = qtn_m.group(1).strip() if qtn_m.lastindex else qtn_m.group(0).strip()
                qtn_case_m = case_re.search(detected_qtn)
                if qtn_case_m is None:
                    trail_slice = text_sample[
                        qtn_m.start() : qtn_m.end() + SUPPLY_TRACK_C1_TITLE_BLOCK_TRAILING_SLICE_CHARS
                    ]
                    qtn_case_m = case_re.search(trail_slice)
                qtn_case_num = str(int(qtn_case_m.group(1))) if qtn_case_m else None
                if qtn_case_num is not None and active_case_num.isdigit() and qtn_case_num != active_case_num:
                    return _make_result(
                        AirlockDisposition.QUARANTINE_CROSS_CASE_MISFILE,
                        diagnostic_code="PRE_OCR_FOREIGN_CASE_MISFILE",
                    )
                return _make_result(
                    AirlockDisposition.QUARANTINE_CURRENT_QUOTE_OUTPUT,
                    diagnostic_code="PRE_OCR_QTN_TITLE_SEALED",
                )

        low_sample = text_sample.lower()
        is_sealed_offer = False
        if any(sub in fname_lower for sub in ariba_subs):
            is_sealed_offer = True
        elif is_pdf and pdf_gt_re.match(fname):
            is_sealed_offer = True
        elif ext in (".docx", ".doc") and docx_gt_re.match(fname):
            is_sealed_offer = True
        elif not has_po_wo_repeat and low_sample:
            if offer_markers and any(m in low_sample for m in offer_markers):
                is_sealed_offer = True
            elif not has_buyer_rfq_cue and offer_prefixes and any(p in low_sample for p in offer_prefixes):
                is_sealed_offer = True

        if is_sealed_offer:
            return _make_result(
                AirlockDisposition.QUARANTINE_CURRENT_QUOTE_OUTPUT,
                diagnostic_code="CURRENT_QUOTE_OUTPUT_SEALED",
            )

        # 9. Scanned / 0-glyph GA drawing title-block hold -> Stage-0B post-OCR verification
        sanitized_uri = await self._promote_sanitized_blob(
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            doc_sha256=doc_sha256,
            filename=fname,
            raw_bytes=raw_bytes,
        )
        if is_pdf and page1_chars < 15 and _SCANNED_GA_FILENAME_RE.search(fname):
            return _make_result(
                AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE,
                post_ocr_state=PostOcrVerificationState.PENDING_POST_OCR_VERIFICATION,
                raw_sanitized_blob_uri=sanitized_uri,
                non_link_annots_count=non_link_annots,
                diagnostic_code="SCANNED_GA_PENDING_TITLE_BLOCK_OCR",
            )

        return _make_result(
            AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE,
            post_ocr_state=PostOcrVerificationState.NOT_REQUIRED,
            raw_sanitized_blob_uri=sanitized_uri,
            non_link_annots_count=non_link_annots,
            diagnostic_code="ADMITTED_CLEAN_TECHNICAL",
        )

    async def verify_post_ocr_title_block(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        active_enquiry_code: str,
        pre_ocr: PreOcrArtifactClassification,
        extracted_header_text: str,
        title_block_ocr_conf_bps: int,
        policy: AirlockPolicyConfig,
    ) -> PostOcrTitleBlockVerdict:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_AIRLOCK")
        _LOGGER.debug("verify_post_ocr_title_block case=%s artifact=%s", quote_case_uuid, pre_ocr.artifact_id)
        if (
            not isinstance(title_block_ocr_conf_bps, int)
            or isinstance(title_block_ocr_conf_bps, bool)
            or not (0 <= title_block_ocr_conf_bps <= 10_000)
        ):
            raise ValueError("title_block_ocr_conf_bps must be strict int in 0..10000")

        # 1. Fail closed whenever title-block OCR confidence falls below floor (8500 bps)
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

        qtn_re = re.compile(policy.title_block_qtn_regex, re.IGNORECASE)
        po_wo_re = re.compile(policy.title_block_po_wo_regex, re.IGNORECASE)
        case_re = re.compile(policy.case_id_fallback_regex, re.IGNORECASE)

        qtn_m = qtn_re.search(extracted_header_text or "")
        po_m = po_wo_re.search(extracted_header_text or "")
        detected_qtn = qtn_m.group(1).strip() if (qtn_m and qtn_m.lastindex) else (qtn_m.group(0).strip() if qtn_m else None)
        detected_po = po_m.group(1).strip() if (po_m and po_m.lastindex) else (po_m.group(0).strip() if po_m else None)

        active_case_num = _normalize_numeric_case_code(active_enquiry_code, policy)

        # 2. Prior-order repeat drawing carrying PO / WO -> VERIFIED_ADMITTED
        if detected_po:
            return PostOcrTitleBlockVerdict(
                artifact_id=pre_ocr.artifact_id,
                doc_sha256=pre_ocr.doc_sha256,
                final_disposition=AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE,
                post_ocr_state=PostOcrVerificationState.VERIFIED_ADMITTED,
                detected_qtn_ref=detected_qtn,
                detected_po_or_wo_ref=detected_po,
                foreign_case_ref=None,
                title_block_ocr_conf_bps=title_block_ocr_conf_bps,
                diagnostic_code="TITLE_BLOCK_PO_WO_REPEAT_ADMITTED",
            )

        # 3. Title block carrying QTN NO (without PO/WO) -> active quote quarantine or foreign cross-case misfile
        if detected_qtn:
            qtn_case_m = case_re.search(detected_qtn)
            if qtn_case_m is None and qtn_m is not None:
                trail_slice = (extracted_header_text or "")[
                    qtn_m.start() : qtn_m.end() + SUPPLY_TRACK_C1_TITLE_BLOCK_TRAILING_SLICE_CHARS
                ]
                qtn_case_m = case_re.search(trail_slice)
            qtn_case_num = str(int(qtn_case_m.group(1))) if qtn_case_m else None
            if qtn_case_num is not None and active_case_num.isdigit() and qtn_case_num != active_case_num:
                return PostOcrTitleBlockVerdict(
                    artifact_id=pre_ocr.artifact_id,
                    doc_sha256=pre_ocr.doc_sha256,
                    final_disposition=AirlockDisposition.QUARANTINE_CROSS_CASE_MISFILE,
                    post_ocr_state=PostOcrVerificationState.VERIFIED_QUARANTINED,
                    detected_qtn_ref=detected_qtn,
                    detected_po_or_wo_ref=None,
                    foreign_case_ref=qtn_case_num,
                    title_block_ocr_conf_bps=title_block_ocr_conf_bps,
                    diagnostic_code="TITLE_BLOCK_FOREIGN_CASE_MISFILE",
                )
            return PostOcrTitleBlockVerdict(
                artifact_id=pre_ocr.artifact_id,
                doc_sha256=pre_ocr.doc_sha256,
                final_disposition=AirlockDisposition.QUARANTINE_CURRENT_QUOTE_OUTPUT,
                post_ocr_state=PostOcrVerificationState.VERIFIED_QUARANTINED,
                detected_qtn_ref=detected_qtn,
                detected_po_or_wo_ref=None,
                foreign_case_ref=None,
                title_block_ocr_conf_bps=title_block_ocr_conf_bps,
                diagnostic_code="TITLE_BLOCK_ACTIVE_QTN_QUARANTINED",
            )

        # 4. Check for foreign tenant offer prefix referencing another enquiry case
        for pfx in policy.tenant_offer_prefix_patterns:
            if not pfx:
                continue
            pfx_m = re.search(rf"(?i){pfx}[\s/_-]*0*(\d{{4,6}})", extracted_header_text or "")
            if pfx_m:
                ref_num = str(int(pfx_m.group(1)))
                if active_case_num.isdigit() and ref_num != active_case_num:
                    return PostOcrTitleBlockVerdict(
                        artifact_id=pre_ocr.artifact_id,
                        doc_sha256=pre_ocr.doc_sha256,
                        final_disposition=AirlockDisposition.QUARANTINE_CROSS_CASE_MISFILE,
                        post_ocr_state=PostOcrVerificationState.VERIFIED_QUARANTINED,
                        detected_qtn_ref=pfx_m.group(0),
                        detected_po_or_wo_ref=None,
                        foreign_case_ref=ref_num,
                        title_block_ocr_conf_bps=title_block_ocr_conf_bps,
                        diagnostic_code="TITLE_BLOCK_FOREIGN_PREFIX_MISFILE",
                    )

        return PostOcrTitleBlockVerdict(
            artifact_id=pre_ocr.artifact_id,
            doc_sha256=pre_ocr.doc_sha256,
            final_disposition=AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE,
            post_ocr_state=PostOcrVerificationState.VERIFIED_ADMITTED,
            detected_qtn_ref=None,
            detected_po_or_wo_ref=None,
            foreign_case_ref=None,
            title_block_ocr_conf_bps=title_block_ocr_conf_bps,
            diagnostic_code="TITLE_BLOCK_VERIFIED_ADMITTED",
        )


class DocumentIntakeAirlockAdapter(DocumentIntakeAirlockPort):
    """Sync backward-compatible Pre-Ingestion Airlock driven declaratively by `runtime_policies.json`."""

    def __init__(
        self,
        blob_vault: ArtifactBlobVaultPort | None = None,
        airlock_policy: dict[str, Any] | None = None,
    ) -> None:
        self._vault: ArtifactBlobVaultPort = blob_vault or ClaimCheckArtifactVaultAdapter()
        pol = airlock_policy if airlock_policy is not None else load_airlock_policy_from_cartridge()
        self._policy = pol

        self._case_stem_re = re.compile(
            str(pol.get("case_id_stem_regex", r"^0*(\d{4,6})(?:[\s_-]*(R\d+))?(?=$|[\s_.-])")),
            re.IGNORECASE,
        )
        self._case_fallback_re = re.compile(
            str(pol.get("case_id_fallback_regex", r"0*(\d{4,6})(?:[\s_-]*(R\d+))?")),
            re.IGNORECASE,
        )
        self._rev_token_re = re.compile(
            str(pol.get("revision_token_regex", r"(?:^|[\s_-])(R\d+)(?=$|[\s_.-])")),
            re.IGNORECASE,
        )
        self._commercial_re = re.compile(
            str(pol.get("commercial_filename_regex", r"(?:^|[\s_-])price(?:[\s_-]|$|\.)")),
            re.IGNORECASE,
        )
        self._docx_gt_re = re.compile(
            str(pol.get("docx_gt_filename_regex", r"^0*\d{4,6}(?:[\s_-]*R\d+)?(?:\s+TECHNICAL)?\.docx$")),
            re.IGNORECASE,
        )
        self._pdf_gt_re = re.compile(
            str(
                pol.get(
                    "pdf_gt_filename_regex",
                    r"^0*\d{4,6}(?:[\s_-]*R\d+)?\s+(?:TECHNICAL\s+OFFER|FINAL\s+TECH\s+OFFER)\.pdf$",
                )
            ),
            re.IGNORECASE,
        )
        self._os_prefixes = tuple(str(x).lower() for x in (pol.get("os_noise_prefixes") or ()))
        self._os_filenames = {str(x).lower() for x in (pol.get("os_noise_filenames") or ())}
        self._os_extensions = tuple(str(x).lower() for x in (pol.get("os_noise_extensions") or ()))
        self._commercial_exts = tuple(str(x).lower() for x in (pol.get("commercial_allowed_extensions") or ()))
        self._offer_xml_markers = tuple(str(x).lower() for x in (pol.get("offer_xml_markers") or ()))
        self._ariba_gt_substrings = tuple(str(x).lower() for x in (pol.get("ariba_gt_filename_substrings") or ()))
        self._exclude_seal_substrings = tuple(
            str(x).upper() for x in (pol.get("exclude_from_offer_seal_substrings") or ())
        )
        self._tenant_offer_prefixes = tuple(
            str(x).lower() for x in (pol.get("tenant_offer_prefix_patterns") or ())
        )
        self._tenant_legal_names = tuple(
            str(x).strip() for x in (pol.get("tenant_legal_name_patterns") or ()) if str(x).strip()
        )
        self._erp_markers = tuple(
            str(x).lower() for x in (pol.get("internal_erp_screenshot_markers") or ())
        )
        self._title_block_qtn_re = re.compile(
            str(
                pol.get(
                    "title_block_qtn_regex",
                    _DEFAULT_TITLE_BLOCK_QTN_REGEX,
                )
            ),
            re.IGNORECASE,
        )
        self._title_block_po_wo_re = re.compile(
            str(
                pol.get(
                    "title_block_po_wo_regex",
                    _DEFAULT_TITLE_BLOCK_PO_WO_REGEX,
                )
            ),
            re.IGNORECASE,
        )

        compiled_role_rules: list[tuple[int, PacketArtifactRole, str, re.Pattern[str]]] = []
        for r_raw in (pol.get("role_signature_rules") or ()):
            r = dict(r_raw)
            compiled_role_rules.append(
                (
                    int(r.get("weight", 0)),
                    PacketArtifactRole(str(r["role"])),
                    str(r["stratum"]),
                    re.compile(str(r.get("filename_regex", ".*")), re.IGNORECASE),
                )
            )
        for d_raw in (pol.get("datasheet_t2_prefix_rules") or ()):
            d = dict(d_raw)
            compiled_role_rules.append(
                (
                    int(d.get("weight", 92)),
                    PacketArtifactRole(str(d.get("role", PacketArtifactRole.BUYER_TECHNICAL_DATASHEET.value))),
                    str(d.get("stratum", "T2")),
                    re.compile(str(d.get("filename_regex", r"^(?:TC|TP|TL|TT|TI|TS|TW|MFL)[-_]?")), re.IGNORECASE),
                )
            )
        compiled_role_rules.sort(key=lambda item: -item[0])
        self._role_rules = tuple(compiled_role_rules)

        self._stratum_day_offsets: dict[str, int] = {
            str(k): int(v) for k, v in dict(pol.get("stratum_day_offsets") or {}).items()
        }
        ym = list(pol.get("default_year_month") or [2026, 8])
        self._default_year = int(ym[0])
        self._default_month = int(ym[1])

    def normalize_case_id(self, raw_filename_or_folder: str) -> tuple[str, str]:
        if not raw_filename_or_folder:
            return ("UNKNOWN", "R0")

        norm_path = raw_filename_or_folder.replace("\\", "/").strip("/")
        parts = [p for p in norm_path.split("/") if p]
        candidates = list(reversed(parts)) if parts else [raw_filename_or_folder]

        for candidate in candidates:
            stem_check = candidate
            for pfx in self._os_prefixes:
                if stem_check.lower().startswith(pfx):
                    stem_check = stem_check[len(pfx) :]
                    break
            m = self._case_stem_re.match(stem_check.strip())
            if m:
                raw_digits = m.group(1)
                canonical_id = str(int(raw_digits))
                raw_rev = (m.group(2) or "").upper()
                rev_label = f"R{int(raw_rev[1:])}" if (raw_rev.startswith("R") and raw_rev[1:].isdigit()) else "R0"
                return (canonical_id, rev_label)

        any_num = self._case_fallback_re.search(os.path.basename(norm_path))
        if any_num:
            canonical_id = str(int(any_num.group(1)))
            raw_rev = (any_num.group(2) or "").upper()
            rev_label = f"R{int(raw_rev[1:])}" if (raw_rev.startswith("R") and raw_rev[1:].isdigit()) else "R0"
            return (canonical_id, rev_label)

        stem = os.path.splitext(os.path.basename(norm_path))[0].strip()
        return (stem or "UNKNOWN", "R0")

    def _is_os_or_temp_noise(self, filename: str, file_path: Path | None = None) -> bool:
        lower = filename.lower().strip()
        if (
            (self._os_prefixes and lower.startswith(self._os_prefixes))
            or lower in self._os_filenames
            or (self._os_extensions and lower.endswith(self._os_extensions))
        ):
            return True
        if file_path is not None and file_path.is_file():
            try:
                if file_path.stat().st_size == 0:
                    return True
            except OSError:
                return True
        return False

    def _is_commercial_price_workbook(self, filename: str) -> bool:
        lower = filename.lower().strip()
        if not self._commercial_exts or not lower.endswith(self._commercial_exts):
            return False
        return bool(self._commercial_re.search(filename))

    def _is_ground_truth_reference_offer(
        self,
        filename: str,
        raw_bytes: bytes,
        file_path: Path | None = None,
    ) -> bool:
        lower = filename.lower().strip()
        upper = filename.upper().strip()

        if any(excl in upper for excl in self._exclude_seal_substrings):
            return False

        # PDF non-link /Annots check runs strictly BEFORE offer sealing
        sample_text = ""
        if lower.endswith(".pdf") and raw_bytes.startswith(b"%PDF"):
            _nl, buyer_markups, _p1, sample_text = _inspect_pdf_pre_ocr_signals(raw_bytes)
            if buyer_markups >= 1:
                return False

        if any(sub in lower for sub in self._ariba_gt_substrings):
            return True

        if lower.endswith(".pdf") and self._pdf_gt_re.match(filename):
            return True

        if lower.endswith((".docx", ".doc")) and self._docx_gt_re.match(filename):
            return True

        if not sample_text and lower.endswith(".docx") and raw_bytes:
            try:
                zf_source: Path | io.BytesIO = (
                    file_path if (file_path is not None and file_path.is_file()) else io.BytesIO(raw_bytes)
                )
                xml_chunks: list[str] = []
                with zipfile.ZipFile(zf_source, "r") as zf:
                    for member in zf.namelist():
                        if member.startswith("word/") and member.endswith(".xml"):
                            xml_chunks.append(zf.read(member).decode("utf-8", errors="ignore"))
                plain_text = re.sub(r"<[^>]+>", " ", " ".join(xml_chunks))
                sample_text = re.sub(r"\s+", " ", plain_text).strip()
            except (zipfile.BadZipFile, OSError, KeyError) as exc:
                _LOGGER.warning("DOCX offer-marker inspection failed cleanly for %s: %s", filename, exc)
                return False
        elif not sample_text and (lower.endswith(".doc") or raw_bytes.startswith(OLE2_MAGIC)) and raw_bytes:
            sample_text = extract_ole2_doc_preview_text(raw_bytes, SUPPLY_TRACK_C1_OLE2_MAX_PREVIEW_CHARS)

        if not sample_text:
            return False

        has_buyer_rfq_cue = bool(_BUYER_RFQ_CUE_RE.search(f"{filename}\n{sample_text[:4000]}"))
        if self._tenant_legal_names and not has_buyer_rfq_cue:
            combined = "|".join(f"(?:{p})" for p in self._tenant_legal_names)
            to_pat = re.compile(rf"(?im)(?:^|\n|\r)\s*To\s*[:,\-]\s*[^\n\r]{{0,120}}(?:{combined})")
            if to_pat.search(sample_text):
                return False

        if self._title_block_po_wo_re.search(sample_text) or self._title_block_po_wo_re.search(filename):
            return False

        if self._title_block_qtn_re.search(sample_text):
            return True

        sample_lower = sample_text.lower()
        if self._offer_xml_markers and any(marker in sample_lower for marker in self._offer_xml_markers):
            return True
        if (
            not has_buyer_rfq_cue
            and self._tenant_offer_prefixes
            and any(prefix in sample_lower for prefix in self._tenant_offer_prefixes)
        ):
            return True

        return False

    def _classify_admitted_role_and_stratum(self, filename: str) -> tuple[PacketArtifactRole, str]:
        """Evaluates declarative weighted `role_signature_rules` without procedural if/elif chains."""
        for _weight, role_enum, stratum_str, regex in self._role_rules:
            if regex.search(filename):
                return (role_enum, stratum_str)
        return (PacketArtifactRole.TECHNICAL_SPEC_OR_BOQ, "T3")

    def _extract_effective_timestamp(self, filename: str, authority_stratum: str | None) -> datetime:
        # ISO (yyyy-mm-dd) is tried first; the DMY pattern is digit-anchored so it cannot match
        # inside a longer number such as the "26-08-15" in "2026-08-15".
        m_iso = re.search(r"(?<!\d)(20\d{2})-(\d{2})-(\d{2})(?:-(\d{2})-(\d{2})-(\d{2}))?(?!\d)", filename)
        if m_iso:
            y, mo, d = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
            hh = int(m_iso.group(4) or 9)
            mm = int(m_iso.group(5) or 0)
            ss = int(m_iso.group(6) or 0)
            try:
                return datetime(y, mo, d, hh, mm, ss, tzinfo=timezone.utc)
            except ValueError as exc:
                _LOGGER.warning("Ignoring invalid ISO timestamp in filename %s: %s", filename, exc)

        m_dmy = re.search(r"(?<!\d)(\d{2})[._-](\d{2})[._-](\d{4}|\d{2})(?!\d)", filename)
        if m_dmy:
            day, month, year = int(m_dmy.group(1)), int(m_dmy.group(2)), int(m_dmy.group(3))
            if year < 100:
                year += 2000
            if 1 <= month <= 12 and 1 <= day <= 31:
                try:
                    return datetime(year, month, day, 12, 0, 0, tzinfo=timezone.utc)
                except ValueError as exc:
                    _LOGGER.warning("Ignoring invalid DMY timestamp in filename %s: %s", filename, exc)

        default_day = min(self._stratum_day_offsets.values(), default=10)
        day_val = self._stratum_day_offsets.get(authority_stratum or "", default_day)
        return datetime(self._default_year, self._default_month, day_val, 9, 0, 0, tzinfo=timezone.utc)

    def classify_and_airlock_files(
        self,
        canonical_case_id: str,
        file_paths: tuple[str, ...],
    ) -> tuple[tuple[PacketArtifactClassification, ...], tuple[PacketArtifactClassification, ...]]:
        norm_case_id, _ = self.normalize_case_id(canonical_case_id)
        admitted: list[PacketArtifactClassification] = []
        quarantined: list[PacketArtifactClassification] = []
        seen_sha256: set[str] = set()

        for idx, raw_path_str in enumerate(file_paths):
            path_obj = Path(raw_path_str)
            orig_filename = os.path.basename(raw_path_str.replace("\\", "/"))

            if path_obj.is_file():
                try:
                    raw_bytes = path_obj.read_bytes()
                except OSError:
                    raw_bytes = b""
            else:
                raw_bytes = f"SYNTHETIC_FILE::{orig_filename}".encode("utf-8")

            claim_uri, doc_sha256 = self._vault.store_claim_check_artifact(orig_filename, raw_bytes)
            sha_map = getattr(self._vault, "_sha_to_path", None)
            if isinstance(sha_map, dict) and path_obj.is_file():
                sha_map[doc_sha256] = path_obj

            if doc_sha256 in seen_sha256 and len(raw_bytes) > 0:
                continue
            seen_sha256.add(doc_sha256)

            safe_id_stem = sanitize_artifact_filename(orig_filename, max_len=48)
            artifact_id = f"ART-{norm_case_id}-{idx + 1:02d}-{doc_sha256[:8]}-{safe_id_stem}"

            if self._is_os_or_temp_noise(orig_filename, None):
                quarantined.append(
                    PacketArtifactClassification(
                        artifact_id=artifact_id,
                        original_filename=orig_filename,
                        doc_sha256=doc_sha256,
                        claim_check_blob_uri=claim_uri,
                        disposition=AirlockDisposition.QUARANTINE_OS_NOISE,
                        artifact_role=None,
                        authority_stratum=None,
                        effective_timestamp_utc=self._extract_effective_timestamp(orig_filename, None),
                    )
                )
                continue

            if self._is_commercial_price_workbook(orig_filename):
                quarantined.append(
                    PacketArtifactClassification(
                        artifact_id=artifact_id,
                        original_filename=orig_filename,
                        doc_sha256=doc_sha256,
                        claim_check_blob_uri=claim_uri,
                        disposition=AirlockDisposition.QUARANTINE_INTERNAL_COSTING,
                        artifact_role=None,
                        authority_stratum=None,
                        effective_timestamp_utc=self._extract_effective_timestamp(orig_filename, None),
                    )
                )
                continue

            if self._is_ground_truth_reference_offer(
                orig_filename,
                raw_bytes,
                path_obj if path_obj.is_file() else None,
            ):
                quarantined.append(
                    PacketArtifactClassification(
                        artifact_id=artifact_id,
                        original_filename=orig_filename,
                        doc_sha256=doc_sha256,
                        claim_check_blob_uri=claim_uri,
                        disposition=AirlockDisposition.QUARANTINE_CURRENT_QUOTE_OUTPUT,
                        artifact_role=None,
                        authority_stratum=None,
                        effective_timestamp_utc=self._extract_effective_timestamp(orig_filename, None),
                    )
                )
                continue

            if self._is_os_or_temp_noise(orig_filename, path_obj if path_obj.exists() else None):
                quarantined.append(
                    PacketArtifactClassification(
                        artifact_id=artifact_id,
                        original_filename=orig_filename,
                        doc_sha256=doc_sha256,
                        claim_check_blob_uri=claim_uri,
                        disposition=AirlockDisposition.QUARANTINE_OS_NOISE,
                        artifact_role=None,
                        authority_stratum=None,
                        effective_timestamp_utc=self._extract_effective_timestamp(orig_filename, None),
                    )
                )
                continue

            role, stratum = self._classify_admitted_role_and_stratum(orig_filename)
            admitted.append(
                PacketArtifactClassification(
                    artifact_id=artifact_id,
                    original_filename=orig_filename,
                    doc_sha256=doc_sha256,
                    claim_check_blob_uri=claim_uri,
                    disposition=AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE,
                    artifact_role=role,
                    authority_stratum=stratum,
                    effective_timestamp_utc=self._extract_effective_timestamp(orig_filename, stratum),
                )
            )

        return (tuple(admitted), tuple(quarantined))


FourGateIntakeAirlockAdapter = DocumentIntakeAirlockAdapter
FourGateAirlockAdapter = DocumentIntakeAirlockAdapter
ArtifactClaimCheckVaultAdapter = ClaimCheckArtifactVaultAdapter

__all__ = [
    "ArtifactClaimCheckVaultAdapter",
    "DocumentIntakeAirlockAdapter",
    "FourGateAirlockAdapter",
    "FourGateIntakeAirlockAdapter",
    "TwoStageDocumentIntakeAirlockAdapter",
    "load_airlock_policy_config_from_cartridge",
    "load_airlock_policy_from_cartridge",
]
