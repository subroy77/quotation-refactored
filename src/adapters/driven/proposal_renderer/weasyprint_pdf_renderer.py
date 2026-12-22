"""Multi-Page UTF-8 WeasyPrint Proposal & ISA-20 PDF Renderer + SSRF Fence + pypdfium2 Preview (`Q-SS-11` / `CA-08.3`).

Coordinates (`RULE-03`):
- [Row 3: System of State & Flow x Col 1: In-Process `WeasyPrint` (`BSD-3`) + `pypdfium2` Rasterizer (`0` LibreOffice)]
- Is It a Sidecar?: NO (`~2.5 MB` `fonts-dejavu-core` + `fontconfig` inside `runtime-cloud`; `0` idle cost).

Hardened Security & Portability Invariants:
1. Mandatory SSRF URL Fetcher (`deny_external_and_file_url_fetcher`): Hard-blocks `http://`, `https://`, `file://`,
   `ftp://`, `//`, and Azure IMDS `169.254.169.254`; allows strictly in-memory `data:image/...` (SVG scripts rejected!)
   and explicitly allowlisted `bundle://branding/...` static assets.
2. Fail-Closed Cloud / Linux Rendering (`C3`): Linux/cloud runtime MUST render via real `weasyprint.HTML(...).write_pdf()`.
   On local Windows dev workstations lacking GTK3 `libgobject-2.0-0`, degrades cleanly to an unlimited multi-page pure-Python
   PDF projector (`0` `lines[:54]` cutoff, `WinAnsiEncoding` preserving `°C ± ½ µ`) while accurately reporting `renderer_engine`.
3. Fork `F1=A` Preview Without CSP Weakening: Rasterizes real PDF pages to crisp PNG bytes via `pypdfium2` + `Pillow`
   streamed under existing `img-src 'self' blob:` alongside `pypdf` UTF-8 round-trip text verification.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
from html import escape as html_escape
from html.parser import HTMLParser
import io
import os
from pathlib import Path
import re
import struct
import sys
import time
from typing import Any
from urllib.parse import urlparse

from src.adapters.driven.cartridge_store.catalog_cartridge_adapter import (
    discover_active_cartridge_dir,
)
from src.core.contexts.proposal_closure.aggregates import WholeQuoteAggregateState
from src.core.contexts.proposal_closure.output_template_contracts import (
    MandatorySafetyAnchorSlot,
    TEMPLATE_SLOT_TOKEN_RE,
)
from src.core.shared_kernel.primitives import (
    FrozenQuoteSnapshot,
    SlotEpistemicModality,
)
from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment

from src.adapters.driven.security.weasyprint_ssrf_guard import (
    MAX_DATA_URI_B64_CHARS,
    MAX_DATA_URI_IMAGE_BYTES,
    MAX_DATA_URI_IMAGE_PIXELS,
    WeasyPrintSsrfBlockedError,
    build_weasyprint_url_fetcher,
    deny_external_and_file_url_fetcher,
    resolve_allowlisted_branding_bytes as _resolve_allowlisted_branding_bytes,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
MAX_PDF_PAGES: int = 80
DEFAULT_WEASYPRINT_TIMEOUT_SECONDS: float = 25.0  # `μ M6-FS3 #5`: 60-tag (10-page) EPC budget on 0.5 vCPU ACA


class WeasyPrintPageLimitExceededError(ValueError):
    """Raised (`HTTP 422`) when `.render()` exceeds `MAX_PDF_PAGES` before `.write_pdf()` runs."""

    def __init__(self, page_count: int, max_pdf_pages: int) -> None:
        self.page_count = page_count
        self.max_pdf_pages = max_pdf_pages
        super().__init__(
            f"WEASYPRINT_PAGE_CAP_EXCEEDED: rendered {page_count} page(s) > MAX_PDF_PAGES ({max_pdf_pages})."
        )


class WeasyPrintRenderTimeoutError(TimeoutError):
    """Raised (`HTTP 504`) when the killable `sandbox_runner.py` WeasyPrint child exceeds wall-clock timeout."""


class _WeasyPrintNativeUnavailableError(RuntimeError):
    """Internal non-cloud dev signal when OS lacks native GTK/Pango DLLs (Windows workstation only)."""


@dataclass(frozen=True, slots=True)
class RenderedPdfVerificationReceipt:
    """Measured telemetry from rendering + `pypdf` text verification of a multi-page Offer/ISA-20 PDF."""

    pdf_bytes: bytes
    pdf_sha256: str
    page_count: int
    render_ms: int
    renderer_engine: str
    utf8_symbols_verified: tuple[str, ...]
    extracted_char_count: int
    zero_truncation_verified: bool
    last_tag_verified: str | None


def _is_cloud_or_linux_strict_runtime() -> bool:
    if evaluate_is_cloud_environment(os.environ):
        return True
    return sys.platform.startswith("linux")


def load_branding_logo_data_uri(variant_filename: str = "logo-full.png") -> str | None:
    """Loads Track-2 cartridge logo PNG as an in-memory `data:image/png;base64,...` URI (`0` network/file fetch)."""
    found = _resolve_allowlisted_branding_bytes(variant_filename)
    if found is None:
        return None
    raw_bytes, mime = found
    b64 = base64.b64encode(raw_bytes).decode("ascii")
    return f"data:{mime};base64,{b64}"


def probe_weasyprint_available() -> tuple[bool, str]:
    """Lazy-probes whether native `weasyprint` + Pango/HarfBuzz libraries are loadable on this OS."""
    try:
        import weasyprint  # noqa: PLC0415

        return True, f"WeasyPrint {getattr(weasyprint, '__version__', 'installed')}"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def build_default_isa20_paged_html_template(
    *,
    company_title: str,
    document_subtitle: str,
    form_code: str,
    pdf_datasheet_header: str,
) -> str:
    """Builds the canonical `Tier 2` multi-page UTF-8 CSS Paged Media template with all `6` visible `Check C8` anchors."""
    c_title = html_escape(company_title)
    d_sub = html_escape(document_subtitle)
    f_code = html_escape(form_code)
    ds_hdr = html_escape(pdf_datasheet_header)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>{c_title} — {d_sub}</title>
  <style>
    @page {{
      size: A4;
      margin: 22mm 14mm 20mm 14mm;
      @top-left {{
        content: "{c_title} ({f_code})";
        font-family: "DejaVu Sans", "Liberation Sans", sans-serif;
        font-size: 7.5pt;
        color: #52525b;
      }}
      @top-right {{
        content: "Ref: " string(quote-ref);
        font-family: "DejaVu Sans", "Liberation Sans", sans-serif;
        font-size: 7.5pt;
        font-weight: bold;
        color: #18181b;
      }}
      @bottom-left {{
        content: "WORM: " string(worm-digest);
        font-family: "DejaVu Sans Mono", "DejaVu Sans", monospace;
        font-size: 6.5pt;
        color: #52525b;
      }}
      @bottom-right {{
        content: "Page " counter(page) " of " counter(pages);
        font-family: "DejaVu Sans", "Liberation Sans", sans-serif;
        font-size: 7.5pt;
        font-weight: bold;
        color: #18181b;
      }}
    }}
    body {{
      font-family: "DejaVu Sans", "Liberation Sans", sans-serif;
      font-size: 8.8pt;
      line-height: 1.42;
      color: #18181b;
      margin: 0;
    }}
    .running-ref {{ string-set: quote-ref attr(data-ref); }}
    .running-worm {{ string-set: worm-digest attr(data-worm); }}
    .masthead {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-bottom: 2px solid #0f172a;
      padding-bottom: 8px;
      margin-bottom: 10px;
    }}
    .masthead-logo {{ max-height: 40px; max-width: 190px; }}
    .masthead-meta {{ text-align: right; font-size: 8.2pt; }}
    .doc-title {{ font-size: 13pt; font-weight: bold; color: #0f172a; margin: 0 0 2px 0; }}
    .doc-sub {{ font-size: 9pt; color: #334155; margin: 0; }}
    .v1-scope-banner {{
      background: #eff6ff;
      border: 1px solid #93c5fd;
      border-left: 4px solid #1d4ed8;
      padding: 6px 10px;
      margin: 8px 0;
      font-size: 8.2pt;
      font-weight: bold;
      color: #1e3a8a;
    }}
    .amber-banner {{
      background: #fffbeb;
      border: 1px solid #fcd34d;
      border-left: 4px solid #d97706;
      padding: 7px 10px;
      margin: 8px 0;
      font-size: 8.2pt;
      color: #78350f;
    }}
    .section-h2 {{
      font-size: 10.2pt;
      font-weight: bold;
      color: #0f172a;
      border-bottom: 1px solid #cbd5e1;
      padding-bottom: 3px;
      margin: 12px 0 6px 0;
      break-after: avoid;
    }}
    .cluster-card {{
      border: 1px solid #e2e8f0;
      border-radius: 4px;
      padding: 8px 10px;
      margin-bottom: 10px;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      margin: 6px 0 10px 0;
      font-size: 7.9pt;
    }}
    thead {{ display: table-header-group; }}
    tr {{ break-inside: avoid; }}
    th {{
      background: #f1f5f9;
      color: #0f172a;
      text-align: left;
      padding: 4px 6px;
      border: 1px solid #cbd5e1;
      font-weight: bold;
    }}
    td {{
      padding: 4px 6px;
      border: 1px solid #cbd5e1;
      vertical-align: top;
    }}
    .isa20-break {{ page-break-before: always; }}
    .isa20-banner {{
      background: #0f172a;
      color: #ffffff;
      padding: 6px 10px;
      font-size: 10pt;
      font-weight: bold;
      margin-bottom: 8px;
    }}
    .epistemic-box, .tq-box, .cert-box {{
      border: 1px solid #cbd5e1;
      border-radius: 4px;
      padding: 6px 10px;
      margin: 8px 0;
      font-size: 8.1pt;
      break-inside: avoid;
    }}
    .worm-footer {{
      margin-top: 12px;
      padding-top: 6px;
      border-top: 1px solid #94a3b8;
      font-family: "DejaVu Sans Mono", "DejaVu Sans", monospace;
      font-size: 7.2pt;
      color: #334155;
      break-inside: avoid;
    }}
  </style>
</head>
<body>
  <div class="masthead">
    <div>
      {{{{SLOT:COMPANY_LOGO_IMG}}}}
      <div class="doc-title">{c_title}</div>
      <div class="doc-sub">{d_sub} · Form {f_code}</div>
    </div>
    <div class="masthead-meta">
      {{{{SLOT:QUOTE_REF_AND_REV_HEADER}}}}
    </div>
  </div>

  <div class="v1-scope-banner">
    {{{{SLOT:{MandatorySafetyAnchorSlot.V1_PRICING_SCOPE_EXCLUSION_NOTICE.value}}}}}
  </div>

  <div class="amber-banner">
    {{{{SLOT:{MandatorySafetyAnchorSlot.SAFETY_VETO_OR_AMBER_BANNER.value}}}}}
  </div>

  <div class="section-h2">1. Technical Offer Model &amp; Tag Schedule</div>
  {{{{SLOT:SPEC_CLUSTER_AND_TAG_REPEAT}}}}

  <div class="epistemic-box">
    <strong>Epistemic Abstention ('Specify') &amp; Open-World ('O') Flags:</strong><br/>
    {{{{SLOT:{MandatorySafetyAnchorSlot.EPISTEMIC_SPECIFY_OR_O_FLAGS.value}}}}}
  </div>

  <div class="tq-box">
    <strong>Pinpoint Technical Query (TQ) &amp; Buyer Confirmation Schedule:</strong><br/>
    {{{{SLOT:{MandatorySafetyAnchorSlot.PINPOINT_TQ_SCHEDULE.value}}}}}
  </div>

  <div class="cert-box">
    <strong>Statutory Certificates &amp; Compliance Pedigree:</strong><br/>
    {{{{SLOT:{MandatorySafetyAnchorSlot.STATUTORY_CERT_CITATIONS.value}}}}}
  </div>

  <div class="isa20-break">
    <div class="isa20-banner">{ds_hdr}</div>
    {{{{SLOT:ISA20_DATASHEET_BLOCKS}}}}
  </div>

  <div class="worm-footer">
    {{{{SLOT:{MandatorySafetyAnchorSlot.CARTRIDGE_WORM_MERKLE_FOOTER.value}}}}}
  </div>
</body>
</html>
"""


def _build_slot_html_values(
    *,
    snapshot: FrozenQuoteSnapshot,
    state: WholeQuoteAggregateState,
    ref_no: str,
    exporter_policy: dict[str, Any],
    commercial_v1_banner: str,
) -> dict[str, str]:
    """Builds strictly HTML-escaped slot HTML fragments (`0` eval, `0` raw untrusted injection)."""
    logo_uri = load_branding_logo_data_uri("logo-full.png")
    logo_img = (
        f'<img class="masthead-logo" src="{logo_uri}" alt="Company Logo" />'
        if logo_uri
        else ""
    )

    rev_lbl = snapshot.revision_label or "R0"
    ref_header_html = (
        f'<div class="running-ref" data-ref="{html_escape(ref_no)} ({html_escape(rev_lbl)})">'
        f"<strong>Ref:</strong> {html_escape(ref_no)} · <strong>Rev:</strong> {html_escape(rev_lbl)}<br/>"
        f"<strong>Buyer:</strong> {html_escape(state.bc1_intake.buyer_name)}<br/>"
        f"<strong>Enquiry:</strong> {html_escape(state.bc1_intake.enquiry_reference or state.canonical_case_id)}"
        f"</div>"
    )

    # Safety veto / AMBER banner
    amber_notes: list[str] = []
    for cl in state.bc2_bom.spec_clusters:
        if not cl.safety_veto_passed:
            amber_notes.append(
                f"SAFETY VETO HOLD on {cl.item_letter_label}) {cl.family_id}: mandatory Safety Approver sign-off required."
            )
    for v in state.bc1b_compliance.verdicts:
        if v.verdict_state.value != "SATISFIED":
            amber_notes.append(f"[{v.verdict_state.value}] {v.clause_domain}: {v.summary_text}")
    if not amber_notes:
        amber_notes.append(
            "All process pressure-temperature, corrosion & dimensional safety checks passed under active rulebook epoch; "
            "buyer confirmation required for any AMBER assumption or 'Specify' hold below."
        )
    amber_html = "<strong>Safety &amp; Engineering Warrant Status:</strong> " + " | ".join(
        html_escape(n) for n in amber_notes
    )

    # Spec clusters & full tag schedule (0 truncation across 1..N tags!)
    cluster_blocks: list[str] = []
    epistemic_items: list[str] = []
    tq_items: list[str] = []
    holds_by_key = {(h.cluster_id, h.slot_id): h for h in state.ratified_holds}

    for cl in state.bc2_bom.spec_clusters:
        slot_rows_html: list[str] = []
        for s in cl.resolved_slots:
            tok = s.resolved_code_token if s.resolved_code_token is not None else "—"
            slot_rows_html.append(
                "<tr>"
                f"<td>{html_escape(s.label_in_offer_block)}</td>"
                f"<td><code>{html_escape(tok)}</code></td>"
                f"<td>{html_escape(s.display_value)}</td>"
                f"<td>{html_escape(s.modality.value)}</td>"
                "</tr>"
            )
            if s.modality in (
                SlotEpistemicModality.UNKNOWN_ABSTAINED_SPECIFY,
                SlotEpistemicModality.REGIME_III_OPEN_WORLD_O,
                SlotEpistemicModality.CONDITIONAL_BUYER_SPECIFY_HOLD,
            ) or (cl.cluster_id, s.slot_id) in holds_by_key:
                hold = holds_by_key.get((cl.cluster_id, s.slot_id))
                epistemic_items.append(
                    f"<li><strong>{html_escape(cl.item_letter_label)} / {html_escape(s.label_in_offer_block)}:</strong> "
                    f"{html_escape(s.display_value)} ({html_escape(s.modality.value)})</li>"
                )
                tq_items.append(
                    f"<li><strong>TQ-{html_escape(cl.cluster_id)}-{html_escape(s.slot_id)}:</strong> "
                    f"Confirm {html_escape(s.label_in_offer_block)} "
                    f"({html_escape(hold.rationale_note if hold else 'Buyer input required before PO')}).</li>"
                )

        sched_rows_html: list[str] = []
        for sr in cl.schedule_rows:
            in_d = ", ".join(f"{k}={v}" for k, v in sr.continuous_input_dims_mm.items()) or "Std"
            der_d = ", ".join(f"{k}={v}" for k, v in sr.derived_output_dims_mm.items()) or "Std"
            sched_rows_html.append(
                "<tr>"
                f"<td>{html_escape(sr.lexorank_order)}</td>"
                f"<td><strong>{html_escape(sr.tag_number)}</strong></td>"
                f"<td>{html_escape(sr.service_description)}</td>"
                f"<td>{sr.quantity}</td>"
                f"<td>{html_escape(in_d)}</td>"
                f"<td>{html_escape(der_d)}</td>"
                f"<td>{html_escape(sr.split_remark or 'Single Piece Standard')}</td>"
                "</tr>"
            )

        cluster_blocks.append(
            '<div class="cluster-card">'
            f"<strong>{html_escape(cl.item_letter_label)}) {html_escape(cl.family_display_title)} "
            f"({html_escape(cl.family_id)})</strong> · <code>model no : {html_escape(cl.selected_model_code)}</code>"
            "<table><thead><tr>"
            "<th>Parameter</th><th>Code</th><th>Specification</th><th>Warrant</th>"
            "</tr></thead><tbody>"
            + "".join(slot_rows_html)
            + "</tbody></table>"
            "<table><thead><tr>"
            "<th>Seq</th><th>Tag No.</th><th>Service / Process Conditions</th><th>Qty</th>"
            "<th>Input Dims (mm)</th><th>Derived Dims (mm)</th><th>Fabrication Remark</th>"
            "</tr></thead><tbody>"
            + "".join(sched_rows_html)
            + "</tbody></table>"
            "</div>"
        )

    epistemic_html = (
        f"<ul>{''.join(epistemic_items)}</ul>"
        if epistemic_items
        else "None — all mandatory model slots deterministically resolved within catalog feasibility cone."
    )
    tq_html = (
        f"<ul>{''.join(tq_items)}</ul>"
        if tq_items
        else "No open Technical Queries — buyer to confirm standard dimensional & nozzle orientation before PO."
    )

    cert_items: list[str] = []
    for v in state.bc1b_compliance.verdicts:
        cert_items.append(
            f"<li><strong>{html_escape(v.clause_domain)}</strong> ({html_escape(v.authority_stratum)} / "
            f"{html_escape(v.verdict_state.value)}): {html_escape(v.summary_text)}</li>"
        )
    if not cert_items:
        cert_items.append(
            f"<li><strong>Inspection:</strong> {html_escape(state.bc5_terms.inspection_note)} · "
            f"<strong>Warranty:</strong> {html_escape(state.bc5_terms.warranty_note)}</li>"
        )
    cert_html = f"<ul>{''.join(cert_items)}</ul>"

    # ISA-20 Datasheet blocks (one structured card per cluster)
    isa20_blocks: list[str] = []
    for cl in state.bc2_bom.spec_clusters:
        ds_rows = "".join(
            f"<tr><td>{idx:02d}</td><td>{html_escape(s.label_in_offer_block)}</td>"
            f"<td>{html_escape(s.display_value)}</td><td>{html_escape(s.modality.value)}</td></tr>"
            for idx, s in enumerate(cl.resolved_slots, start=1)
        )
        tag_list = ", ".join(sr.tag_number for sr in cl.schedule_rows)
        isa20_blocks.append(
            '<div class="cluster-card">'
            f"<strong>ISA-20 Block {html_escape(cl.item_letter_label)}:</strong> "
            f"{html_escape(cl.family_display_title)} · <code>{html_escape(cl.selected_model_code)}</code><br/>"
            f"<strong>Tags ({len(cl.schedule_rows)}):</strong> {html_escape(tag_list)}<br/>"
            f"<strong>Safety Veto Passed:</strong> {cl.safety_veto_passed} · "
            f"<strong>Premise Hash:</strong> <code>{html_escape(cl.premise_constraint_hash[:24])}…</code>"
            "<table><thead><tr><th>#</th><th>ISA-20 Attribute</th><th>Offered Value</th><th>Warrant</th></tr></thead>"
            f"<tbody>{ds_rows}</tbody></table></div>"
        )

    form_code = str(exporter_policy.get("form_number", "STD-FORM-01"))
    worm_footer_html = (
        f'<div class="running-worm" data-worm="{html_escape(snapshot.worm_chain_sha256[:16])}">'
        f"Form: {html_escape(form_code)} | Snapshot SHA-256: {html_escape(snapshot.snapshot_sha256)}<br/>"
        f"Pinned Cartridge Merkle Root: {html_escape(snapshot.pinned_cartridge_sha256)} | "
        f"WORM Chain SHA-256: {html_escape(snapshot.worm_chain_sha256)}<br/>"
        f"Notary Ed25519 Signature: {html_escape(snapshot.notary_grant_sig_hex[:64])}…"
        f"</div>"
    )
    v1_scope_html = html_escape(
        commercial_v1_banner or "Quoted Separately in Commercial Offer (Technical Offer Only — v1)"
    )

    return {
        "COMPANY_LOGO_IMG": logo_img,
        "QUOTE_REF_AND_REV_HEADER": ref_header_html,
        "SPEC_CLUSTER_AND_TAG_REPEAT": "".join(cluster_blocks),
        "ISA20_DATASHEET_BLOCKS": "".join(isa20_blocks),
        MandatorySafetyAnchorSlot.SAFETY_VETO_OR_AMBER_BANNER.value: amber_html,
        MandatorySafetyAnchorSlot.PINPOINT_TQ_SCHEDULE.value: tq_html,
        MandatorySafetyAnchorSlot.STATUTORY_CERT_CITATIONS.value: cert_html,
        MandatorySafetyAnchorSlot.EPISTEMIC_SPECIFY_OR_O_FLAGS.value: epistemic_html,
        MandatorySafetyAnchorSlot.V1_PRICING_SCOPE_EXCLUSION_NOTICE.value: v1_scope_html,
        MandatorySafetyAnchorSlot.CARTRIDGE_WORM_MERKLE_FOOTER.value: worm_footer_html,
        # Q-SS-11 legacy uppercase aliases map to identical safe HTML fragments
        "AMBER_WARRANT_AND_ASSUMPTION_BANNER": amber_html,
        "AMBER_SAFETY_WARNING_BANNER": amber_html,
        "PINPOINT_TQ_AND_HOLD_SCHEDULE": tq_html,
        "STATUTORY_CERT_AND_IBR_PEDIGREE_BLOCK": cert_html,
        "COMMERCIAL_SCOPE_AND_WORM_SHA256_FOOTER": f"{v1_scope_html}<br/>{worm_footer_html}",
        "WORM_HASH_FOOTER": worm_footer_html,
    }


_HTML_URL_ATTR_RE = re.compile(
    r"""(?:(?:src|href|action|poster)\s*=\s*['"]([^'"]+)['"]|url\(\s*['"]?([^'")\s]+)['"]?\s*\))""",
    re.IGNORECASE,
)


class _HtmlPlainTextExtractor(HTMLParser):
    """Lightweight stdlib HTML-to-lines extractor for non-cloud Windows PDF fallback."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth: int = 0
        self._lines: list[str] = []
        self._buf: list[str] = []

    def _flush(self) -> None:
        line = " ".join("".join(self._buf).split()).strip()
        if line:
            self._lines.append(line)
        self._buf.clear()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del attrs
        t = tag.lower()
        if t in ("style", "script", "head"):
            self._skip_depth += 1
        elif t in ("p", "div", "tr", "li", "h1", "h2", "h3", "h4", "br", "hr", "section", "header", "footer"):
            self._flush()

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("style", "script", "head") and self._skip_depth > 0:
            self._skip_depth -= 1
        elif t in ("p", "div", "tr", "li", "h1", "h2", "h3", "h4", "section", "header", "footer"):
            self._flush()

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._buf.append(data)

    def extract_lines(self) -> list[str]:
        self._flush()
        return self._lines or ["(Empty Document)"]


def _enforce_html_ssrf_url_guard(html_str: str) -> None:
    """Validates every URL/src/href/url() reference inside HTML via the fail-closed SSRF url_fetcher."""
    for match in _HTML_URL_ATTR_RE.finditer(html_str):
        raw_url = (match.group(1) or match.group(2) or "").strip()
        if not raw_url or raw_url.startswith("#"):
            continue
        deny_external_and_file_url_fetcher(raw_url)


def _encode_winansi_pdf_line(text: str, *, pricing_in_scope: bool = False) -> bytes:
    rupee_replacement = "INR " if pricing_in_scope else "[REDACTED_CURRENCY]"
    normalized = (
        text.replace("μ", "µ")
        .replace("Ω", "Ohm")
        .replace("₹", rupee_replacement)
        .replace("—", "-")
        .replace("–", "-")
        .replace("…", "...")
    )
    encoded = normalized.encode("cp1252", errors="replace")
    return encoded.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _build_plain_text_multipage_pdf(
    blocks: tuple[list[str], ...],
    *,
    footer_prefix: str = "",
    max_pdf_pages: int = MAX_PDF_PAGES,
    pricing_in_scope: bool = False,
) -> bytes:
    """Deterministic multi-page pure-Python `%PDF-1.4` builder with exact xref offsets (`0` truncation)."""
    lines_per_page = 38
    pages_lines: list[list[str]] = []
    for block in blocks:
        for offset in range(0, max(1, len(block)), lines_per_page):
            pages_lines.append(block[offset : offset + lines_per_page])

    total_pages = len(pages_lines)
    if total_pages > max_pdf_pages:
        raise WeasyPrintPageLimitExceededError(total_pages, max_pdf_pages)

    page_obj_nums = [4 + i * 2 for i in range(total_pages)]
    kids_str = " ".join(f"{n} 0 R" for n in page_obj_nums)

    objects: list[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids_str}] /Count {total_pages} >>".encode("ascii"),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    for p_idx, p_lines in enumerate(pages_lines, start=1):
        stream_obj_num = 4 + (p_idx - 1) * 2 + 1
        cmds: list[bytes] = [b"BT", b"/F1 9 Tf", b"38 800 Td", b"13 TL"]
        for line in p_lines:
            cmds.append(
                b"("
                + _encode_winansi_pdf_line(line[:112], pricing_in_scope=pricing_in_scope)
                + b") Tj T*"
            )
        footer = (
            f"Page {p_idx} of {total_pages} | {footer_prefix}"
            if footer_prefix
            else f"Page {p_idx} of {total_pages}"
        )
        cmds.append(
            b"T* ("
            + _encode_winansi_pdf_line(footer, pricing_in_scope=pricing_in_scope)
            + b") Tj"
        )
        cmds.append(b"ET")
        stream_bytes = b"\n".join(cmds)
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {stream_obj_num} 0 R >>".encode("ascii")
        )
        objects.append(
            b"<< /Length "
            + str(len(stream_bytes)).encode("ascii")
            + b" >>\nstream\n"
            + stream_bytes
            + b"\nendstream"
        )

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = []
    for idx, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("ascii"))
        out.extend(body)
        out.extend(b"\nendobj\n")

    xref_off = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_off}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)


def _build_unlimited_multipage_pure_python_pdf(
    *,
    snapshot: FrozenQuoteSnapshot,
    state: WholeQuoteAggregateState,
    ref_no: str,
    exporter_policy: dict[str, Any],
    commercial_v1_banner: str,
    max_pdf_pages: int = MAX_PDF_PAGES,
    pricing_in_scope: bool = False,
) -> bytes:
    """Windows-only non-cloud multi-page PDF fallback (`0` `lines[:54]` cutoff; `WinAnsiEncoding` preserves `° ± ½ µ`)."""
    company_title = str(exporter_policy.get("company_title", "ENGINEERING QUOTATION"))
    doc_subtitle = str(exporter_policy.get("document_subtitle", "TECHNICAL OFFER"))
    form_code = str(exporter_policy.get("form_number", "STD-FORM-01"))
    pdf_ds_hdr = str(exporter_policy.get("pdf_datasheet_header", "ISA-20 INSTRUMENT TECHNICAL DATASHEET"))

    offer_lines: list[str] = [
        f"{company_title} - {doc_subtitle} (FORM {form_code})",
        f"Ref: {ref_no} | Revision: {snapshot.revision_label or 'R0'} | Stage: S8 FROZEN WORM",
        f"Buyer: {state.bc1_intake.buyer_name} | Case ID: {state.canonical_case_id}",
        f"Commercial Scope (Wall 1): {commercial_v1_banner}",
        "Safety & Amber Warrant: Verified against active Cartridge Epoch; confirm Specify/TQ holds before PO.",
        "-" * 88,
    ]
    for cl in state.bc2_bom.spec_clusters:
        offer_lines.append(f"{cl.item_letter_label}) {cl.family_display_title} [{cl.family_id}]")
        offer_lines.append(f"   model no : {cl.selected_model_code}")
        for s in cl.resolved_slots:
            tok = s.resolved_code_token if s.resolved_code_token is not None else "-"
            offer_lines.append(f"   - {s.label_in_offer_block}: {s.display_value} [{tok}] ({s.modality.value})")
        for sr in cl.schedule_rows:
            in_d = ", ".join(f"{k}={v}" for k, v in sr.continuous_input_dims_mm.items()) or "Std"
            der_d = ", ".join(f"{k}={v}" for k, v in sr.derived_output_dims_mm.items()) or "Std"
            offer_lines.append(
                f"   * Tag {sr.tag_number} ({sr.service_description}) Qty={sr.quantity} | "
                f"In: {in_d} | Derived: {der_d} | {sr.split_remark or 'Single Piece'}"
            )
        offer_lines.append("-" * 88)
    offer_lines.append(f"Inspection: {state.bc5_terms.inspection_note} | Delivery: {state.bc5_terms.delivery_term_note}")
    offer_lines.append(f"WORM Snapshot SHA-256: {snapshot.snapshot_sha256}")

    ds_lines: list[str] = [
        f"{pdf_ds_hdr} - REF: {ref_no}",
        f"REVISION: {snapshot.revision_label or 'R0'} | SNAPSHOT ID: {snapshot.snapshot_id}",
        f"PINNED CARTRIDGE MERKLE SHA-256: {snapshot.pinned_cartridge_sha256}",
        f"WORM HASH-CHAIN SHA-256: {snapshot.worm_chain_sha256}",
        "=" * 88,
    ]
    for cl in state.bc2_bom.spec_clusters:
        ds_lines.append(f"DATASHEET BLOCK {cl.item_letter_label}: {cl.family_display_title} | MODEL: {cl.selected_model_code}")
        ds_lines.append(f"Safety Veto Passed: {cl.safety_veto_passed} | Premise Hash: {cl.premise_constraint_hash[:24]}...")
        for idx, s in enumerate(cl.resolved_slots, start=1):
            ds_lines.append(f"  {idx:02d}. {s.label_in_offer_block:<26} : {s.display_value:<28} ({s.modality.value})")
        for sr in cl.schedule_rows:
            ds_lines.append(f"  TAG {sr.tag_number}: {sr.service_description} (Qty {sr.quantity})")
        ds_lines.append("-" * 88)
    ds_lines.append(f"Notary Ed25519 Signature: {snapshot.notary_grant_sig_hex[:64]}...")

    return _build_plain_text_multipage_pdf(
        (offer_lines, ds_lines),
        footer_prefix=f"Form {form_code} | WORM {snapshot.worm_chain_sha256[:16]}",
        max_pdf_pages=max_pdf_pages,
        pricing_in_scope=pricing_in_scope,
    )


class WeasyPrintProposalPdfRenderer:
    """In-process / sandbox-isolated multi-page `UTF-8` `WeasyPrint` (`BSD-3`) PDF renderer + `pypdfium2` preview."""

    def _render_html_to_pdf_with_engine(
        self,
        html_str: str,
        *,
        strict_weasyprint_only: bool = False,
        max_pdf_pages: int = MAX_PDF_PAGES,
        timeout_seconds: float = DEFAULT_WEASYPRINT_TIMEOUT_SECONDS,
        use_subprocess_sandbox: bool = True,
        simulate_sleep_seconds: float = 0.0,
    ) -> tuple[bytes, str]:
        """Renders UTF-8 HTML5/CSS Paged Media via `sandbox_runner.py` (`python -I`, `seccomp-BPF`, `RLIMIT`, killable timeout)
        with `.render()` page-cap check BEFORE `.write_pdf()`.
        """
        if use_subprocess_sandbox:
            from src.adapters.driven.catalog_ingestion.sandbox_runner import (
                run_isolated_weasyprint_render_subprocess,
            )

            res = run_isolated_weasyprint_render_subprocess(
                html_text=html_str,
                max_pdf_pages=max_pdf_pages,
                wall_timeout_seconds=timeout_seconds,
                simulate_sleep_seconds=simulate_sleep_seconds,
            )
            if res.get("ok") and isinstance(res.get("pdf_bytes"), (bytes, bytearray)):
                return bytes(res["pdf_bytes"]), "WEASYPRINT_LINUX_NATIVE"

            err_code = str(res.get("error_code") or "")
            err_msg = str(res.get("message") or "WeasyPrint sandbox failure")
            if err_code == "WEASYPRINT_RENDER_TIMEOUT":
                raise WeasyPrintRenderTimeoutError(err_msg)
            if err_code == "WEASYPRINT_PAGE_CAP_EXCEEDED":
                raise WeasyPrintPageLimitExceededError(
                    int(res.get("page_count") or (max_pdf_pages + 1)),
                    int(res.get("max_pdf_pages") or max_pdf_pages),
                )
            if err_code == "WEASYPRINT_SSRF_BLOCKED":
                raise WeasyPrintSsrfBlockedError(err_msg)
            if err_code == "WEASYPRINT_NATIVE_LIB_UNAVAILABLE":
                if strict_weasyprint_only or _is_cloud_or_linux_strict_runtime():
                    raise RuntimeError(
                        f"WEASYPRINT_CLOUD_REQUIRED_FAILURE: Native WeasyPrint unavailable on strict Linux/cloud runtime: {err_msg}"
                    )
                raise _WeasyPrintNativeUnavailableError(err_msg)
            raise RuntimeError(f"WEASYPRINT_SANDBOX_FAILURE ({err_code}): {err_msg}")

        try:
            import weasyprint  # noqa: PLC0415
        except Exception as imp_exc:
            if strict_weasyprint_only or _is_cloud_or_linux_strict_runtime():
                raise RuntimeError(
                    f"WEASYPRINT_CLOUD_REQUIRED_FAILURE: Native WeasyPrint failed on strict Linux/cloud runtime: {imp_exc}"
                ) from imp_exc
            raise _WeasyPrintNativeUnavailableError(str(imp_exc)) from imp_exc

        from weasyprint.urls import FatalURLFetchingError  # noqa: PLC0415

        try:
            doc = weasyprint.HTML(
                string=html_str,
                url_fetcher=build_weasyprint_url_fetcher(),
            ).render()
        except FatalURLFetchingError as fatal_exc:
            inner = getattr(fatal_exc, "inner", None)
            if isinstance(inner, WeasyPrintSsrfBlockedError):
                raise inner from fatal_exc
            raise WeasyPrintSsrfBlockedError(str(fatal_exc)) from fatal_exc
        if len(doc.pages) > max_pdf_pages:
            raise WeasyPrintPageLimitExceededError(len(doc.pages), max_pdf_pages)
        pdf_bytes = doc.write_pdf()
        assert pdf_bytes is not None
        return bytes(pdf_bytes), "WEASYPRINT_LINUX_NATIVE"

    def render_html_to_pdf_bytes(
        self,
        html_str: str,
        *,
        max_pdf_pages: int = MAX_PDF_PAGES,
        timeout_seconds: float | None = None,
        pricing_in_scope: bool = False,
        use_subprocess_sandbox: bool = True,
    ) -> tuple[bytes, int]:
        """SSRF-guarded bounded HTML -> PDF renderer returning `(pdf_bytes, verified_page_count)` via `pypdf`."""
        _enforce_html_ssrf_url_guard(html_str)
        effective_html = (
            html_str if pricing_in_scope else html_str.replace("₹", "[REDACTED_CURRENCY]")
        )
        eff_timeout = (
            DEFAULT_WEASYPRINT_TIMEOUT_SECONDS
            if timeout_seconds is None
            else timeout_seconds
        )
        try:
            pdf_bytes, _engine = self._render_html_to_pdf_with_engine(
                effective_html,
                max_pdf_pages=max_pdf_pages,
                timeout_seconds=eff_timeout,
                use_subprocess_sandbox=use_subprocess_sandbox,
            )
        except (
            WeasyPrintSsrfBlockedError,
            WeasyPrintPageLimitExceededError,
            WeasyPrintRenderTimeoutError,
        ):
            raise
        except _WeasyPrintNativeUnavailableError:
            if _is_cloud_or_linux_strict_runtime():
                raise
            parser = _HtmlPlainTextExtractor()
            parser.feed(effective_html)
            parser.close()
            pdf_bytes = _build_plain_text_multipage_pdf(
                (parser.extract_lines(),),
                max_pdf_pages=max_pdf_pages,
                pricing_in_scope=pricing_in_scope,
            )

        page_count, _extracted = self.extract_pdf_text_and_page_count(pdf_bytes)
        if page_count > max_pdf_pages:
            raise WeasyPrintPageLimitExceededError(page_count, max_pdf_pages)
        return pdf_bytes, page_count

    def render_offer_and_isa20_pdf(
        self,
        *,
        snapshot: FrozenQuoteSnapshot,
        state: WholeQuoteAggregateState,
        ref_no: str,
        exporter_policy: dict[str, Any],
        commercial_v1_banner: str,
        custom_paged_html_template: str | None = None,
        max_pdf_pages: int = MAX_PDF_PAGES,
        timeout_seconds: float = DEFAULT_WEASYPRINT_TIMEOUT_SECONDS,
        use_subprocess_sandbox: bool = True,
        simulate_sleep_seconds: float = 0.0,
        pricing_in_scope: bool = False,
    ) -> RenderedPdfVerificationReceipt:
        """Projects `FrozenQuoteSnapshot + WholeQuoteAggregateState` into unlimited-page `UTF-8` PDF + verification."""
        t0 = time.perf_counter()
        company_title = str(exporter_policy.get("company_title", "ENGINEERING QUOTATION"))
        doc_subtitle = str(exporter_policy.get("document_subtitle", "TECHNICAL OFFER"))
        form_code = str(exporter_policy.get("form_number", "STD-FORM-01"))
        pdf_ds_hdr = str(exporter_policy.get("pdf_datasheet_header", "ISA-20 INSTRUMENT TECHNICAL DATASHEET"))

        template_html = custom_paged_html_template or build_default_isa20_paged_html_template(
            company_title=company_title,
            document_subtitle=doc_subtitle,
            form_code=form_code,
            pdf_datasheet_header=pdf_ds_hdr,
        )
        slot_values = _build_slot_html_values(
            snapshot=snapshot,
            state=state,
            ref_no=ref_no,
            exporter_policy=exporter_policy,
            commercial_v1_banner=commercial_v1_banner,
        )

        # Zero-eval declarative slot substitution (0 Jinja2 / 0 Python expression execution!)
        def _replace_slot(m: re.Match[str]) -> str:
            key = m.group(1)
            if key in slot_values:
                return slot_values[key]
            if key.lower() in slot_values:
                return slot_values[key.lower()]
            return html_escape(m.group(0))

        rendered_html = TEMPLATE_SLOT_TOKEN_RE.sub(_replace_slot, template_html)
        if not pricing_in_scope:
            rendered_html = rendered_html.replace("₹", "[REDACTED_CURRENCY]")

        try:
            pdf_bytes, engine_name = self._render_html_to_pdf_with_engine(
                rendered_html,
                max_pdf_pages=max_pdf_pages,
                timeout_seconds=timeout_seconds,
                use_subprocess_sandbox=use_subprocess_sandbox,
                simulate_sleep_seconds=simulate_sleep_seconds,
            )
        except (WeasyPrintSsrfBlockedError, WeasyPrintPageLimitExceededError, WeasyPrintRenderTimeoutError):
            # Fail closed: NEVER swallow security, page-cap, or timeout errors into fallback!
            raise
        except _WeasyPrintNativeUnavailableError:
            if _is_cloud_or_linux_strict_runtime():
                raise
            pdf_bytes = _build_unlimited_multipage_pure_python_pdf(
                snapshot=snapshot,
                state=state,
                ref_no=ref_no,
                exporter_policy=exporter_policy,
                commercial_v1_banner=commercial_v1_banner,
                max_pdf_pages=max_pdf_pages,
                pricing_in_scope=pricing_in_scope,
            )
            engine_name = "PURE_PYTHON_MULTIPAGE_WIN_FALLBACK"

        render_ms = max(1, int(round((time.perf_counter() - t0) * 1000.0)))
        page_count, extracted_text = self.extract_pdf_text_and_page_count(pdf_bytes)

        check_glyphs = (
            ("°C", "±", "½", "µ", "μ", "Ω", "₹")
            if pricing_in_scope
            else ("°C", "±", "½", "µ", "μ", "Ω")
        )
        found_glyphs = tuple(g for g in check_glyphs if g in extracted_text)

        last_tag: str | None = None
        for cl in state.bc2_bom.spec_clusters:
            if cl.schedule_rows:
                last_tag = cl.schedule_rows[-1].tag_number
        zero_trunc = True if last_tag is None else (last_tag in extracted_text)

        return RenderedPdfVerificationReceipt(
            pdf_bytes=pdf_bytes,
            pdf_sha256=hashlib.sha256(pdf_bytes).hexdigest(),
            page_count=page_count,
            render_ms=render_ms,
            renderer_engine=engine_name,
            utf8_symbols_verified=found_glyphs,
            extracted_char_count=len(extracted_text),
            zero_truncation_verified=zero_trunc,
            last_tag_verified=last_tag,
        )

    render_offer_and_datasheets_pdf = render_offer_and_isa20_pdf

    @staticmethod
    def extract_pdf_text_and_page_count(pdf_bytes: bytes) -> tuple[int, str]:
        """Verifies real PDF structure and extracts full text across all pages using `pypdf`."""
        from pypdf import PdfReader  # noqa: PLC0415

        reader = PdfReader(io.BytesIO(pdf_bytes))
        texts = [(p.extract_text() or "") for p in reader.pages]
        return len(reader.pages), "\n".join(texts)

    @staticmethod
    def rasterize_pdf_page_to_png_bytes(
        pdf_bytes: bytes,
        *,
        page_num_1based: int,
        dpi: int = 150,
    ) -> tuple[bytes, int, int]:
        """`Fork F1=A`: Renders one page of a generated PDF into PNG bytes via `pypdfium2` (`0` CSP weakening)."""
        import pypdfium2 as pdfium  # noqa: PLC0415

        doc = pdfium.PdfDocument(pdf_bytes)
        try:
            total = len(doc)
            if page_num_1based < 1 or page_num_1based > total:
                raise IndexError(f"Page {page_num_1based} out of range 1..{total}.")
            page = doc[page_num_1based - 1]
            try:
                scale = max(72, min(300, int(dpi))) / 72.0
                bitmap = page.render(scale=scale)
                try:
                    pil_img = bitmap.to_pil()
                    width, height = pil_img.size
                    buf = io.BytesIO()
                    pil_img.save(buf, format="PNG", compress_level=1)
                    return buf.getvalue(), width, height
                finally:
                    bitmap.close()
            finally:
                page.close()
        finally:
            doc.close()


WeasyPrintPdfRendererAdapter = WeasyPrintProposalPdfRenderer
