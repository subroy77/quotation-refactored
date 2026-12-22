"""Stage W2 Fail-Closed OpenXML & HTML/CSS Template Security Airlock (`Q-SS-11` / `CA-08.2` / `CA-08.4`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance x Col 1: Pure In-Process `defusedxml` + `html.parser` + `zipfile` Airlock (`< 25 ms`, `0` OCR calls)]
- Is It a Sidecar?: NO (`0` sidecars, `0` stdlib `xml.etree.ElementTree` parsing fallback on untrusted bytes).

Hardened Security Invariants:
1. Fail-Closed `defusedxml`: Imports `defusedxml.ElementTree` strictly (`0` unsafe stdlib fallback) to defeat XXE & billion-laughs.
2. Zip-Bomb & Path-Traversal Fence: Enforces `<= 15 MiB` compressed, `<= 60 MiB` uncompressed, `<= 100:1` compression ratio,
   and blocks `../`, `\\`, or leading `/` archive entries.
3. Executable & Beacon Rejection: Hard-rejects `vbaProject.bin`, `activeX/`, `oleObject`, `embeddings/`, `xl/externalLinks/`,
   `TargetMode="External"` relationships, Word `DDE`/`DDEAUTO`/`INCLUDEPICTURE`/`IMPORT`/`LINK` field codes, Excel DDE/external
   formulas (`=cmd|`, `=WEBSERVICE(`, `=RTD(`, `=HYPERLINK("http`), and HTML `<script>` / `on*=` / `javascript:` / `@import` /
   external `url(http...)` SSRF beacons.
4. Surgical Word `<w:t>` Run Coalescing & Hidden-Anchor Rejection (`CA-08.4`):
   - Strips `<w:proofErr/>` and `<w:bookmarkStart/>`/`<w:bookmarkEnd/>` strictly inside split placeholder spans only.
   - Merges strictly `touching` `<w:t>` runs without clobbering unrelated paragraph styles or crossing nested `<w:p>`
     boundaries (e.g. `<w:txbxContent>`).
   - Rejects hidden anchors across Word (`<w:vanish>`/`<w:webHidden>` honoring `val="0"/"false"` as visible, `<w:sz>`/`<w:szCs> < 6pt`
     [`< 12` half-pts], white-on-white, `<w:pPr><w:rPr>` inheritance, `any(...)` across split runs) and HTML/CSS via stdlib
     `html.parser.HTMLParser` ancestor-style stack (`display:none`, `visibility:hidden`, `opacity:0`, `font-size < 6pt` / `< 8px`,
     off-screen offsets, `height:0;overflow:hidden`, `clip-path`, `clip:rect(0...)`).
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
import hashlib
from html.parser import HTMLParser
import io
import re
import struct
from xml.etree import ElementTree as _SerializerET  # Serialization ONLY after defusedxml parse!
import zipfile

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

from src.core.contexts.proposal_closure.output_template_contracts import (
    CoalescedPlaceholderRecord,
    EXPECTED_MEDIA_TYPE_BY_SLOT,
    MAX_TEMPLATE_ARCHIVE_BYTES,
    MAX_TEMPLATE_HTML_BYTES,
    MAX_TEMPLATE_UNCOMPRESSED_BYTES,
    MAX_ZIP_COMPRESSION_RATIO,
    TEMPLATE_SLOT_TOKEN_RE,
    TemplateArtifactSlot,
    TemplateSanitizationVerdict,
    canonicalize_detected_safety_anchors,
    normalize_anchor_slot_name,
)
from src.core.ports.driven.proposal_template_ports import OpenXmlTemplateSanitizerPort

WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
XLSX_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
XML_SPACE_ATTR = "{http://www.w3.org/XML/1998/namespace}space"

_WORD_P_TAG = f"{{{WORD_NS}}}p"
_WORD_R_TAG = f"{{{WORD_NS}}}r"
_WORD_T_TAG = f"{{{WORD_NS}}}t"
_WORD_TXBX_TAG = f"{{{WORD_NS}}}txbxContent"
_WORD_TBL_TAG = f"{{{WORD_NS}}}tbl"
_WORD_STRIPPABLE_SPAN_TAGS: frozenset[str] = frozenset(
    {
        f"{{{WORD_NS}}}proofErr",
        f"{{{WORD_NS}}}bookmarkStart",
        f"{{{WORD_NS}}}bookmarkEnd",
    }
)
_WORD_MIN_VISIBLE_HALF_POINTS: int = 12  # 6.0 pt (12 half-points)

FORBIDDEN_OPENXML_ENTRY_SUBSTRINGS: tuple[str, ...] = (
    "vbaproject.bin",
    "activex/",
    "oleobject",
    "embeddings/",
    "vbaprojectsignature",
    "xl/externallinks/",
    "externallink",
)

FORBIDDEN_WORD_FIELD_CODE_RE = re.compile(
    r"(?i)\b(?:DDE|DDEAUTO|INCLUDEPICTURE|INCLUDETEXT|IMPORT|LINK)\b|HYPERLINK\s+\"?(?:https?|ftp|file):"
)
FORBIDDEN_EXCEL_FORMULA_RE = re.compile(
    r"(?i)(?:^=?\s*(?:cmd|powershell|mshta|wscript|cscript|excel)\s*\||"
    r"\b(?:WEBSERVICE|RTD|CALL|REGISTER\.ID)\s*\(|"
    r"\bHYPERLINK\s*\(\s*['\"]\s*(?:https?|ftp|file):)"
)

HTML_FORBIDDEN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Embedded <script> tag forbidden", re.compile(r"(?is)<\s*script\b")),
    ("Inline JavaScript URI forbidden", re.compile(r"(?i)\b(?:javascript|vbscript)\s*:")),
    ("Inline DOM event handler (on*=) forbidden", re.compile(r"(?i)\s+on[a-z]{2,24}\s*=")),
    ("Active frame/object/embed tag forbidden", re.compile(r"(?is)<\s*(?:iframe|object|embed|applet|base)\b")),
    ("Meta refresh redirect forbidden", re.compile(r"(?is)<\s*meta\b[^>]*http-equiv\s*=\s*['\"]?\s*refresh")),
    ("CSS @import directive forbidden (SSRF)", re.compile(r"(?i)@import\b")),
    (
        "External CSS url() or src/href beacon forbidden (SSRF)",
        re.compile(
            r"(?i)(?:url\(\s*['\"]?\s*(?:https?:|ftp:|file:|//)|"
            r"\b(?:src|href|action|poster)\s*=\s*['\"]?\s*(?:https?:|ftp:|file:|//))"
        ),
    ),
)

_HTML_VOID_TAGS: frozenset[str] = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
)
_CSS_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_CSS_NUM_UNIT_RE = re.compile(r"^\s*([+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*([a-z%]*)\s*$", re.IGNORECASE)
_CSS_TRANSLATE_NEG_RE = re.compile(
    r"(?i)translate(?:x|y|3d)?\(\s*-\s*(\d+(?:\.\d+)?)\s*(px|pt|em|rem|%)"
)
_CSS_ZERO_DIM_RE = re.compile(r"^\s*0+(?:\.0+)?(?:px|pt|em|rem|mm|cm|in|%)?\s*$", re.IGNORECASE)


def _ooxml_bool_prop(rpr: _SerializerET.Element | None, prop_local: str) -> bool | None:
    """Evaluates an OOXML on/off toggle element (`<w:vanish/>`, `<w:webHidden/>`).

    Returns `None` if absent (inherit), `False` if explicitly `"0"/"false"/"off"`, else `True`.
    """
    if rpr is None:
        return None
    el = rpr.find(f"{{{WORD_NS}}}{prop_local}")
    if el is None:
        return None
    raw_val = (el.attrib.get(f"{{{WORD_NS}}}val") or el.attrib.get("val") or "").strip().lower()
    if raw_val in ("0", "false", "off"):
        return False
    return True


def _ooxml_min_font_half_pts(rpr: _SerializerET.Element | None) -> int | None:
    """Returns minimum specified half-point size across `<w:sz>` and `<w:szCs>`, or `None` if absent."""
    if rpr is None:
        return None
    sizes: list[int] = []
    for tag_local in ("sz", "szCs"):
        el = rpr.find(f"{{{WORD_NS}}}{tag_local}")
        if el is not None:
            raw = (el.attrib.get(f"{{{WORD_NS}}}val") or el.attrib.get("val") or "").strip()
            if raw.isdigit():
                sizes.append(int(raw))
    return min(sizes) if sizes else None


def _ooxml_color_hex(rpr: _SerializerET.Element | None) -> str | None:
    if rpr is None:
        return None
    color = rpr.find(f"{{{WORD_NS}}}color")
    if color is None:
        return None
    c_val = (color.attrib.get(f"{{{WORD_NS}}}val") or color.attrib.get("val") or "").strip().upper()
    return c_val or None


def _is_word_run_hidden(
    run_el: _SerializerET.Element,
    *,
    para_rpr: _SerializerET.Element | None = None,
) -> str | None:
    """Checks effective run properties (`<w:pPr><w:rPr>` inherited + run `<w:rPr>` overrides).

    Honors `<w:vanish w:val="0"/>` / `"false"` as explicitly visible, rejects `<w:sz>`/`<w:szCs> < 6pt`
    (`< 12` half-pts), white-on-white `#FFFFFF`, and active `<w:vanish/>` / `<w:webHidden/>`.
    """
    run_rpr = run_el.find(f"{{{WORD_NS}}}rPr")

    for prop_name, label in (("vanish", "<w:vanish/>"), ("webHidden", "<w:webHidden/>")):
        run_flag = _ooxml_bool_prop(run_rpr, prop_name)
        eff_flag = run_flag if run_flag is not None else _ooxml_bool_prop(para_rpr, prop_name)
        if eff_flag is True:
            return f"Word {label} hidden text property"

    run_sz = _ooxml_min_font_half_pts(run_rpr)
    eff_sz = run_sz if run_sz is not None else _ooxml_min_font_half_pts(para_rpr)
    if eff_sz is not None and eff_sz < _WORD_MIN_VISIBLE_HALF_POINTS:
        return f"Microscopic Word font size ({eff_sz / 2:.1f} pt < 6.0 pt)"

    run_color = _ooxml_color_hex(run_rpr)
    eff_color = run_color if run_color is not None else _ooxml_color_hex(para_rpr)
    if eff_color in ("FFFFFF", "FFF"):
        return "White-on-white Word text color (#FFFFFF)"

    return None


def _is_unsafe_zip_member_name(filename: str) -> bool:
    norm = filename.replace("\\", "/")
    if norm.startswith("/") or re.match(r"^[A-Za-z]:", norm):
        return True
    parts = norm.split("/")
    return any(part == ".." for part in parts)


def _iter_direct_paragraph_run_texts(
    para_el: _SerializerET.Element,
) -> list[tuple[_SerializerET.Element, _SerializerET.Element, _SerializerET.Element, str]]:
    """Collects `(parent_of_run, run_el, t_el, text)` strictly belonging to `para_el`.

    Never descends across nested `<w:p>`, `<w:txbxContent>`, or `<w:tbl>` boundaries so inner text-box
    paragraphs are processed independently without corrupting outer paragraph structure.
    """
    out: list[tuple[_SerializerET.Element, _SerializerET.Element, _SerializerET.Element, str]] = []

    def _walk(node: _SerializerET.Element) -> None:
        for child in list(node):
            tag = child.tag
            if tag in (_WORD_P_TAG, _WORD_TXBX_TAG, _WORD_TBL_TAG):
                continue
            if tag == _WORD_R_TAG:
                for t_el in child.findall(f"./{_WORD_T_TAG}"):
                    out.append((node, child, t_el, t_el.text or ""))
            else:
                _walk(child)

    _walk(para_el)
    return out


def _strip_proof_err_and_bookmarks_in_span(
    parent_el: _SerializerET.Element,
    first_run: _SerializerET.Element,
    last_run: _SerializerET.Element,
) -> None:
    """Strips `<w:proofErr/>` and `<w:bookmarkStart/>`/`<w:bookmarkEnd/>` strictly between `first_run` and `last_run`."""
    children = list(parent_el)
    try:
        start_idx = children.index(first_run)
        end_idx = children.index(last_run)
    except ValueError:
        return
    if end_idx <= start_idx:
        return
    for middle_child in children[start_idx + 1 : end_idx]:
        if middle_child.tag in _WORD_STRIPPABLE_SPAN_TAGS:
            parent_el.remove(middle_child)


def _coalesce_word_xml_part(
    xml_bytes: bytes,
    *,
    part_name: str,
) -> tuple[bytes, set[str], list[CoalescedPlaceholderRecord], list[str], list[str]]:
    """Parses Word XML via `defusedxml`, blocks DDE/fields, surgically heals split `<w:t>` runs & checks visibility."""
    reasons: list[str] = []
    hidden_violations: list[str] = []
    found_slots: set[str] = set()
    records: list[CoalescedPlaceholderRecord] = []

    try:
        root = SafeET.fromstring(xml_bytes)
    except (DefusedXmlException, _SerializerET.ParseError) as exc:
        return xml_bytes, found_slots, records, hidden_violations, [f"Malformed/unsafe XML in {part_name}: {exc}"]

    # 1. Block forbidden Word field instructions (DDE / DDEAUTO / INCLUDEPICTURE / LINK / external HYPERLINK)
    for instr in root.findall(f".//{{{WORD_NS}}}instrText"):
        if instr.text and FORBIDDEN_WORD_FIELD_CODE_RE.search(instr.text):
            reasons.append(f"Forbidden OpenXML field instruction in {part_name}: {instr.text.strip()!r}")
    for fld in root.findall(f".//{{{WORD_NS}}}fldSimple"):
        f_instr = fld.attrib.get(f"{{{WORD_NS}}}instr") or fld.attrib.get("instr") or ""
        if f_instr and FORBIDDEN_WORD_FIELD_CODE_RE.search(f_instr):
            reasons.append(f"Forbidden OpenXML fldSimple instruction in {part_name}: {f_instr.strip()!r}")

    # 2. Harvest structured Content Controls (<w:sdt><w:sdtPr><w:tag w:val="SLOT:X"/></w:sdtPr>)
    for sdt in root.findall(f".//{{{WORD_NS}}}sdt"):
        tag_el = sdt.find(f"./{{{WORD_NS}}}sdtPr/{{{WORD_NS}}}tag")
        if tag_el is None:
            continue
        raw_val = (tag_el.attrib.get(f"{{{WORD_NS}}}val") or tag_el.attrib.get("val") or "").strip()
        if not raw_val.upper().startswith("SLOT:"):
            continue
        slot_name = raw_val[5:].strip()
        if not slot_name:
            continue
        found_slots.add(slot_name)
        canon = tuple(a.value for a in normalize_anchor_slot_name(slot_name))
        sdt_runs = sdt.findall(f".//{{{WORD_NS}}}r")
        sdt_para = sdt.find(f".//{{{WORD_NS}}}p")
        sdt_para_rpr = sdt_para.find(f"./{{{WORD_NS}}}pPr/{{{WORD_NS}}}rPr") if sdt_para is not None else None
        hidden_reason = None
        if sdt_runs:
            run_reasons = [_is_word_run_hidden(r, para_rpr=sdt_para_rpr) for r in sdt_runs]
            first_hidden = next((rr for rr in run_reasons if rr is not None), None)
            if first_hidden is not None:
                hidden_reason = first_hidden
        is_hidden_viol = bool(hidden_reason and canon)
        if is_hidden_viol:
            hidden_violations.append(
                f"Hidden safety anchor '{', '.join(canon)}' in {part_name} ({hidden_reason})."
            )
        records.append(
            CoalescedPlaceholderRecord(
                raw_token=slot_name,
                canonical_anchors=canon,
                location_part=part_name,
                was_split_across_runs=False,
                is_hidden_violation=is_hidden_viol,
                hidden_reason=hidden_reason,
            )
        )

    # 3. Coalesce fragmented {{SLOT:...}} strictly across touching direct <w:r><w:t> runs per <w:p>
    for para in root.findall(f".//{_WORD_P_TAG}"):
        para_rpr = para.find(f"./{{{WORD_NS}}}pPr/{{{WORD_NS}}}rPr")
        run_entries = _iter_direct_paragraph_run_texts(para)
        if not run_entries:
            continue

        joined = "".join(txt for _, _, _, txt in run_entries)
        matches = list(TEMPLATE_SLOT_TOKEN_RE.finditer(joined))
        if not matches:
            continue

        spans: list[tuple[int, int, _SerializerET.Element, _SerializerET.Element, _SerializerET.Element]] = []
        cursor = 0
        for parent_el, run_el, t_el, txt in run_entries:
            spans.append((cursor, cursor + len(txt), parent_el, run_el, t_el))
            cursor += len(txt)

        # Record audit entries in document order, then apply surgical edits in reverse match order
        pending_edits: list[
            tuple[
                int,
                int,
                str,
                list[tuple[int, int, _SerializerET.Element, _SerializerET.Element, _SerializerET.Element]],
            ]
        ] = []
        for m in matches:
            tok_name = m.group(1)
            found_slots.add(tok_name)
            canon = tuple(a.value for a in normalize_anchor_slot_name(tok_name))
            m_start, m_end = m.start(), m.end()
            touching = [sp for sp in spans if sp[1] > m_start and sp[0] < m_end]
            was_split = len(touching) > 1 or m.group(0) != f"{{{{SLOT:{tok_name}}}}}"

            # ANY hidden run touching a mandatory safety anchor fails Check C8!
            hidden_reasons = [_is_word_run_hidden(sp[3], para_rpr=para_rpr) for sp in touching]
            hidden_reason = next((hr for hr in hidden_reasons if hr is not None), None)
            is_hidden_viol = bool(hidden_reason and canon)
            if is_hidden_viol:
                hidden_violations.append(
                    f"Hidden safety anchor '{', '.join(canon)}' in {part_name} ({hidden_reason})."
                )
            records.append(
                CoalescedPlaceholderRecord(
                    raw_token=tok_name,
                    canonical_anchors=canon,
                    location_part=part_name,
                    was_split_across_runs=was_split,
                    is_hidden_violation=is_hidden_viol,
                    hidden_reason=hidden_reason,
                )
            )
            if was_split and touching:
                pending_edits.append((m_start, m_end, f"{{{{SLOT:{tok_name}}}}}", touching))

        for m_start, m_end, canonical_tok, touching in reversed(pending_edits):
            s0, _e0, p0, r0, t0 = touching[0]
            sn, _en, pn, rn, tn = touching[-1]

            if len(touching) == 1:
                cur_txt = t0.text or ""
                rel_start = max(0, m_start - s0)
                rel_end = max(rel_start, m_end - s0)
                t0.text = cur_txt[:rel_start] + canonical_tok + cur_txt[rel_end:]
                t0.set(XML_SPACE_ATTR, "preserve")
            else:
                if p0 is pn:
                    _strip_proof_err_and_bookmarks_in_span(p0, r0, rn)
                prefix = (t0.text or "")[: max(0, m_start - s0)]
                suffix = (tn.text or "")[max(0, m_end - sn) :]
                t0.text = prefix + canonical_tok
                t0.set(XML_SPACE_ATTR, "preserve")
                for _sm, _em, _pm, _rm, tm in touching[1:-1]:
                    tm.text = ""
                tn.text = suffix
                if suffix:
                    tn.set(XML_SPACE_ATTR, "preserve")

    clean_bytes = _SerializerET.tostring(root, encoding="utf-8", xml_declaration=True)
    return clean_bytes, found_slots, records, hidden_violations, reasons


def _scan_excel_xml_part(
    xml_bytes: bytes,
    *,
    part_name: str,
) -> tuple[set[str], list[CoalescedPlaceholderRecord], list[str], list[str]]:
    """Parses `.xlsx` XML part via `defusedxml`, blocks DDE/external formulas & harvests `{{SLOT:...}}` tokens."""
    reasons: list[str] = []
    hidden_violations: list[str] = []
    found_slots: set[str] = set()
    records: list[CoalescedPlaceholderRecord] = []

    try:
        root = SafeET.fromstring(xml_bytes)
    except (DefusedXmlException, _SerializerET.ParseError) as exc:
        return found_slots, records, hidden_violations, [f"Malformed/unsafe Excel XML in {part_name}: {exc}"]

    for formula_el in root.findall(f".//{{{XLSX_NS}}}f"):
        f_txt = (formula_el.text or "").strip()
        if f_txt and FORBIDDEN_EXCEL_FORMULA_RE.search(f_txt):
            reasons.append(f"Forbidden external/DDE Excel formula in {part_name}: {f_txt[:80]!r}")

    for text_el in root.findall(f".//{{{XLSX_NS}}}t"):
        txt = text_el.text or ""
        for m in TEMPLATE_SLOT_TOKEN_RE.finditer(txt):
            tok_name = m.group(1)
            found_slots.add(tok_name)
            canon = tuple(a.value for a in normalize_anchor_slot_name(tok_name))
            records.append(
                CoalescedPlaceholderRecord(
                    raw_token=tok_name,
                    canonical_anchors=canon,
                    location_part=part_name,
                    was_split_across_runs=False,
                    is_hidden_violation=False,
                    hidden_reason=None,
                )
            )

    return found_slots, records, hidden_violations, reasons


def _parse_css_declarations_dict(decl_block: str) -> dict[str, str]:
    cleaned = _CSS_COMMENT_RE.sub("", decl_block or "")
    props: dict[str, str] = {}
    for item in cleaned.split(";"):
        if ":" not in item:
            continue
        k, v = item.split(":", 1)
        key = k.strip().lower()
        val = re.sub(r"\s*!important\s*$", "", v.strip(), flags=re.IGNORECASE).strip()
        if key:
            props[key] = val
    return props


def _inspect_css_props_hidden(props: dict[str, str]) -> str | None:
    """Detects CSS hiding tricks: `display:none`, `visibility:hidden`, `opacity:0`, `<6pt`/`<8px`, off-screen, zero-box, `clip-path`."""
    if not props:
        return None

    disp = props.get("display", "").lower()
    if disp == "none":
        return "CSS display:none"

    vis = props.get("visibility", "").lower()
    if vis in ("hidden", "collapse"):
        return f"CSS visibility:{vis}"

    op_raw = props.get("opacity", "").strip()
    if op_raw:
        try:
            if Decimal(op_raw) <= Decimal("0.05"):
                return f"CSS opacity:{op_raw}"
        except (ValueError, InvalidOperation):
            pass

    fs_raw = props.get("font-size", "").strip().lower()
    if fs_raw:
        m_fs = _CSS_NUM_UNIT_RE.match(fs_raw)
        if m_fs:
            num = Decimal(m_fs.group(1))
            unit = m_fs.group(2).lower()
            if num <= Decimal("0"):
                return f"CSS font-size:{fs_raw}"
            if unit == "pt" and num < Decimal("6"):
                return f"CSS microscopic font-size:{fs_raw} (< 6pt)"
            if unit == "px" and num < Decimal("8"):
                return f"CSS microscopic font-size:{fs_raw} (< 8px)"
            if unit in ("em", "rem") and num < Decimal("0.5"):
                return f"CSS microscopic font-size:{fs_raw}"
            if unit == "%" and num < Decimal("40"):
                return f"CSS microscopic font-size:{fs_raw}"

    color_raw = props.get("color", "").strip().lower()
    if color_raw and re.match(
        r"^(?:#fff(?:fff)?|white|transparent|rgba\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*0(?:\.0+)?\s*\))$",
        color_raw,
    ):
        return f"CSS invisible text color:{color_raw}"

    # Off-screen displacement (`left:-9999px`, `text-indent:-9999px`, `margin-left:-9999px`, `top:-9999px`)
    for offset_prop in ("left", "right", "top", "margin-left", "text-indent"):
        off_val = props.get(offset_prop, "").strip().lower()
        if off_val:
            m_off = _CSS_NUM_UNIT_RE.match(off_val)
            if m_off:
                num = Decimal(m_off.group(1))
                unit = m_off.group(2).lower()
                if (
                    (unit in ("px", "") and num <= Decimal("-500"))
                    or (unit == "pt" and num <= Decimal("-350"))
                    or (unit in ("em", "rem") and num <= Decimal("-50"))
                    or (unit == "%" and num <= Decimal("-200"))
                ):
                    return f"CSS off-screen offset ({offset_prop}:{off_val})"

    transform_raw = props.get("transform", "")
    if transform_raw:
        m_tr = _CSS_TRANSLATE_NEG_RE.search(transform_raw)
        if m_tr:
            mag = Decimal(m_tr.group(1))
            unit = m_tr.group(2).lower()
            if (
                (unit == "px" and mag >= Decimal("500"))
                or (unit == "pt" and mag >= Decimal("350"))
                or (unit in ("em", "rem") and mag >= Decimal("50"))
            ):
                return f"CSS off-screen transform:{transform_raw}"

    # Zero-box clipping (`height:0; overflow:hidden` / `max-height:0; overflow:hidden` / `width:0; overflow:hidden`)
    overflow_hidden = any(
        "hidden" in props.get(ov_k, "").lower() for ov_k in ("overflow", "overflow-x", "overflow-y")
    )
    if overflow_hidden:
        for dim_k in ("height", "max-height", "width", "max-width"):
            dim_val = props.get(dim_k, "")
            if dim_val and _CSS_ZERO_DIM_RE.match(dim_val):
                return f"CSS collapsed zero-box ({dim_k}:{dim_val}; overflow:hidden)"

    # `clip-path` collapse & legacy `clip: rect(0, 0, 0, 0)`
    clip_path = props.get("clip-path", "").strip().lower()
    if clip_path and re.search(
        r"(?:inset\(\s*(?:5[0-9]|6\d|7\d|8\d|9\d|100)%|polygon\(\s*0\s+0|circle\(\s*0(?:px|pt|%)?\s*\)|rect\(\s*0)",
        clip_path,
    ):
        return f"CSS clip-path hiding ({clip_path})"

    clip_legacy = props.get("clip", "").strip().lower()
    if clip_legacy and re.search(r"rect\(\s*0[a-z]*[\s,]+0[a-z]*[\s,]+0[a-z]*[\s,]+0[a-z]*\s*\)", clip_legacy):
        return f"CSS clip hiding ({clip_legacy})"

    return None


def _parse_style_block_hidden_selectors(
    html_text: str,
) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    """Extracts hidden CSS rules from `<style>` blocks keyed by `.class`, `#id`, and `tag`."""
    class_hidden: dict[str, str] = {}
    id_hidden: dict[str, str] = {}
    tag_hidden: dict[str, str] = {}

    for style_m in re.finditer(r"(?is)<style\b[^>]*>(.*?)</style>", html_text):
        css_body = _CSS_COMMENT_RE.sub("", style_m.group(1))
        for rule_m in re.finditer(r"([^{}]+)\{([^}]*)\}", css_body):
            sel_group, decls = rule_m.group(1), rule_m.group(2)
            if sel_group.strip().startswith("@"):
                continue
            reason = _inspect_css_props_hidden(_parse_css_declarations_dict(decls))
            if reason is None:
                continue
            for raw_sel in sel_group.split(","):
                sel = raw_sel.strip()
                if not sel:
                    continue
                for cm in re.finditer(r"\.([A-Za-z0-9_-]+)", sel):
                    class_hidden[cm.group(1).lower()] = f"Hidden CSS class '.{cm.group(1)}' ({reason})"
                for im in re.finditer(r"#([A-Za-z0-9_-]+)", sel):
                    id_hidden[im.group(1).lower()] = f"Hidden CSS id '#{im.group(1)}' ({reason})"
                if re.match(r"^[A-Za-z][A-Za-z0-9-]*$", sel):
                    tag_hidden[sel.lower()] = f"Hidden CSS tag '{sel}' ({reason})"

    return class_hidden, id_hidden, tag_hidden


class _HtmlAnchorVisibilityInspector(HTMLParser):
    """Stdlib `html.parser.HTMLParser` ancestor-style stack inspector for `Check C8` HTML templates."""

    def __init__(
        self,
        *,
        class_hidden: dict[str, str],
        id_hidden: dict[str, str],
        tag_hidden: dict[str, str],
    ) -> None:
        super().__init__(convert_charrefs=False)
        self._class_hidden = class_hidden
        self._id_hidden = id_hidden
        self._tag_hidden = tag_hidden
        self._stack: list[tuple[str, str | None]] = []
        self._in_ignored_raw_tag: str | None = None
        self.found_slots: set[str] = set()
        self.records: list[CoalescedPlaceholderRecord] = []
        self.hidden_violations: list[str] = []

    def _compute_element_hidden_reason(self, tag: str, attrs: list[tuple[str, str | None]]) -> str | None:
        attr_map: dict[str, str | None] = {k.lower(): v for k, v in attrs}
        if "hidden" in attr_map:
            return f"HTML hidden attribute on <{tag}>"
        style_val = attr_map.get("style")
        if style_val:
            st_reason = _inspect_css_props_hidden(_parse_css_declarations_dict(style_val))
            if st_reason:
                return f"Ancestor/element <{tag}> inline style ({st_reason})"
        cls_val = attr_map.get("class")
        if cls_val:
            for c in cls_val.split():
                hit = self._class_hidden.get(c.strip().lower())
                if hit:
                    return f"Ancestor/element <{tag}> ({hit})"
        id_val = attr_map.get("id")
        if id_val:
            hit_id = self._id_hidden.get(id_val.strip().lower())
            if hit_id:
                return f"Ancestor/element <{tag}> ({hit_id})"
        hit_tag = self._tag_hidden.get(tag)
        if hit_tag:
            return f"Ancestor/element <{tag}> ({hit_tag})"
        return None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in ("style", "script"):
            self._in_ignored_raw_tag = t
            return
        if t in _HTML_VOID_TAGS:
            return
        reason = self._compute_element_hidden_reason(t, attrs)
        self._stack.append((t, reason))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del tag, attrs

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if self._in_ignored_raw_tag == t:
            self._in_ignored_raw_tag = None
            return
        for idx in range(len(self._stack) - 1, -1, -1):
            if self._stack[idx][0] == t:
                del self._stack[idx:]
                break

    def handle_data(self, data: str) -> None:
        if self._in_ignored_raw_tag is not None or "{{SLOT" not in data.upper() and "{{" not in data:
            return
        ancestor_hidden = next((reason for _tag, reason in self._stack if reason is not None), None)
        for m in TEMPLATE_SLOT_TOKEN_RE.finditer(data):
            tok_name = m.group(1)
            self.found_slots.add(tok_name)
            canon = tuple(a.value for a in normalize_anchor_slot_name(tok_name))
            is_hidden_viol = bool(ancestor_hidden and canon)
            if is_hidden_viol:
                self.hidden_violations.append(
                    f"Hidden safety anchor '{', '.join(canon)}' in HTML template ({ancestor_hidden})."
                )
            self.records.append(
                CoalescedPlaceholderRecord(
                    raw_token=tok_name,
                    canonical_anchors=canon,
                    location_part="template.html",
                    was_split_across_runs=False,
                    is_hidden_violation=is_hidden_viol,
                    hidden_reason=ancestor_hidden,
                )
            )


def _sanitize_paged_html_template(
    raw_bytes: bytes,
    *,
    slot_role: TemplateArtifactSlot,
) -> TemplateSanitizationVerdict:
    """Fail-closed sanitizer for `ISA20_DATASHEET_PAGED_HTML` (blocks `<script>`, SSRF beacons & ancestor hidden CSS)."""
    media_type = EXPECTED_MEDIA_TYPE_BY_SLOT[slot_role]
    if not raw_bytes or len(raw_bytes) > MAX_TEMPLATE_HTML_BYTES:
        return TemplateSanitizationVerdict(
            is_safe=False,
            template_slot_role=slot_role,
            media_type=media_type,
            sanitized_bytes=None,
            asset_sha256=None,
            size_bytes=len(raw_bytes),
            detected_anchor_slots=frozenset(),
            canonical_safety_anchors=frozenset(),
            hidden_anchor_violations=(),
            coalesced_placeholders=(),
            rejection_reasons=(f"HTML template empty or exceeds {MAX_TEMPLATE_HTML_BYTES // (1024 * 1024)} MiB ceiling.",),
        )

    try:
        html_text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        return TemplateSanitizationVerdict(
            is_safe=False,
            template_slot_role=slot_role,
            media_type=media_type,
            sanitized_bytes=None,
            asset_sha256=None,
            size_bytes=len(raw_bytes),
            detected_anchor_slots=frozenset(),
            canonical_safety_anchors=frozenset(),
            hidden_anchor_violations=(),
            coalesced_placeholders=(),
            rejection_reasons=(f"HTML template must be valid UTF-8: {exc}",),
        )

    reasons: list[str] = []
    for msg, pattern in HTML_FORBIDDEN_PATTERNS:
        if pattern.search(html_text):
            reasons.append(f"HTML/CSS security violation: {msg}.")

    class_hidden, id_hidden, tag_hidden = _parse_style_block_hidden_selectors(html_text)
    inspector = _HtmlAnchorVisibilityInspector(
        class_hidden=class_hidden,
        id_hidden=id_hidden,
        tag_hidden=tag_hidden,
    )
    inspector.feed(html_text)
    inspector.close()

    found_slots = inspector.found_slots
    records = inspector.records
    hidden_violations = inspector.hidden_violations

    if reasons or hidden_violations:
        return TemplateSanitizationVerdict(
            is_safe=False,
            template_slot_role=slot_role,
            media_type=media_type,
            sanitized_bytes=None,
            asset_sha256=None,
            size_bytes=len(raw_bytes),
            detected_anchor_slots=frozenset(found_slots),
            canonical_safety_anchors=canonicalize_detected_safety_anchors(found_slots),
            hidden_anchor_violations=tuple(hidden_violations),
            coalesced_placeholders=tuple(records),
            rejection_reasons=tuple(reasons) + tuple(hidden_violations),
        )

    canonical_html = TEMPLATE_SLOT_TOKEN_RE.sub(r"{{SLOT:\1}}", html_text.replace("\r\n", "\n"))
    clean_bytes = canonical_html.encode("utf-8")
    return TemplateSanitizationVerdict(
        is_safe=True,
        template_slot_role=slot_role,
        media_type=media_type,
        sanitized_bytes=clean_bytes,
        asset_sha256=hashlib.sha256(clean_bytes).hexdigest(),
        size_bytes=len(clean_bytes),
        detected_anchor_slots=frozenset(found_slots),
        canonical_safety_anchors=canonicalize_detected_safety_anchors(found_slots),
        hidden_anchor_violations=tuple(hidden_violations),
        coalesced_placeholders=tuple(records),
        rejection_reasons=(),
    )


class OpenXmlTemplateSanitizerGate(OpenXmlTemplateSanitizerPort):
    """Fail-closed `Stage W2` OpenXML (`.docx`/`.xlsx`) and Paged HTML template sanitizer (`0` OCR calls)."""

    def sanitize_and_coalesce_template(
        self,
        raw_bytes: bytes,
        *,
        filename: str,
        template_slot_role: TemplateArtifactSlot,
    ) -> TemplateSanitizationVerdict:
        if template_slot_role is TemplateArtifactSlot.ISA20_DATASHEET_PAGED_HTML:
            return _sanitize_paged_html_template(raw_bytes, slot_role=template_slot_role)

        media_type = EXPECTED_MEDIA_TYPE_BY_SLOT[template_slot_role]
        if not raw_bytes or len(raw_bytes) > MAX_TEMPLATE_ARCHIVE_BYTES:
            return TemplateSanitizationVerdict(
                is_safe=False,
                template_slot_role=template_slot_role,
                media_type=media_type,
                sanitized_bytes=None,
                asset_sha256=None,
                size_bytes=len(raw_bytes),
                detected_anchor_slots=frozenset(),
                canonical_safety_anchors=frozenset(),
                hidden_anchor_violations=(),
                coalesced_placeholders=(),
                rejection_reasons=(
                    f"Template '{filename}' is empty or exceeds 15 MiB ({MAX_TEMPLATE_ARCHIVE_BYTES} B) ceiling.",
                ),
            )

        if not raw_bytes.startswith(b"PK\x03\x04"):
            return TemplateSanitizationVerdict(
                is_safe=False,
                template_slot_role=template_slot_role,
                media_type=media_type,
                sanitized_bytes=None,
                asset_sha256=None,
                size_bytes=len(raw_bytes),
                detected_anchor_slots=frozenset(),
                canonical_safety_anchors=frozenset(),
                hidden_anchor_violations=(),
                coalesced_placeholders=(),
                rejection_reasons=(f"Invalid OpenXML ZIP magic header on '{filename}'.",),
            )

        try:
            in_zf = zipfile.ZipFile(io.BytesIO(raw_bytes), mode="r")
        except zipfile.BadZipFile:
            return TemplateSanitizationVerdict(
                is_safe=False,
                template_slot_role=template_slot_role,
                media_type=media_type,
                sanitized_bytes=None,
                asset_sha256=None,
                size_bytes=len(raw_bytes),
                detected_anchor_slots=frozenset(),
                canonical_safety_anchors=frozenset(),
                hidden_anchor_violations=(),
                coalesced_placeholders=(),
                rejection_reasons=(f"Corrupt OpenXML ZIP container on '{filename}'.",),
            )

        reasons: list[str] = []
        hidden_violations: list[str] = []
        detected_slots: set[str] = set()
        records: list[CoalescedPlaceholderRecord] = []
        rewritten_entries: dict[str, bytes] = {}
        total_uncompressed = 0

        with in_zf:
            for info in in_zf.infolist():
                if _is_unsafe_zip_member_name(info.filename):
                    reasons.append(f"ZIP path traversal member forbidden: {info.filename!r}")
                    continue

                low_name = info.filename.replace("\\", "/").lower()
                if any(bad in low_name for bad in FORBIDDEN_OPENXML_ENTRY_SUBSTRINGS):
                    reasons.append(f"Forbidden executable/macro/external OpenXML part: {info.filename}")
                    continue

                total_uncompressed += info.file_size
                if total_uncompressed > MAX_TEMPLATE_UNCOMPRESSED_BYTES:
                    reasons.append(
                        f"Uncompressed archive exceeds {MAX_TEMPLATE_UNCOMPRESSED_BYTES // (1024 * 1024)} MiB zip-bomb ceiling."
                    )
                    break
                comp_sz = max(1, info.compress_size)
                if info.file_size > 65_536 and (info.file_size / comp_sz) > MAX_ZIP_COMPRESSION_RATIO:
                    reasons.append(
                        f"Zip-bomb compression ratio > {MAX_ZIP_COMPRESSION_RATIO}:1 detected on {info.filename}."
                    )
                    break

                part_bytes = in_zf.read(info.filename)
                if low_name.endswith(".rels"):
                    try:
                        rel_root = SafeET.fromstring(part_bytes)
                    except (DefusedXmlException, _SerializerET.ParseError) as exc:
                        reasons.append(f"Unsafe/malformed .rels XML in {info.filename}: {exc}")
                        continue
                    for rel in rel_root.findall(f".//{{{REL_NS}}}Relationship"):
                        if rel.attrib.get("TargetMode", "").strip().lower() == "external":
                            target_url = rel.attrib.get("Target", "")
                            reasons.append(
                                f"External beacon/URI relationship (TargetMode=\"External\") forbidden in {info.filename}: {target_url!r}"
                            )
                    rewritten_entries[info.filename] = part_bytes
                elif low_name.startswith("word/") and low_name.endswith(".xml"):
                    clean_xml, p_slots, p_recs, p_hidden, p_reasons = _coalesce_word_xml_part(
                        part_bytes,
                        part_name=info.filename,
                    )
                    detected_slots.update(p_slots)
                    records.extend(p_recs)
                    hidden_violations.extend(p_hidden)
                    reasons.extend(p_reasons)
                    rewritten_entries[info.filename] = clean_xml
                elif low_name.startswith("xl/") and low_name.endswith(".xml"):
                    p_slots, p_recs, p_hidden, p_reasons = _scan_excel_xml_part(
                        part_bytes,
                        part_name=info.filename,
                    )
                    detected_slots.update(p_slots)
                    records.extend(p_recs)
                    hidden_violations.extend(p_hidden)
                    reasons.extend(p_reasons)
                    rewritten_entries[info.filename] = part_bytes
                elif low_name.startswith(("word/media/", "xl/media/")):
                    if low_name.endswith(".svg") or b"<svg" in part_bytes[:1024].lower():
                        reasons.append(f"Embedded SVG forbidden in template media part {info.filename}.")
                    elif part_bytes.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
                        reasons.append(f"Embedded OLE2 compound object forbidden in {info.filename}.")
                    elif part_bytes.startswith(b"\x89PNG\r\n\x1a\n") and len(part_bytes) >= 24:
                        w_px, h_px = struct.unpack(">II", part_bytes[16:24])
                        if w_px * h_px > 40_000_000:
                            reasons.append(
                                f"Decompression bomb raster ({w_px}x{h_px} > 40MP) forbidden in {info.filename}."
                            )
                    rewritten_entries[info.filename] = part_bytes
                else:
                    rewritten_entries[info.filename] = part_bytes

        if not reasons:
            lower_keys = {k.replace("\\", "/").lower() for k in rewritten_entries}
            if template_slot_role in (
                TemplateArtifactSlot.TECH_OFFER_LETTERHEAD_DOCX,
                TemplateArtifactSlot.STANDARD_QAP_ANNEXURE_DOCX,
                TemplateArtifactSlot.DEFERRED_COMMERCIAL_BOQ_DOCX,
            ):
                if "word/document.xml" not in lower_keys:
                    reasons.append("OpenXML .docx missing required 'word/document.xml' part.")
            elif template_slot_role is TemplateArtifactSlot.MASTER_SCHEDULE_AND_TQ_XLSX:
                if "xl/workbook.xml" not in lower_keys:
                    reasons.append("OpenXML .xlsx missing required 'xl/workbook.xml' part.")

        if reasons or hidden_violations:
            return TemplateSanitizationVerdict(
                is_safe=False,
                template_slot_role=template_slot_role,
                media_type=media_type,
                sanitized_bytes=None,
                asset_sha256=None,
                size_bytes=len(raw_bytes),
                detected_anchor_slots=frozenset(detected_slots),
                canonical_safety_anchors=canonicalize_detected_safety_anchors(detected_slots),
                hidden_anchor_violations=tuple(hidden_violations),
                coalesced_placeholders=tuple(records),
                rejection_reasons=tuple(reasons) + tuple(hidden_violations),
            )

        out_buf = io.BytesIO()
        with zipfile.ZipFile(out_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as out_zf:
            for fname in sorted(rewritten_entries):
                zi = zipfile.ZipInfo(filename=fname, date_time=(2026, 1, 1, 0, 0, 0))
                zi.compress_type = zipfile.ZIP_DEFLATED
                out_zf.writestr(zi, rewritten_entries[fname])

        clean_bytes = out_buf.getvalue()
        return TemplateSanitizationVerdict(
            is_safe=True,
            template_slot_role=template_slot_role,
            media_type=media_type,
            sanitized_bytes=clean_bytes,
            asset_sha256=hashlib.sha256(clean_bytes).hexdigest(),
            size_bytes=len(clean_bytes),
            detected_anchor_slots=frozenset(detected_slots),
            canonical_safety_anchors=canonicalize_detected_safety_anchors(detected_slots),
            hidden_anchor_violations=tuple(hidden_violations),
            coalesced_placeholders=tuple(records),
            rejection_reasons=(),
        )
