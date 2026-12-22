"""Structured Portal Turnaround `.xlsx` Writer & Conservation Guards (`Q-SS-11 § 2.6` / `Q-DS-21`).

Coordinates (`RULE-03`):
- [Row 3: System of State & Flow + Row 5: System of Compliance x Col 1: In-Process `openpyxl` Value-Only Cell Writer]
- Is It a Sidecar?: NO (`0` sidecars; preserves `100%` of original buyer worksheets, formulas, styles & hidden metadata).

Hardened Safety Invariants:
1. Conjunctive P-15 Admission & Chiral Blob URI Gate (`assert_turnaround_p15_admitted`): Fails closed on missing
   `tenant_id`, unverified post-OCR state, non-buyer airlock disposition, or malformed chiral redacted blob URIs.
2. Pre-Open Archive Fence: Rejects empty/`> 15 MiB` compressed, `> 60 MiB` uncompressed, `> 100:1` zip-bomb ratio
   (exact integer arithmetic, `0` binary floats), path traversal, and strips VBA (`keep_vba=False`) BEFORE open.
3. Formula, Hidden-Sheet, Locked-Metadata & Merged-Cell Guards: Refuses overwriting formulas (`=...`, `ArrayFormula`,
   `DataTableFormula`), hidden worksheets (`sheet_state != "visible"`), locked portal metadata cells, non-anchor
   `MergedCell` targets, and duplicate coordinate collisions.
4. Wall-1 Zero-Price & Exact Numeric Preservation (`INV-5.1`): Forbids binary `float` and `math`; accepts only
   `None`, `bool`, `int`, finite `Decimal`, and `str`; blanks `COMMERCIAL_RATE_OR_PRICE` cells to literal `None`;
   rejects currency tokens via `RS485`-safe `WALL1_CURRENCY_TOKEN_RE`; and OWASP-escapes formula-leading strings.
5. Post-Save Structural Conservation Proof (`verify_workbook_structural_conservation`): Proves sheet count/order/states,
   hidden-sheet cell-matrix SHA-256s, merged ranges, non-target row-1 headers, preserved formula counts, and `100%`
   expected tag-label survival on the re-parsed output bytes.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
import hashlib
import io
import json
import re
from uuid import UUID
import zipfile

import openpyxl
from openpyxl.cell.cell import MergedCell
from openpyxl.utils.cell import coordinate_to_tuple
from openpyxl.worksheet.formula import ArrayFormula, DataTableFormula
from openpyxl.worksheet.worksheet import Worksheet

from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    PostOcrVerificationState,
)
from src.core.contexts.proposal_closure.output_template_contracts import (
    BuyerTurnaroundCellAuditEntry,
    BuyerTurnaroundCellMapping,
    BuyerTurnaroundFillReport,
    MAX_TEMPLATE_ARCHIVE_BYTES,
    MAX_TEMPLATE_UNCOMPRESSED_BYTES,
    MAX_ZIP_COMPRESSION_RATIO,
    escape_spreadsheet_formula_cell,
)
from src.core.ports.driven.proposal_release_ports import (
    HiddenSheetMutationForbiddenError,
    LockedPortalMetadataCellError,
    PortalTurnaroundWriterPort,
    WorkbookStructuralConservationError,
)
from src.core.ports.driven.proposal_template_ports import BuyerTurnaroundSheetFillerPort
from src.core.shared_kernel.constitutional_walls import Wall1QuarantineBypassError
from src.core.shared_kernel.proposal_release_contracts import (
    PortalTurnaroundFormatKind,
    TurnaroundCellRole,
    TurnaroundCellWriteSpec,
    TurnaroundFillReceipt,
)

# RS485-safe Wall-1 currency leak regex (matches INR/USD/EUR/GBP/AED, Rs. <num>, Rs <num>, ₹, $, €, £; never RS485!)
WALL1_CURRENCY_TOKEN_RE: re.Pattern[str] = re.compile(
    r"(?:\b(?:INR|USD|EUR|GBP|AED)\b|\bRs\.\s*[0-9]|\bRs\s+[0-9]|₹|\$|€|£)",
    re.IGNORECASE | re.ASCII,
)

_P15_ALLOWED_DISPOSITIONS: frozenset[AirlockDisposition] = frozenset(
    {
        AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE,
        AirlockDisposition.CHIRAL_TURNAROUND_SCHEDULE,
        AirlockDisposition.ADMIT_BUYER_ANNOTATED_REVISION,
    }
)

_P15_VERIFIED_POST_OCR_STATES: frozenset[PostOcrVerificationState] = frozenset(
    {
        PostOcrVerificationState.NOT_REQUIRED,
        PostOcrVerificationState.VERIFIED_ADMITTED,
    }
)

_OPENXML_XLSX_MEDIA_TYPE: str = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)


class BuyerWorkbookSecurityError(ValueError):
    """Raised when an untrusted buyer `.xlsx` workbook breaches the pre-open zip-bomb or path-traversal fence."""


class BuyerFormulaOverwriteError(ValueError):
    """Raised when a cell mapping targets an existing string, array, or data-table Excel formula."""


class BuyerMergedCellCollisionError(ValueError):
    """Raised when a cell mapping targets a non-anchor `MergedCell` or collides with an already-written coordinate."""


def assert_turnaround_p15_admitted(
    *,
    tenant_id: UUID | None,
    airlock_disposition: AirlockDisposition,
    post_ocr_state: PostOcrVerificationState,
    source_sanitized_blob_uri: str,
    redacted_projection_blob_uri: str | None,
) -> None:
    """Enforces fail-closed tenant binding, conjunctive P-15 admission, and chiral redacted blob URI regex."""
    if tenant_id is None:
        raise PermissionError("TENANT_ID_REQUIRED_FOR_TURNAROUND")

    if (
        airlock_disposition not in _P15_ALLOWED_DISPOSITIONS
        or post_ocr_state not in _P15_VERIFIED_POST_OCR_STATES
    ):
        raise Wall1QuarantineBypassError(
            f"TURNAROUND_P15_ADMISSION_BLOCKED: disposition={airlock_disposition!r}, "
            f"post_ocr_state={post_ocr_state!r}"
        )

    tid_lower = str(tenant_id).lower()
    src_uri = (source_sanitized_blob_uri or "").strip()
    src_pattern = re.compile(
        rf"\Ablob://demand-rfq-sanitized/{re.escape(tid_lower)}/[^\s]+\Z",
        re.ASCII,
    )
    if ".." in src_uri or not src_pattern.fullmatch(src_uri):
        raise Wall1QuarantineBypassError(
            f"TURNAROUND_INVALID_SANITIZED_SOURCE_URI:{src_uri!r}"
        )

    chiral_pattern = re.compile(
        rf"\Ablob://demand-rfq-sanitized/{re.escape(tid_lower)}/chiral_redacted/[0-9a-f]{{16}}-[0-9a-f]{{64}}\.(?:xlsx|xls|csv)\Z",
        re.ASCII,
    )
    if airlock_disposition is AirlockDisposition.CHIRAL_TURNAROUND_SCHEDULE:
        if redacted_projection_blob_uri is None:
            raise Wall1QuarantineBypassError(
                "CHIRAL_TURNAROUND_REQUIRES_REDACTED_PROJECTION_URI"
            )
    if redacted_projection_blob_uri is not None:
        red_uri = redacted_projection_blob_uri.strip()
        if ".." in red_uri or not chiral_pattern.fullmatch(red_uri):
            raise Wall1QuarantineBypassError(
                f"TURNAROUND_INVALID_CHIRAL_REDACTED_URI:{red_uri!r}"
            )


class LockedPortalMetadataCellGuard:
    """Matches locked header/metadata regexes against coordinate, column headers (rows 1..3), and existing cell content."""

    def __init__(self, locked_header_regexes: tuple[str, ...] = ()) -> None:
        compiled: list[tuple[str, re.Pattern[str]]] = []
        for raw_rx in locked_header_regexes:
            if not isinstance(raw_rx, str) or not raw_rx:
                continue
            try:
                compiled.append((raw_rx, re.compile(raw_rx, re.IGNORECASE)))
            except re.error as exc:
                raise ValueError(f"INVALID_LOCKED_HEADER_REGEX:{raw_rx!r}: {exc}") from exc
        self._compiled: tuple[tuple[str, re.Pattern[str]], ...] = tuple(compiled)

    def assert_cell_writable(
        self,
        *,
        sheet_name: str,
        cell_coordinate: str,
        column_headers: tuple[str, ...] = (),
        existing_value: object = None,
    ) -> None:
        if not self._compiled:
            return
        candidates: list[str] = [cell_coordinate, f"{sheet_name}!{cell_coordinate}"]
        for hdr in column_headers:
            if hdr:
                candidates.append(hdr)
        if existing_value is not None:
            existing_str = _canonical_cell_text(existing_value)
            if existing_str:
                candidates.append(existing_str)

        for raw_rx, pat in self._compiled:
            for cand in candidates:
                if pat.search(cand):
                    raise LockedPortalMetadataCellError(
                        f"LOCKED_PORTAL_METADATA_CELL:{sheet_name}!{cell_coordinate} "
                        f"matched locked regex {raw_rx!r} on {cand!r}"
                    )


def _is_unsafe_zip_member(filename: str) -> bool:
    norm = filename.replace("\\", "/")
    if norm.startswith("/") or re.match(r"^[A-Za-z]:", norm):
        return True
    return any(part == ".." for part in norm.split("/"))


def _validate_buyer_xlsx_archive_fence(buyer_xlsx_bytes: bytes) -> None:
    """Pre-open zip-bomb & path-traversal security fence before `openpyxl.load_workbook` touches untrusted bytes."""
    if not buyer_xlsx_bytes or len(buyer_xlsx_bytes) > MAX_TEMPLATE_ARCHIVE_BYTES:
        raise BuyerWorkbookSecurityError(
            f"BUYER_XLSX_SIZE_VIOLATION: workbook is empty or exceeds {MAX_TEMPLATE_ARCHIVE_BYTES} B (15 MiB) ceiling."
        )
    if not buyer_xlsx_bytes.startswith(b"PK\x03\x04"):
        raise BuyerWorkbookSecurityError(
            "BUYER_XLSX_INVALID_MAGIC: expected OpenXML ZIP header (PK\\x03\\x04)."
        )
    try:
        zf = zipfile.ZipFile(io.BytesIO(buyer_xlsx_bytes), mode="r")
    except zipfile.BadZipFile as exc:
        raise BuyerWorkbookSecurityError(f"BUYER_XLSX_CORRUPT_ZIP: {exc}") from exc

    total_uncompressed = 0
    with zf:
        for info in zf.infolist():
            if _is_unsafe_zip_member(info.filename):
                raise BuyerWorkbookSecurityError(
                    f"BUYER_XLSX_PATH_TRAVERSAL: unsafe archive member {info.filename!r}."
                )
            total_uncompressed += info.file_size
            if total_uncompressed > MAX_TEMPLATE_UNCOMPRESSED_BYTES:
                raise BuyerWorkbookSecurityError(
                    f"BUYER_XLSX_ZIP_BOMB: uncompressed payload exceeds {MAX_TEMPLATE_UNCOMPRESSED_BYTES} B ceiling."
                )
            comp_sz = max(1, info.compress_size)
            if info.file_size > 65_536 and info.file_size > comp_sz * MAX_ZIP_COMPRESSION_RATIO:
                raise BuyerWorkbookSecurityError(
                    f"BUYER_XLSX_ZIP_BOMB_RATIO: member {info.filename!r} exceeds {MAX_ZIP_COMPRESSION_RATIO}:1 ratio."
                )


def _is_excel_formula_value(val: object) -> bool:
    if isinstance(val, (ArrayFormula, DataTableFormula)):
        return True
    return isinstance(val, str) and val.startswith("=")


def _canonical_cell_text(val: object) -> str:
    if val is None:
        return ""
    if isinstance(val, ArrayFormula):
        return f"ARRAY_FORMULA:{val.ref or ''}:{val.text or ''}"
    if isinstance(val, DataTableFormula):
        return f"DATA_TABLE_FORMULA:{val.ref or ''}"
    if isinstance(val, Decimal):
        return format(val.normalize(), "f") if val.is_finite() else str(val)
    return str(val)


def _hash_worksheet_matrix(ws: Worksheet) -> str:
    matrix: list[list[str]] = []
    for row in ws.iter_rows(values_only=False):
        matrix.append([f"{cell.coordinate}={_canonical_cell_text(cell.value)}" for cell in row])
    payload = json.dumps(matrix, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _snapshot_header_row1(ws: Worksheet) -> tuple[tuple[str, str], ...]:
    if ws.max_row < 1 or ws.max_column < 1:
        return ()
    entries: list[tuple[str, str]] = []
    for col_idx in range(1, ws.max_column + 1):
        cell = ws.cell(row=1, column=col_idx)
        entries.append((cell.coordinate, _canonical_cell_text(cell.value)))
    return tuple(entries)


def _extract_openpyxl_column_headers(
    ws: Worksheet,
    col_idx: int,
    max_header_rows: int = 3,
) -> tuple[str, ...]:
    headers: list[str] = []
    upper = min(max_header_rows, max(0, ws.max_row))
    for r_idx in range(1, upper + 1):
        raw_val = ws.cell(row=r_idx, column=col_idx).value
        if raw_val is not None:
            txt = _canonical_cell_text(raw_val).strip()
            if txt:
                headers.append(txt)
    return tuple(headers)


@dataclass(frozen=True, slots=True)
class WorkbookSnapshotFingerprint:
    """Pre-mutation structural fingerprint verifying zero unintended workbook drift."""

    sheet_names: tuple[str, ...]
    sheet_states: tuple[tuple[str, str], ...]
    hidden_sheet_hashes: tuple[tuple[str, str], ...]
    merged_ranges_by_sheet: tuple[tuple[str, tuple[str, ...]], ...]
    header_row1_by_sheet: tuple[tuple[str, tuple[tuple[str, str], ...]], ...]
    formula_count: int


def capture_workbook_fingerprint(wb: openpyxl.Workbook) -> WorkbookSnapshotFingerprint:
    """Captures sheet order, visibility, hidden-sheet SHA-256s, merges, row-1 headers, and formula count."""
    sheet_names = tuple(wb.sheetnames)
    sheet_states: list[tuple[str, str]] = []
    hidden_hashes: list[tuple[str, str]] = []
    merged_by_sheet: list[tuple[str, tuple[str, ...]]] = []
    header_by_sheet: list[tuple[str, tuple[tuple[str, str], ...]]] = []
    formula_count = 0

    for ws in wb.worksheets:
        state = str(ws.sheet_state or "visible")
        sheet_states.append((ws.title, state))
        if state != "visible":
            hidden_hashes.append((ws.title, _hash_worksheet_matrix(ws)))
        merged_by_sheet.append(
            (ws.title, tuple(sorted(str(rng) for rng in ws.merged_cells.ranges)))
        )
        header_by_sheet.append((ws.title, _snapshot_header_row1(ws)))
        for row in ws.iter_rows(values_only=True):
            for cell_val in row:
                if _is_excel_formula_value(cell_val):
                    formula_count += 1

    return WorkbookSnapshotFingerprint(
        sheet_names=sheet_names,
        sheet_states=tuple(sheet_states),
        hidden_sheet_hashes=tuple(hidden_hashes),
        merged_ranges_by_sheet=tuple(merged_by_sheet),
        header_row1_by_sheet=tuple(header_by_sheet),
        formula_count=formula_count,
    )


def verify_workbook_structural_conservation(
    before_fp: WorkbookSnapshotFingerprint,
    out_bytes: bytes,
    *,
    expected_tag_labels: frozenset[str] = frozenset(),
    allow_extra_sheet_names: frozenset[str] = frozenset(),
) -> int:
    """Re-parses output workbook bytes and proves 100% structural, hidden-sheet, formula & tag conservation."""
    if not out_bytes:
        raise WorkbookStructuralConservationError("EMPTY_OUTPUT_WORKBOOK_BYTES")
    try:
        out_wb = openpyxl.load_workbook(
            io.BytesIO(out_bytes),
            data_only=False,
            keep_vba=False,
        )
    except Exception as exc:
        raise WorkbookStructuralConservationError(
            f"OUTPUT_WORKBOOK_REPARSE_FAILED: {exc}"
        ) from exc

    try:
        before_set = set(before_fp.sheet_names)
        extra_allowed = set(allow_extra_sheet_names) - before_set
        filtered_out_names = tuple(
            s for s in out_wb.sheetnames if s not in extra_allowed
        )
        if filtered_out_names != before_fp.sheet_names:
            raise WorkbookStructuralConservationError(
                f"WORKBOOK_SHEET_ORDER_OR_COUNT_DRIFT: before={before_fp.sheet_names!r}, "
                f"after={filtered_out_names!r}"
            )
        unexpected = [
            s
            for s in out_wb.sheetnames
            if s not in before_set and s not in allow_extra_sheet_names
        ]
        if unexpected:
            raise WorkbookStructuralConservationError(
                f"WORKBOOK_UNEXPECTED_EXTRA_SHEETS:{unexpected!r}"
            )

        for sname, expected_state in before_fp.sheet_states:
            actual_state = str(out_wb[sname].sheet_state or "visible")
            if actual_state != expected_state:
                raise WorkbookStructuralConservationError(
                    f"WORKBOOK_SHEET_STATE_DRIFT:{sname} expected={expected_state!r} got={actual_state!r}"
                )

        for sname, expected_sha in before_fp.hidden_sheet_hashes:
            actual_sha = _hash_worksheet_matrix(out_wb[sname])
            if actual_sha != expected_sha:
                raise WorkbookStructuralConservationError(
                    f"HIDDEN_SHEET_CONTENT_DRIFT:{sname} expected={expected_sha} got={actual_sha}"
                )

        for sname, expected_merges in before_fp.merged_ranges_by_sheet:
            actual_merges = tuple(
                sorted(str(rng) for rng in out_wb[sname].merged_cells.ranges)
            )
            if actual_merges != expected_merges:
                raise WorkbookStructuralConservationError(
                    f"MERGED_CELL_RANGE_DRIFT:{sname} expected={expected_merges!r} got={actual_merges!r}"
                )

        for sname, expected_row1 in before_fp.header_row1_by_sheet:
            actual_row1 = _snapshot_header_row1(out_wb[sname])
            if actual_row1[: len(expected_row1)] != expected_row1:
                raise WorkbookStructuralConservationError(
                    f"HEADER_ROW1_DRIFT:{sname} header row mutated"
                )

        after_formulas = 0
        visible_texts: list[str] = []
        for sname in before_fp.sheet_names:
            ws = out_wb[sname]
            is_vis = str(ws.sheet_state or "visible") == "visible"
            for row in ws.iter_rows(values_only=True):
                for cell_val in row:
                    if _is_excel_formula_value(cell_val):
                        after_formulas += 1
                    if is_vis and cell_val is not None:
                        visible_texts.append(_canonical_cell_text(cell_val))

        if after_formulas < before_fp.formula_count:
            raise WorkbookStructuralConservationError(
                f"FORMULA_CONSERVATION_VIOLATION: before={before_fp.formula_count} after={after_formulas}"
            )

        if expected_tag_labels:
            corpus = "\n".join(visible_texts)
            missing_tags = sorted(
                tag for tag in expected_tag_labels if tag and tag not in corpus
            )
            if missing_tags:
                raise WorkbookStructuralConservationError(
                    f"EXPECTED_TAG_LABELS_MISSING:{missing_tags!r}"
                )

        return after_formulas
    finally:
        out_wb.close()


def _prepare_strict_turnaround_cell_value(
    *,
    sheet_name: str,
    coord_norm: str,
    cell_role: TurnaroundCellRole,
    raw_value: object,
    commercial_remark_placeholder: str,
    pricing_in_scope: bool,
) -> tuple[object, str, bool]:
    """Enforces Wall-1 zero-price blanking, exact scalar types (0 float), and OWASP escaping.

    Returns `(value_to_write_in_cell, audit_display_text, owasp_escaped)`.
    """
    if cell_role is TurnaroundCellRole.COMMERCIAL_RATE_OR_PRICE and not pricing_in_scope:
        if raw_value is not None:
            raise ValueError(
                f"WALL1_COMMERCIAL_CELL_MUST_BE_NONE at {sheet_name}!{coord_norm}: "
                "blanked commercial cells must pass None when pricing_in_scope=False."
            )
        return None, "", False

    if cell_role is TurnaroundCellRole.COMMERCIAL_REMARK_TEXT and not pricing_in_scope:
        if raw_value is not None and WALL1_CURRENCY_TOKEN_RE.search(str(raw_value)):
            raise ValueError(
                f"WALL1_CURRENCY_TOKEN_FORBIDDEN_IN_TURNAROUND at {sheet_name}!{coord_norm}"
            )
        placeholder = str(commercial_remark_placeholder or "")
        if WALL1_CURRENCY_TOKEN_RE.search(placeholder):
            raise ValueError(
                f"WALL1_CURRENCY_TOKEN_FORBIDDEN_IN_PLACEHOLDER at {sheet_name}!{coord_norm}"
            )
        safe_ph = escape_spreadsheet_formula_cell(placeholder)
        return safe_ph, safe_ph, (safe_ph != placeholder)

    if raw_value is None:
        return None, "", False

    if isinstance(raw_value, bool):
        bool_text = "TRUE" if raw_value else "FALSE"
        return bool_text, bool_text, False

    if isinstance(raw_value, int):
        return raw_value, str(raw_value), False

    if isinstance(raw_value, Decimal):
        if not raw_value.is_finite():
            raise ValueError(
                f"NON_FINITE_DECIMAL_FORBIDDEN at {sheet_name}!{coord_norm}: {raw_value!r}"
            )
        return raw_value, str(raw_value), False

    if isinstance(raw_value, str):
        if not pricing_in_scope and WALL1_CURRENCY_TOKEN_RE.search(raw_value):
            raise ValueError(
                f"WALL1_CURRENCY_TOKEN_FORBIDDEN_IN_TURNAROUND at {sheet_name}!{coord_norm}"
            )
        safe_str = escape_spreadsheet_formula_cell(raw_value)
        return safe_str, safe_str, (safe_str != raw_value)

    raise ValueError(
        f"UNSUPPORTED_TURNAROUND_CELL_VALUE_TYPE at {sheet_name}!{coord_norm}: "
        f"{type(raw_value).__name__} is forbidden (binary float/arbitrary objects disallowed)."
    )


class OpenpyxlBuyerTurnaroundSheetFiller(
    PortalTurnaroundWriterPort,
    BuyerTurnaroundSheetFillerPort,
):
    """In-place value-only structured portal `.xlsx` turnaround writer (`Q-SS-11 § 2.6` / `Q-DS-21`)."""

    def fill_buyer_turnaround_workbook(
        self,
        buyer_xlsx_bytes: bytes,
        cell_mappings: Sequence[BuyerTurnaroundCellMapping],
    ) -> tuple[bytes, BuyerTurnaroundFillReport]:
        _validate_buyer_xlsx_archive_fence(buyer_xlsx_bytes)

        wb = openpyxl.load_workbook(
            io.BytesIO(buyer_xlsx_bytes),
            data_only=False,
            keep_vba=False,
        )
        try:
            preserved_formulas = 0
            for ws in wb.worksheets:
                for row in ws.iter_rows(values_only=True):
                    for cell_val in row:
                        if _is_excel_formula_value(cell_val):
                            preserved_formulas += 1

            filled_count = 0
            escaped_count = 0
            written_targets: set[tuple[str, str]] = set()
            audit_entries: list[BuyerTurnaroundCellAuditEntry] = []

            for mapping in cell_mappings:
                if mapping.sheet_name not in wb.sheetnames:
                    raise KeyError(
                        f"Buyer turnaround sheet '{mapping.sheet_name}' not found; available: {wb.sheetnames}."
                    )
                ws = wb[mapping.sheet_name]
                coord_norm = mapping.cell_coord.strip().upper()
                target_cell = ws[coord_norm]

                if isinstance(target_cell, MergedCell):
                    raise BuyerMergedCellCollisionError(
                        f"MERGED_CELL_NON_ANCHOR_FORBIDDEN: {mapping.sheet_name}!{coord_norm} is a non-anchor MergedCell; "
                        "map only the top-left anchor coordinate."
                    )

                target_key = (mapping.sheet_name, coord_norm)
                if target_key in written_targets:
                    raise BuyerMergedCellCollisionError(
                        f"DUPLICATE_CELL_WRITE_COLLISION: {mapping.sheet_name}!{coord_norm} targeted more than once."
                    )

                existing_val = target_cell.value
                if _is_excel_formula_value(existing_val):
                    raise BuyerFormulaOverwriteError(
                        f"Refusing to overwrite buyer formula in {mapping.sheet_name}!{coord_norm}: {existing_val!r}"
                    )

                val = mapping.value
                owasp_escaped = False
                if val is None:
                    target_cell.value = None
                    value_kind = "EMPTY"
                elif isinstance(val, bool):
                    target_cell.value = "TRUE" if val else "FALSE"
                    value_kind = "STR"
                elif isinstance(val, int):
                    target_cell.value = val
                    value_kind = "INT"
                elif isinstance(val, Decimal):
                    if not val.is_finite():
                        raise ValueError(
                            f"NON_FINITE_DECIMAL_FORBIDDEN at {mapping.sheet_name}!{coord_norm}: {val!r}"
                        )
                    target_cell.value = val
                    value_kind = "DECIMAL"
                elif isinstance(val, str):
                    safe_str = escape_spreadsheet_formula_cell(val)
                    if safe_str != val:
                        escaped_count += 1
                        owasp_escaped = True
                    target_cell.value = safe_str
                    value_kind = "STR"
                else:
                    raise ValueError(
                        f"BINARY_FLOAT_OR_UNSUPPORTED_VALUE_FORBIDDEN at {mapping.sheet_name}!{coord_norm}: "
                        f"{type(val).__name__} ({val!r})"
                    )

                written_targets.add(target_key)
                filled_count += 1
                audit_entries.append(
                    BuyerTurnaroundCellAuditEntry(
                        sheet_name=mapping.sheet_name,
                        cell_coord=coord_norm,
                        value_kind=value_kind,
                        owasp_escaped=owasp_escaped,
                        provenance_note=mapping.provenance_note,
                    )
                )

            out_buf = io.BytesIO()
            wb.save(out_buf)
            out_bytes = out_buf.getvalue()
            sheet_names = tuple(wb.sheetnames)
        finally:
            wb.close()

        return (
            out_bytes,
            BuyerTurnaroundFillReport(
                filled_cells_count=filled_count,
                preserved_formula_cells_count=preserved_formulas,
                owasp_escaped_cells_count=escaped_count,
                sheet_names=sheet_names,
                output_sha256=hashlib.sha256(out_bytes).hexdigest(),
                cell_audit_log=tuple(audit_entries),
            ),
        )

    def populate_turnaround_artifact(
        self,
        *,
        tenant_id: UUID,
        format_kind: PortalTurnaroundFormatKind,
        source_artifact_id: UUID,
        airlock_disposition: AirlockDisposition,
        post_ocr_state: PostOcrVerificationState,
        source_sanitized_blob_uri: str,
        redacted_projection_blob_uri: str | None,
        source_bytes: bytes,
        source_encoding: str,
        cell_writes: tuple[TurnaroundCellWriteSpec, ...],
        commercial_remark_placeholder: str,
        locked_header_regexes: tuple[str, ...],
        expected_tag_labels: frozenset[str],
        pricing_in_scope: bool,
        deviation_round_column_header_regexes: tuple[str, ...] = (),
        required_deviation_ids: frozenset[str] = frozenset(),
    ) -> TurnaroundFillReceipt:
        del source_encoding, deviation_round_column_header_regexes, required_deviation_ids
        if format_kind is not PortalTurnaroundFormatKind.STRUCTURED_WORKBOOK_META_PRESERVING:
            raise ValueError(
                f"UNSUPPORTED_FORMAT_KIND_FOR_STRUCTURED_WORKBOOK_WRITER:{format_kind!r}"
            )

        assert_turnaround_p15_admitted(
            tenant_id=tenant_id,
            airlock_disposition=airlock_disposition,
            post_ocr_state=post_ocr_state,
            source_sanitized_blob_uri=source_sanitized_blob_uri,
            redacted_projection_blob_uri=redacted_projection_blob_uri,
        )
        _validate_buyer_xlsx_archive_fence(source_bytes)

        guard = LockedPortalMetadataCellGuard(locked_header_regexes)
        wb = openpyxl.load_workbook(
            io.BytesIO(source_bytes),
            data_only=False,
            keep_vba=False,
        )
        try:
            before_fp = capture_workbook_fingerprint(wb)
            written_targets: set[tuple[str, str]] = set()
            escaped_count = 0
            audit_entries: list[tuple[str, str, str, str]] = []

            for write in cell_writes:
                if write.sheet_name not in wb.sheetnames:
                    raise WorkbookStructuralConservationError(
                        f"TURNAROUND_SHEET_NOT_FOUND:{write.sheet_name!r} not in {wb.sheetnames!r}"
                    )
                ws = wb[write.sheet_name]
                if str(ws.sheet_state or "visible") != "visible":
                    raise HiddenSheetMutationForbiddenError(
                        f"HIDDEN_SHEET_MUTATION_FORBIDDEN:{write.sheet_name} (state={ws.sheet_state})"
                    )

                coord_norm = write.cell_coordinate.strip().upper()
                try:
                    row_idx, col_idx = coordinate_to_tuple(coord_norm)
                except ValueError as exc:
                    raise ValueError(
                        f"INVALID_TURNAROUND_CELL_COORDINATE:{write.cell_coordinate!r}"
                    ) from exc

                target_cell = ws[coord_norm]
                col_headers = _extract_openpyxl_column_headers(ws, col_idx, max_header_rows=3)
                guard.assert_cell_writable(
                    sheet_name=write.sheet_name,
                    cell_coordinate=coord_norm,
                    column_headers=col_headers,
                    existing_value=target_cell.value,
                )
                if row_idx == 1:
                    raise LockedPortalMetadataCellError(
                        f"HEADER_ROW1_MUTATION_FORBIDDEN:{write.sheet_name}!{coord_norm}"
                    )

                if isinstance(target_cell, MergedCell):
                    raise BuyerMergedCellCollisionError(
                        f"MERGED_CELL_NON_ANCHOR_FORBIDDEN:{write.sheet_name}!{coord_norm}"
                    )

                target_key = (write.sheet_name, coord_norm)
                if target_key in written_targets:
                    raise BuyerMergedCellCollisionError(
                        f"DUPLICATE_CELL_WRITE_COLLISION:{write.sheet_name}!{coord_norm}"
                    )

                if _is_excel_formula_value(target_cell.value):
                    raise BuyerFormulaOverwriteError(
                        f"FORMULA_OVERWRITE_FORBIDDEN:{write.sheet_name}!{coord_norm}"
                    )

                write_val, audit_text, was_escaped = _prepare_strict_turnaround_cell_value(
                    sheet_name=write.sheet_name,
                    coord_norm=coord_norm,
                    cell_role=write.cell_role,
                    raw_value=write.value,
                    commercial_remark_placeholder=commercial_remark_placeholder,
                    pricing_in_scope=pricing_in_scope,
                )
                target_cell.value = write_val
                if was_escaped:
                    escaped_count += 1
                written_targets.add(target_key)
                audit_entries.append(
                    (write.sheet_name, coord_norm, write.cell_role.value, audit_text)
                )

            out_buf = io.BytesIO()
            wb.save(out_buf)
            out_bytes = out_buf.getvalue()
        finally:
            wb.close()

        preserved_formulas = verify_workbook_structural_conservation(
            before_fp,
            out_bytes,
            expected_tag_labels=expected_tag_labels,
        )
        out_sha = hashlib.sha256(out_bytes).hexdigest()
        return TurnaroundFillReceipt(
            format_kind=format_kind,
            source_artifact_id=source_artifact_id,
            source_sanitized_blob_uri=source_sanitized_blob_uri,
            redacted_projection_blob_uri=redacted_projection_blob_uri,
            output_filename=f"turnaround-{out_sha[:12]}.xlsx",
            output_media_type=_OPENXML_XLSX_MEDIA_TYPE,
            output_bytes=out_bytes,
            output_sha256=out_sha,
            filled_cells_count=len(cell_writes),
            preserved_formula_cells_count=preserved_formulas,
            owasp_escaped_cells_count=escaped_count,
            hidden_sheets_verified_intact=True,
            wall1_zero_price_verified=not pricing_in_scope,
            companion_notice_code=None,
            cell_audit_entries=tuple(audit_entries),
        )


BuyerTurnaroundSheetFiller = OpenpyxlBuyerTurnaroundSheetFiller

__all__: tuple[str, ...] = (
    "BuyerFormulaOverwriteError",
    "BuyerMergedCellCollisionError",
    "BuyerTurnaroundSheetFiller",
    "BuyerWorkbookSecurityError",
    "LockedPortalMetadataCellGuard",
    "OpenpyxlBuyerTurnaroundSheetFiller",
    "WALL1_CURRENCY_TOKEN_RE",
    "WorkbookSnapshotFingerprint",
    "assert_turnaround_p15_admitted",
    "capture_workbook_fingerprint",
    "verify_workbook_structural_conservation",
)
