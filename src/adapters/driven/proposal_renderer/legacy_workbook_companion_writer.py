"""Legacy BIFF8 `.xls` Clean-License OpenXML Companion Turnaround Writer (`Q-DS-21`).

Coordinates (`RULE-03`):
- [Row 3: System of State & Flow + Row 5: System of Compliance x Col 1: Pure-Python `xlrd` (BSD) -> `openpyxl` (MIT) Companion Writer]
- Is It a Sidecar?: NO (`0` LibreOffice / `soffice` subprocesses, `0` GPL dependencies, `0` disk writes).

Reads legacy BIFF8 OLE2 `.xls` files read-only via `xlrd`, mirrors sheets/visibility/coordinates/merges
into a clean OpenXML `.xlsx` workbook (converting numeric cells to exact `int`/`Decimal` with `0` binary
float arithmetic), applies `P-15`, `Wall-1`, locked-metadata, hidden-sheet, merged-cell & OWASP guards,
appends a `"Turnaround_Import_Guide"` worksheet, and verifies structural conservation post-save.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
import hashlib
import io
from uuid import UUID

import openpyxl
from openpyxl.cell.cell import MergedCell
from openpyxl.utils.cell import coordinate_to_tuple
import xlrd

from src.adapters.driven.proposal_renderer.buyer_turnaround_sheet_filler import (
    BuyerFormulaOverwriteError,
    BuyerMergedCellCollisionError,
    BuyerWorkbookSecurityError,
    LockedPortalMetadataCellGuard,
    _extract_openpyxl_column_headers,
    _is_excel_formula_value,
    _prepare_strict_turnaround_cell_value,
    assert_turnaround_p15_admitted,
    capture_workbook_fingerprint,
    verify_workbook_structural_conservation,
)
from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    PostOcrVerificationState,
)
from src.core.contexts.proposal_closure.output_template_contracts import (
    MAX_TEMPLATE_ARCHIVE_BYTES,
)
from src.core.ports.driven.proposal_release_ports import (
    HiddenSheetMutationForbiddenError,
    LockedPortalMetadataCellError,
    PortalTurnaroundWriterPort,
    WorkbookStructuralConservationError,
)
from src.core.shared_kernel.constitutional_walls import WALL_1_COMMERCIAL_SCOPE_NOTICE
from src.core.shared_kernel.proposal_release_contracts import (
    PortalTurnaroundFormatKind,
    TurnaroundCellWriteSpec,
    TurnaroundFillReceipt,
)

BIFF8_OLE2_MAGIC: bytes = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
COMPANION_IMPORT_GUIDE_SHEET_NAME: str = "Turnaround_Import_Guide"
BIFF8_COMPANION_NOTICE_CODE: str = "BIFF8_LEGACY_COMPANION_XLSX_EMITTED"
_OPENXML_XLSX_MEDIA_TYPE: str = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)


def _convert_xlrd_cell_exact(cell: xlrd.sheet.Cell, datemode: int) -> object:
    """Converts one `xlrd` cell to an exact Python/openpyxl scalar (`0` binary float retention)."""
    ctype = cell.ctype
    raw_val = cell.value
    if ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
        return None
    if ctype == xlrd.XL_CELL_TEXT:
        return str(raw_val)
    if ctype == xlrd.XL_CELL_BOOLEAN:
        return bool(raw_val)
    if ctype == xlrd.XL_CELL_ERROR:
        return xlrd.error_text_from_code.get(raw_val, "#ERROR!")
    if ctype == xlrd.XL_CELL_DATE:
        try:
            return xlrd.xldate.xldate_as_datetime(raw_val, datemode)
        except (ValueError, OverflowError, xlrd.xldate.XLDateError):
            pass
    if ctype in (xlrd.XL_CELL_NUMBER, xlrd.XL_CELL_DATE):
        try:
            dec = Decimal(str(raw_val))
        except InvalidOperation as exc:
            raise WorkbookStructuralConservationError(
                f"INVALID_LEGACY_NUMERIC_CELL:{raw_val!r}"
            ) from exc
        if not dec.is_finite():
            raise WorkbookStructuralConservationError(
                f"NON_FINITE_LEGACY_NUMERIC_CELL:{raw_val!r}"
            )
        if dec == dec.to_integral_value() and abs(dec) < Decimal("1000000000000000"):
            return int(dec)
        return dec
    return str(raw_val)


def _xlrd_visibility_to_openpyxl_state(visibility: int) -> str:
    if visibility == 1:
        return "hidden"
    if visibility == 2:
        return "veryHidden"
    return "visible"


def _open_biff8_readonly(source_bytes: bytes) -> xlrd.Book:
    if not source_bytes or len(source_bytes) > MAX_TEMPLATE_ARCHIVE_BYTES:
        raise BuyerWorkbookSecurityError(
            f"LEGACY_BIFF8_SIZE_VIOLATION: empty or exceeds {MAX_TEMPLATE_ARCHIVE_BYTES} B ceiling."
        )
    if not source_bytes.startswith(BIFF8_OLE2_MAGIC):
        raise BuyerWorkbookSecurityError(
            "LEGACY_BIFF8_INVALID_OLE2_MAGIC: expected OLE2 Compound Document header."
        )
    try:
        return xlrd.open_workbook(file_contents=source_bytes, formatting_info=True)
    except NotImplementedError:
        try:
            return xlrd.open_workbook(file_contents=source_bytes, formatting_info=False)
        except Exception as exc:
            raise BuyerWorkbookSecurityError(
                f"LEGACY_BIFF8_PARSE_ERROR: {exc}"
            ) from exc
    except Exception as exc:
        raise BuyerWorkbookSecurityError(
            f"LEGACY_BIFF8_PARSE_ERROR: {exc}"
        ) from exc


def _mirror_biff8_to_openpyxl(book: xlrd.Book) -> openpyxl.Workbook:
    if book.nsheets < 1:
        raise WorkbookStructuralConservationError("LEGACY_BIFF8_CONTAINS_ZERO_SHEETS")
    wb = openpyxl.Workbook()
    default_ws = wb.active
    assert default_ws is not None
    wb.remove(default_ws)

    for sheet_idx in range(book.nsheets):
        src_sheet = book.sheet_by_index(sheet_idx)
        dst_ws = wb.create_sheet(title=src_sheet.name)
        dst_ws.sheet_state = _xlrd_visibility_to_openpyxl_state(
            int(getattr(src_sheet, "visibility", 0))
        )
        for r_idx in range(src_sheet.nrows):
            for c_idx in range(src_sheet.ncols):
                src_cell = src_sheet.cell(r_idx, c_idx)
                exact_val = _convert_xlrd_cell_exact(src_cell, book.datemode)
                if exact_val is not None:
                    dst_ws.cell(row=r_idx + 1, column=c_idx + 1, value=exact_val)
        for rlo, rhi, clo, chi in getattr(src_sheet, "merged_cells", ()):
            if rhi > rlo and chi > clo:
                dst_ws.merge_cells(
                    start_row=rlo + 1,
                    start_column=clo + 1,
                    end_row=rhi,
                    end_column=chi,
                )
    return wb


class LegacyWorkbookCompanionWriter(PortalTurnaroundWriterPort):
    """Pure in-memory BIFF8 `.xls` -> clean OpenXML `.xlsx` companion turnaround writer."""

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
        if format_kind is not PortalTurnaroundFormatKind.LEGACY_BIFF8_COMPANION_WORKBOOK:
            raise ValueError(
                f"UNSUPPORTED_FORMAT_KIND_FOR_LEGACY_COMPANION_WRITER:{format_kind!r}"
            )

        assert_turnaround_p15_admitted(
            tenant_id=tenant_id,
            airlock_disposition=airlock_disposition,
            post_ocr_state=post_ocr_state,
            source_sanitized_blob_uri=source_sanitized_blob_uri,
            redacted_projection_blob_uri=redacted_projection_blob_uri,
        )

        source_sha256 = hashlib.sha256(source_bytes).hexdigest()
        book = _open_biff8_readonly(source_bytes)
        try:
            wb = _mirror_biff8_to_openpyxl(book)
        finally:
            book.release_resources()

        guard = LockedPortalMetadataCellGuard(locked_header_regexes)
        guide_sheet_name = COMPANION_IMPORT_GUIDE_SHEET_NAME
        suffix_idx = 1
        while guide_sheet_name in wb.sheetnames:
            guide_sheet_name = f"{COMPANION_IMPORT_GUIDE_SHEET_NAME}_{suffix_idx}"[:31]
            suffix_idx += 1

        try:
            before_fp = capture_workbook_fingerprint(wb)
            written_targets: set[tuple[str, str]] = set()
            escaped_count = 0
            audit_entries: list[tuple[str, str, str, str]] = []

            for write in cell_writes:
                if write.sheet_name not in wb.sheetnames:
                    raise WorkbookStructuralConservationError(
                        f"LEGACY_COMPANION_SHEET_NOT_FOUND:{write.sheet_name!r} not in {wb.sheetnames!r}"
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

            guide_ws = wb.create_sheet(title=guide_sheet_name)
            guide_ws.append(["Field", "Value"])
            guide_ws.append(["Companion Notice Code", BIFF8_COMPANION_NOTICE_CODE])
            guide_ws.append(["Source Legacy BIFF8 SHA-256", source_sha256])
            guide_ws.append(["Source Artifact ID", str(source_artifact_id)])
            guide_ws.append(
                [
                    "Commercial Scope Notice",
                    (
                        WALL_1_COMMERCIAL_SCOPE_NOTICE
                        if not pricing_in_scope
                        else "Commercial Pricing Scope Enabled"
                    ),
                ]
            )
            guide_ws.append(
                [
                    "Operator Import Instruction",
                    (
                        "Legacy BIFF8 (.xls) source was mirrored read-only into clean OpenXML (.xlsx) "
                        "preserving sheet order, visibility, merges, and coordinates with zero macro execution. "
                        "Copy filled cells from the mirrored tabs into the buyer portal upload or attach directly."
                    ),
                ]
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
            allow_extra_sheet_names=frozenset({guide_sheet_name}),
        )
        out_sha = hashlib.sha256(out_bytes).hexdigest()
        return TurnaroundFillReceipt(
            format_kind=format_kind,
            source_artifact_id=source_artifact_id,
            source_sanitized_blob_uri=source_sanitized_blob_uri,
            redacted_projection_blob_uri=redacted_projection_blob_uri,
            output_filename=f"turnaround-companion-{out_sha[:12]}.xlsx",
            output_media_type=_OPENXML_XLSX_MEDIA_TYPE,
            output_bytes=out_bytes,
            output_sha256=out_sha,
            filled_cells_count=len(cell_writes),
            preserved_formula_cells_count=preserved_formulas,
            owasp_escaped_cells_count=escaped_count,
            hidden_sheets_verified_intact=True,
            wall1_zero_price_verified=not pricing_in_scope,
            companion_notice_code=BIFF8_COMPANION_NOTICE_CODE,
            cell_audit_entries=tuple(audit_entries),
        )


__all__: tuple[str, ...] = (
    "BIFF8_COMPANION_NOTICE_CODE",
    "BIFF8_OLE2_MAGIC",
    "COMPANION_IMPORT_GUIDE_SHEET_NAME",
    "LegacyWorkbookCompanionWriter",
)
