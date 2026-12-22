"""Consolidated Buyer RFI / Technical Query Clarification Pack Exporter (`Q-DS-37`).

Coordinates (`RULE-03`):
- [Row 6: Document Rendering & Export + Row 5: System of Compliance x Col 1: Pure In-Memory Synchronous Exporter]
- Is It a Sidecar?: NO (`0` disk writes, `0` hardcoded tenant strings, `0` binary floats, `0` Wall-1 currency leaks).

Implements `RfiClarificationPackRendererPort`, rendering group-deduplicated buyer clarification items into
genuine in-memory `.docx` (`python-docx`), `.pdf` (`WeasyPrintProposalPdfRenderer.render_html_to_pdf_bytes`),
and `.xlsx` (`openpyxl` with OWASP formula neutralization) artifacts with exact SHA-256 digests.
"""

from __future__ import annotations

import hashlib
from html import escape as html_escape
import io
from uuid import UUID

import docx
from docx.shared import Pt
import openpyxl

from src.adapters.driven.proposal_renderer.buyer_turnaround_sheet_filler import (
    WALL1_CURRENCY_TOKEN_RE,
)
from src.adapters.driven.proposal_renderer.weasyprint_pdf_renderer import (
    WeasyPrintProposalPdfRenderer,
)
from src.core.contexts.proposal_closure.output_template_contracts import (
    escape_spreadsheet_formula_cell,
)
from src.core.ports.driven.proposal_outbox_renderer_port import (
    ConsolidatedRfiQuestionItem,
    RenderedRfiPackBytes,
    RfiClarificationPackRendererPort,
    RfiExportFormat,
)
from src.core.shared_kernel.constitutional_walls import WALL_1_COMMERCIAL_SCOPE_NOTICE


def _assert_no_wall1_currency_token(text: str, field_name: str) -> None:
    if text and WALL1_CURRENCY_TOKEN_RE.search(text):
        raise ValueError(
            f"WALL1_CURRENCY_TOKEN_FORBIDDEN_IN_RFI_PACK:{field_name}"
        )


def _validate_rfi_pack_inputs(
    *,
    rfi_pack_seq: int,
    quote_reference_code: str,
    buyer_display_name: str,
    items: tuple[ConsolidatedRfiQuestionItem, ...],
    export_format: RfiExportFormat,
) -> None:
    if (
        isinstance(rfi_pack_seq, bool)
        or not isinstance(rfi_pack_seq, int)
        or rfi_pack_seq < 1
        or rfi_pack_seq > 999
    ):
        raise ValueError(f"RFI_PACK_SEQ_OUT_OF_RANGE:{rfi_pack_seq!r}")

    if not isinstance(export_format, RfiExportFormat):
        raise ValueError(f"UNSUPPORTED_RFI_EXPORT_FORMAT:{export_format!r}")

    if not (quote_reference_code or "").strip():
        raise ValueError("EMPTY_QUOTE_REFERENCE_CODE_IN_RFI_PACK")
    if not (buyer_display_name or "").strip():
        raise ValueError("EMPTY_BUYER_DISPLAY_NAME_IN_RFI_PACK")

    _assert_no_wall1_currency_token(quote_reference_code, "quote_reference_code")
    _assert_no_wall1_currency_token(buyer_display_name, "buyer_display_name")

    seen_group_keys: set[tuple[str, str, str]] = set()
    seen_codes: set[str] = set()
    for item in items:
        code_norm = (item.rfi_code or "").strip()
        if not code_norm:
            raise ValueError("EMPTY_RFI_CODE_IN_RFI_PACK")
        if code_norm in seen_codes:
            raise ValueError(f"DUPLICATE_RFI_CODE:{code_norm}")
        seen_codes.add(code_norm)

        dedup_key = (
            item.spec_group_id,
            item.topic_code,
            item.missing_or_conflicting_slot_id,
        )
        if dedup_key in seen_group_keys:
            raise ValueError(f"DUPLICATE_RFI_ITEM_GROUP_KEY:{dedup_key}")
        seen_group_keys.add(dedup_key)

        _assert_no_wall1_currency_token(item.rfi_code, "rfi_code")
        _assert_no_wall1_currency_token(item.question_text, "question_text")
        _assert_no_wall1_currency_token(
            item.engineering_impact_note, "engineering_impact_note"
        )
        _assert_no_wall1_currency_token(
            item.source_doc_citation, "source_doc_citation"
        )
        if item.buyer_reply_value is not None:
            _assert_no_wall1_currency_token(
                item.buyer_reply_value, "buyer_reply_value"
            )


class RfiClarificationPackExporter(RfiClarificationPackRendererPort):
    """Pure synchronous in-memory Buyer RFI / TQ clarification pack exporter (`.docx`, `.pdf`, `.xlsx`)."""

    def __init__(
        self,
        *,
        pdf_renderer: WeasyPrintProposalPdfRenderer | None = None,
    ) -> None:
        self._pdf_renderer = pdf_renderer or WeasyPrintProposalPdfRenderer()

    def _render_docx(
        self,
        *,
        rfi_pack_seq: int,
        quote_reference_code: str,
        buyer_display_name: str,
        items: tuple[ConsolidatedRfiQuestionItem, ...],
    ) -> bytes:
        doc = docx.Document()
        normal_style = doc.styles["Normal"]
        normal_style.font.name = "Calibri"
        normal_style.font.size = Pt(10)

        h = doc.add_paragraph()
        h.add_run(
            f"CONSOLIDATED TECHNICAL CLARIFICATION REQUEST — RFI-{rfi_pack_seq:03d}"
        ).bold = True
        doc.add_paragraph(
            f"Quote Reference: {quote_reference_code} | Buyer: {buyer_display_name}"
        )
        doc.add_paragraph(WALL_1_COMMERCIAL_SCOPE_NOTICE)

        tbl = doc.add_table(rows=1, cols=10)
        headers = (
            "RFI Code",
            "Spec Group",
            "Affected Tags",
            "Total Qty",
            "Topic",
            "Missing / Conflicting Slot",
            "Clarification Question",
            "Engineering Impact",
            "Source Citation",
            "Status / Buyer Reply",
        )
        for idx, title in enumerate(headers):
            tbl.rows[0].cells[idx].text = title

        for item in items:
            row_cells = tbl.add_row().cells
            row_cells[0].text = item.rfi_code
            row_cells[1].text = item.spec_group_id
            row_cells[2].text = ", ".join(item.affected_tag_numbers)
            row_cells[3].text = str(item.affected_quantity_total)
            row_cells[4].text = item.topic_code
            row_cells[5].text = item.missing_or_conflicting_slot_id
            row_cells[6].text = item.question_text
            row_cells[7].text = item.engineering_impact_note
            row_cells[8].text = item.source_doc_citation
            status_reply = (
                f"{item.status.value} | Reply: {item.buyer_reply_value}"
                if item.buyer_reply_value
                else item.status.value
            )
            row_cells[9].text = status_reply

        buf = io.BytesIO()
        doc.save(buf)
        return buf.getvalue()

    def _render_pdf(
        self,
        *,
        rfi_pack_seq: int,
        quote_reference_code: str,
        buyer_display_name: str,
        items: tuple[ConsolidatedRfiQuestionItem, ...],
    ) -> tuple[bytes, int]:
        rows_html = "".join(
            "<tr>"
            f"<td><strong>{html_escape(item.rfi_code)}</strong></td>"
            f"<td>{html_escape(item.spec_group_id)}</td>"
            f"<td>{html_escape(', '.join(item.affected_tag_numbers))}</td>"
            f"<td>{item.affected_quantity_total}</td>"
            f"<td>{html_escape(item.topic_code)} / {html_escape(item.missing_or_conflicting_slot_id)}</td>"
            f"<td>{html_escape(item.question_text)}</td>"
            f"<td>{html_escape(item.engineering_impact_note)}</td>"
            f"<td>{html_escape(item.source_doc_citation)}</td>"
            f"<td>{html_escape(item.status.value)}"
            + (f"<br/><em>{html_escape(item.buyer_reply_value)}</em>" if item.buyer_reply_value else "")
            + "</td></tr>"
            for item in items
        )
        if not rows_html:
            rows_html = '<tr><td colspan="9">No open technical clarification items.</td></tr>'

        html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>RFI-{rfi_pack_seq:03d} — {html_escape(quote_reference_code)}</title>
  <style>
    @page {{ size: A4 landscape; margin: 15mm 12mm; }}
    body {{ font-family: "DejaVu Sans", sans-serif; font-size: 8.5pt; color: #18181b; }}
    h1 {{ font-size: 12.5pt; margin: 0 0 4px 0; }}
    .scope {{ background: #eff6ff; border-left: 4px solid #1d4ed8; padding: 5px 8px; margin: 6px 0; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 7.8pt; }}
    th, td {{ border: 1px solid #cbd5e1; padding: 4px 6px; text-align: left; vertical-align: top; }}
    th {{ background: #f1f5f9; }}
  </style>
</head>
<body>
  <h1>Consolidated Technical Clarification Pack — RFI-{rfi_pack_seq:03d}</h1>
  <div><strong>Quote Reference:</strong> {html_escape(quote_reference_code)} | <strong>Buyer:</strong> {html_escape(buyer_display_name)}</div>
  <div class="scope">{html_escape(WALL_1_COMMERCIAL_SCOPE_NOTICE)}</div>
  <table>
    <thead>
      <tr>
        <th>RFI Code</th><th>Spec Group</th><th>Affected Tags</th><th>Qty</th>
        <th>Topic / Slot</th><th>Question</th><th>Engineering Impact</th>
        <th>Source Citation</th><th>Status / Reply</th>
      </tr>
    </thead>
    <tbody>{rows_html}</tbody>
  </table>
</body>
</html>"""
        return self._pdf_renderer.render_html_to_pdf_bytes(
            html_doc,
            pricing_in_scope=False,
        )

    def _render_xlsx(
        self,
        *,
        rfi_pack_seq: int,
        quote_reference_code: str,
        buyer_display_name: str,
        items: tuple[ConsolidatedRfiQuestionItem, ...],
    ) -> bytes:
        wb = openpyxl.Workbook()
        ws = wb.active
        assert ws is not None
        ws.title = f"RFI-{rfi_pack_seq:03d} Clarifications"[:31]
        ws.append(
            [
                "Quote Ref",
                "Buyer",
                "RFI Code",
                "Spec Group ID",
                "Affected Tags",
                "Affected Qty Total",
                "Topic Code",
                "Missing/Conflicting Slot",
                "Question Text",
                "Engineering Impact Note",
                "Source Citation",
                "Status",
                "Buyer Reply",
            ]
        )
        for item in items:
            ws.append(
                [
                    escape_spreadsheet_formula_cell(quote_reference_code),
                    escape_spreadsheet_formula_cell(buyer_display_name),
                    escape_spreadsheet_formula_cell(item.rfi_code),
                    escape_spreadsheet_formula_cell(item.spec_group_id),
                    escape_spreadsheet_formula_cell(", ".join(item.affected_tag_numbers)),
                    int(item.affected_quantity_total),
                    escape_spreadsheet_formula_cell(item.topic_code),
                    escape_spreadsheet_formula_cell(item.missing_or_conflicting_slot_id),
                    escape_spreadsheet_formula_cell(item.question_text),
                    escape_spreadsheet_formula_cell(item.engineering_impact_note),
                    escape_spreadsheet_formula_cell(item.source_doc_citation),
                    escape_spreadsheet_formula_cell(item.status.value),
                    escape_spreadsheet_formula_cell(item.buyer_reply_value or ""),
                ]
            )
        buf = io.BytesIO()
        wb.save(buf)
        wb.close()
        return buf.getvalue()

    def render_rfi_pack_bytes(
        self,
        *,
        rfi_pack_id: UUID,
        rfi_pack_seq: int,
        quote_reference_code: str,
        buyer_display_name: str,
        items: tuple[ConsolidatedRfiQuestionItem, ...],
        export_format: RfiExportFormat,
    ) -> RenderedRfiPackBytes:
        _validate_rfi_pack_inputs(
            rfi_pack_seq=rfi_pack_seq,
            quote_reference_code=quote_reference_code,
            buyer_display_name=buyer_display_name,
            items=items,
            export_format=export_format,
        )

        page_count: int | None = None
        if export_format is RfiExportFormat.DOCX:
            content_bytes = self._render_docx(
                rfi_pack_seq=rfi_pack_seq,
                quote_reference_code=quote_reference_code,
                buyer_display_name=buyer_display_name,
                items=items,
            )
        elif export_format is RfiExportFormat.PDF:
            content_bytes, page_count = self._render_pdf(
                rfi_pack_seq=rfi_pack_seq,
                quote_reference_code=quote_reference_code,
                buyer_display_name=buyer_display_name,
                items=items,
            )
        elif export_format is RfiExportFormat.XLSX:
            content_bytes = self._render_xlsx(
                rfi_pack_seq=rfi_pack_seq,
                quote_reference_code=quote_reference_code,
                buyer_display_name=buyer_display_name,
                items=items,
            )
        else:
            raise ValueError(f"UNSUPPORTED_RFI_EXPORT_FORMAT:{export_format!r}")

        return RenderedRfiPackBytes(
            rfi_pack_id=rfi_pack_id,
            rfi_pack_seq=rfi_pack_seq,
            export_format=export_format,
            content_bytes=content_bytes,
            content_sha256=hashlib.sha256(content_bytes).hexdigest(),
            page_count=page_count,
        )


__all__: tuple[str, ...] = ("RfiClarificationPackExporter",)
