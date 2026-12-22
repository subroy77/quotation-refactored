"""Multi-Round Bilateral Technical/Commercial Deviation Workbook Writer (`Q-DS-21`).

Coordinates (`RULE-03`):
- [Row 3: System of State & Flow + Row 5: System of Compliance x Col 1: In-Memory `openpyxl` Bilateral Deviation Writer]
- Is It a Sidecar?: NO (`0` disk writes, `0` binary floats, `0` prior-round column overwrites).

Enforces `P-15` admission, pre-open archive fence, prior-round immutability (writes targeting columns outside
the active round header regexes raise `LockedPortalMetadataCellError`), hidden-sheet/merged-cell/formula
locks, `Wall-1` currency & commercial blanking, OWASP formula neutralization, `100%` `required_deviation_ids`
bilateral mirroring verification, and full post-save workbook structural conservation.
"""

from __future__ import annotations

import hashlib
import io
import re
from uuid import UUID

import openpyxl
from openpyxl.cell.cell import MergedCell
from openpyxl.utils.cell import coordinate_to_tuple

from src.adapters.driven.proposal_renderer.buyer_turnaround_sheet_filler import (
    BuyerFormulaOverwriteError,
    BuyerMergedCellCollisionError,
    LockedPortalMetadataCellGuard,
    _canonical_cell_text,
    _extract_openpyxl_column_headers,
    _is_excel_formula_value,
    _prepare_strict_turnaround_cell_value,
    _validate_buyer_xlsx_archive_fence,
    assert_turnaround_p15_admitted,
    capture_workbook_fingerprint,
    verify_workbook_structural_conservation,
)
from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    PostOcrVerificationState,
)
from src.core.ports.driven.proposal_release_ports import (
    HiddenSheetMutationForbiddenError,
    LockedPortalMetadataCellError,
    PortalTurnaroundWriterPort,
    WorkbookStructuralConservationError,
)
from src.core.shared_kernel.proposal_release_contracts import (
    PortalTurnaroundFormatKind,
    TurnaroundCellWriteSpec,
    TurnaroundFillReceipt,
)

_OPENXML_XLSX_MEDIA_TYPE: str = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)


def _compile_round_header_regexes(
    patterns: tuple[str, ...],
) -> tuple[tuple[str, re.Pattern[str]], ...]:
    compiled: list[tuple[str, re.Pattern[str]]] = []
    for raw_rx in patterns:
        if not isinstance(raw_rx, str) or not raw_rx:
            continue
        try:
            compiled.append((raw_rx, re.compile(raw_rx, re.IGNORECASE)))
        except re.error as exc:
            raise ValueError(
                f"INVALID_DEVIATION_ROUND_HEADER_REGEX:{raw_rx!r}: {exc}"
            ) from exc
    return tuple(compiled)


def _verify_required_deviation_ids_mirrored(
    out_bytes: bytes,
    required_deviation_ids: frozenset[str],
) -> None:
    if not required_deviation_ids:
        return
    out_wb = openpyxl.load_workbook(
        io.BytesIO(out_bytes),
        data_only=False,
        keep_vba=False,
    )
    try:
        visible_texts: list[str] = []
        for ws in out_wb.worksheets:
            if str(ws.sheet_state or "visible") != "visible":
                continue
            for row in ws.iter_rows(values_only=True):
                for cell_val in row:
                    if cell_val is not None:
                        visible_texts.append(_canonical_cell_text(cell_val))
        corpus = "\n".join(visible_texts)
        missing = sorted(
            dev_id for dev_id in required_deviation_ids if dev_id and dev_id not in corpus
        )
        if missing:
            raise WorkbookStructuralConservationError(
                f"MISSING_BILATERAL_DEVIATION_IDS:{missing!r}"
            )
    finally:
        out_wb.close()


class BilateralDeviationWorkbookWriter(PortalTurnaroundWriterPort):
    """In-memory multi-round bilateral deviation schedule writer preserving immutable prior rounds."""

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
        del source_encoding
        if format_kind is not PortalTurnaroundFormatKind.MULTI_ROUND_DEVIATION_WORKBOOK:
            raise ValueError(
                f"UNSUPPORTED_FORMAT_KIND_FOR_DEVIATION_WRITER:{format_kind!r}"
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
        round_regexes = _compile_round_header_regexes(
            deviation_round_column_header_regexes
        )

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
                        f"DEVIATION_SHEET_NOT_FOUND:{write.sheet_name!r} not in {wb.sheetnames!r}"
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
                        f"INVALID_DEVIATION_CELL_COORDINATE:{write.cell_coordinate!r}"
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
                        f"DEVIATION_HEADER_ROW_LOCKED:{write.sheet_name}!{coord_norm}"
                    )

                if round_regexes:
                    round_match = any(
                        pat.search(hdr)
                        for _raw_rx, pat in round_regexes
                        for hdr in col_headers
                    )
                    if not round_match:
                        raise LockedPortalMetadataCellError(
                            f"PRIOR_ROUND_DEVIATION_COLUMN_IMMUTABLE:{write.sheet_name}!{coord_norm} "
                            f"(headers={col_headers!r} do not match active round regexes)"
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
        _verify_required_deviation_ids_mirrored(out_bytes, required_deviation_ids)

        out_sha = hashlib.sha256(out_bytes).hexdigest()
        return TurnaroundFillReceipt(
            format_kind=format_kind,
            source_artifact_id=source_artifact_id,
            source_sanitized_blob_uri=source_sanitized_blob_uri,
            redacted_projection_blob_uri=redacted_projection_blob_uri,
            output_filename=f"deviation-turnaround-{out_sha[:12]}.xlsx",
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


__all__: tuple[str, ...] = ("BilateralDeviationWorkbookWriter",)
