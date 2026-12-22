"""Delimited CSV Portal Turnaround Schedule Writer (`Q-DS-21`).

Coordinates (`RULE-03`):
- [Row 3: System of State & Flow + Row 5: System of Compliance x Col 1: Stdlib `csv` + `io.StringIO` Writer]
- Is It a Sidecar?: NO (`0` disk writes, `0` binary floats, `0` third-party CSV engines).

Enforces `P-15` admission, allowlisted character encodings (`utf-8`, `utf-8-sig`, `cp1252`, `latin-1`),
deterministic delimiter sniffing (`",;\t|"`), A1 coordinate mapping, row-1 header & locked-column guards,
bounds & existing-formula protection, `Wall-1` currency/price blanking, OWASP formula neutralization,
and post-save CSV round-trip structural & tag conservation.
"""

from __future__ import annotations

import csv
from decimal import Decimal
import hashlib
import io
from uuid import UUID

from openpyxl.utils.cell import coordinate_to_tuple

from src.adapters.driven.proposal_renderer.buyer_turnaround_sheet_filler import (
    BuyerFormulaOverwriteError,
    BuyerMergedCellCollisionError,
    BuyerWorkbookSecurityError,
    LockedPortalMetadataCellGuard,
    WALL1_CURRENCY_TOKEN_RE,
    assert_turnaround_p15_admitted,
)
from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    PostOcrVerificationState,
)
from src.core.contexts.proposal_closure.output_template_contracts import (
    MAX_TEMPLATE_ARCHIVE_BYTES,
    escape_spreadsheet_formula_cell,
)
from src.core.ports.driven.proposal_release_ports import (
    LockedPortalMetadataCellError,
    PortalTurnaroundWriterPort,
    WorkbookStructuralConservationError,
)
from src.core.shared_kernel.proposal_release_contracts import (
    PortalTurnaroundFormatKind,
    TurnaroundCellRole,
    TurnaroundCellWriteSpec,
    TurnaroundFillReceipt,
)

ALLOWED_CSV_SOURCE_ENCODINGS: frozenset[str] = frozenset(
    {"utf-8", "utf-8-sig", "cp1252", "latin-1"}
)
_SUPPORTED_DELIMITERS: str = ",;\t|"


def _sniff_csv_delimiter(sample_text: str) -> str:
    sample = sample_text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=_SUPPORTED_DELIMITERS)
        if dialect.delimiter in _SUPPORTED_DELIMITERS:
            return dialect.delimiter
    except csv.Error:
        pass
    first_line = sample.splitlines()[0] if sample.splitlines() else sample
    best_delim = ","
    best_count = -1
    for cand in _SUPPORTED_DELIMITERS:
        cnt = first_line.count(cand)
        if cnt > best_count:
            best_count = cnt
            best_delim = cand
    return best_delim if best_count > 0 else ","


def _format_csv_cell_value(
    *,
    sheet_name: str,
    coord_norm: str,
    cell_role: TurnaroundCellRole,
    raw_value: object,
    commercial_remark_placeholder: str,
    pricing_in_scope: bool,
) -> tuple[str, bool]:
    if cell_role is TurnaroundCellRole.COMMERCIAL_RATE_OR_PRICE and not pricing_in_scope:
        if raw_value is not None:
            raise ValueError(
                f"WALL1_COMMERCIAL_CELL_MUST_BE_NONE at {sheet_name}!{coord_norm}: "
                "blanked commercial cells must pass None when pricing_in_scope=False."
            )
        return "", False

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
        return safe_ph, (safe_ph != placeholder)

    if raw_value is None:
        return "", False
    if isinstance(raw_value, bool):
        return ("TRUE" if raw_value else "FALSE"), False
    # Numbers cannot be formulas: they are written as-is, so "-40" stays a number instead of
    # becoming the text "'-40". Only string inputs go through formula escaping below.
    if isinstance(raw_value, int):
        return str(raw_value), False
    if isinstance(raw_value, Decimal):
        if not raw_value.is_finite():
            raise ValueError(
                f"NON_FINITE_DECIMAL_FORBIDDEN at {sheet_name}!{coord_norm}: {raw_value!r}"
            )
        return str(raw_value), False
    if isinstance(raw_value, str):
        raw_str = raw_value
    else:
        raise ValueError(
            f"UNSUPPORTED_TURNAROUND_CELL_VALUE_TYPE at {sheet_name}!{coord_norm}: "
            f"{type(raw_value).__name__} is forbidden (binary float/arbitrary objects disallowed)."
        )

    if not pricing_in_scope and WALL1_CURRENCY_TOKEN_RE.search(raw_str):
        raise ValueError(
            f"WALL1_CURRENCY_TOKEN_FORBIDDEN_IN_TURNAROUND at {sheet_name}!{coord_norm}"
        )

    safe_str = escape_spreadsheet_formula_cell(raw_str)
    return safe_str, (safe_str != raw_str)


class DelimitedPortalTurnaroundWriter(PortalTurnaroundWriterPort):
    """Pure in-memory stdlib `csv` portal turnaround writer with strict conservation checks."""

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
        del deviation_round_column_header_regexes, required_deviation_ids
        if format_kind is not PortalTurnaroundFormatKind.DELIMITED_SCHEDULE_CSV:
            raise ValueError(
                f"UNSUPPORTED_FORMAT_KIND_FOR_DELIMITED_CSV_WRITER:{format_kind!r}"
            )

        assert_turnaround_p15_admitted(
            tenant_id=tenant_id,
            airlock_disposition=airlock_disposition,
            post_ocr_state=post_ocr_state,
            source_sanitized_blob_uri=source_sanitized_blob_uri,
            redacted_projection_blob_uri=redacted_projection_blob_uri,
        )

        if not source_bytes:
            raise WorkbookStructuralConservationError("EMPTY_DELIMITED_TURNAROUND_SOURCE")
        if len(source_bytes) > MAX_TEMPLATE_ARCHIVE_BYTES:
            raise BuyerWorkbookSecurityError(
                f"DELIMITED_CSV_SIZE_VIOLATION: exceeds {MAX_TEMPLATE_ARCHIVE_BYTES} B ceiling."
            )

        norm_encoding = (source_encoding or "utf-8").strip().lower()
        if norm_encoding not in ALLOWED_CSV_SOURCE_ENCODINGS:
            raise ValueError(
                f"UNSUPPORTED_CSV_SOURCE_ENCODING:{source_encoding!r}; "
                f"allowed={sorted(ALLOWED_CSV_SOURCE_ENCODINGS)}"
            )

        try:
            decoded_text = source_bytes.decode(norm_encoding)
        except UnicodeDecodeError as exc:
            raise ValueError(
                f"CSV_DECODE_FAILED_FOR_ENCODING:{norm_encoding}: {exc}"
            ) from exc

        line_term = "\r\n" if "\r\n" in decoded_text else "\n"
        delimiter = _sniff_csv_delimiter(decoded_text)
        rows: list[list[str]] = list(
            csv.reader(io.StringIO(decoded_text, newline=""), delimiter=delimiter)
        )
        if not rows:
            raise WorkbookStructuralConservationError("EMPTY_DELIMITED_TURNAROUND_ROWS")

        orig_row_count = len(rows)
        orig_row_widths = tuple(len(r) for r in rows)
        orig_header_row = tuple(rows[0])
        orig_formula_count = sum(
            1 for r in rows for cell in r if isinstance(cell, str) and cell.startswith("=")
        )

        guard = LockedPortalMetadataCellGuard(locked_header_regexes)
        written_coords: set[tuple[int, int]] = set()
        escaped_count = 0
        audit_entries: list[tuple[str, str, str, str]] = []

        for write in cell_writes:
            coord_norm = write.cell_coordinate.strip().upper()
            try:
                row_1based, col_1based = coordinate_to_tuple(coord_norm)
            except ValueError as exc:
                raise ValueError(
                    f"INVALID_CSV_CELL_COORDINATE:{write.cell_coordinate!r}"
                ) from exc

            if row_1based < 1 or row_1based > len(rows):
                raise WorkbookStructuralConservationError(
                    f"CSV_ROW_OUT_OF_BOUNDS:{coord_norm} (max_rows={len(rows)})"
                )
            target_row = rows[row_1based - 1]
            if col_1based < 1 or col_1based > len(target_row):
                raise WorkbookStructuralConservationError(
                    f"CSV_COLUMN_OUT_OF_BOUNDS:{coord_norm} (row_cols={len(target_row)})"
                )

            if row_1based == 1:
                raise LockedPortalMetadataCellError(
                    f"CSV_HEADER_ROW_LOCKED:{coord_norm}"
                )

            col_headers = tuple(
                rows[r_i][col_1based - 1].strip()
                for r_i in range(min(3, len(rows)))
                if col_1based - 1 < len(rows[r_i]) and rows[r_i][col_1based - 1].strip()
            )
            existing_val = target_row[col_1based - 1]
            guard.assert_cell_writable(
                sheet_name=write.sheet_name or "CSV",
                cell_coordinate=coord_norm,
                column_headers=col_headers,
                existing_value=existing_val,
            )

            coord_key = (row_1based, col_1based)
            if coord_key in written_coords:
                raise BuyerMergedCellCollisionError(
                    f"DUPLICATE_CSV_CELL_WRITE_COLLISION:{coord_norm}"
                )

            if existing_val.startswith("="):
                raise BuyerFormulaOverwriteError(
                    f"CSV_FORMULA_OVERWRITE_FORBIDDEN:{coord_norm}: {existing_val!r}"
                )

            cell_text, was_escaped = _format_csv_cell_value(
                sheet_name=write.sheet_name or "CSV",
                coord_norm=coord_norm,
                cell_role=write.cell_role,
                raw_value=write.value,
                commercial_remark_placeholder=commercial_remark_placeholder,
                pricing_in_scope=pricing_in_scope,
            )
            target_row[col_1based - 1] = cell_text
            if was_escaped:
                escaped_count += 1
            written_coords.add(coord_key)
            audit_entries.append(
                (write.sheet_name or "CSV", coord_norm, write.cell_role.value, cell_text)
            )

        out_sio = io.StringIO(newline="")
        writer = csv.writer(out_sio, delimiter=delimiter, lineterminator=line_term)
        writer.writerows(rows)
        out_text = out_sio.getvalue()
        try:
            out_bytes = out_text.encode(norm_encoding)
        except UnicodeEncodeError as exc:
            raise ValueError(
                f"CSV_ENCODE_FAILED_FOR_ENCODING:{norm_encoding}: {exc}"
            ) from exc

        # Post-save CSV round-trip structural & tag conservation proof
        reparsed_text = out_bytes.decode(norm_encoding)
        reparsed_rows = list(
            csv.reader(io.StringIO(reparsed_text, newline=""), delimiter=delimiter)
        )
        if len(reparsed_rows) != orig_row_count:
            raise WorkbookStructuralConservationError(
                f"CSV_ROW_COUNT_DRIFT: before={orig_row_count} after={len(reparsed_rows)}"
            )
        if tuple(len(r) for r in reparsed_rows) != orig_row_widths:
            raise WorkbookStructuralConservationError("CSV_COLUMN_WIDTH_DRIFT")
        if tuple(reparsed_rows[0]) != orig_header_row:
            raise WorkbookStructuralConservationError("CSV_HEADER_ROW_MUTATED")

        after_formula_count = sum(
            1
            for r in reparsed_rows
            for cell in r
            if isinstance(cell, str) and cell.startswith("=")
        )
        if after_formula_count < orig_formula_count:
            raise WorkbookStructuralConservationError(
                f"CSV_FORMULA_CONSERVATION_VIOLATION: before={orig_formula_count} after={after_formula_count}"
            )

        if expected_tag_labels:
            corpus = "\n".join(cell for r in reparsed_rows for cell in r)
            missing_tags = sorted(
                tag for tag in expected_tag_labels if tag and tag not in corpus
            )
            if missing_tags:
                raise WorkbookStructuralConservationError(
                    f"CSV_EXPECTED_TAG_LABELS_MISSING:{missing_tags!r}"
                )

        out_sha = hashlib.sha256(out_bytes).hexdigest()
        return TurnaroundFillReceipt(
            format_kind=format_kind,
            source_artifact_id=source_artifact_id,
            source_sanitized_blob_uri=source_sanitized_blob_uri,
            redacted_projection_blob_uri=redacted_projection_blob_uri,
            output_filename=f"turnaround-{out_sha[:12]}.csv",
            output_media_type="text/csv",
            output_bytes=out_bytes,
            output_sha256=out_sha,
            filled_cells_count=len(cell_writes),
            preserved_formula_cells_count=after_formula_count,
            owasp_escaped_cells_count=escaped_count,
            hidden_sheets_verified_intact=True,
            wall1_zero_price_verified=not pricing_in_scope,
            companion_notice_code=None,
            cell_audit_entries=tuple(audit_entries),
        )


__all__: tuple[str, ...] = (
    "ALLOWED_CSV_SOURCE_ENCODINGS",
    "DelimitedPortalTurnaroundWriter",
)
