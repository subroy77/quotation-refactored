"""Clean-License Legacy Office, OpenXML, Email & Raster Image Parser (`Q-DS-01` / `D-08 § 2.5`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance + Row 6: Ephemeral Scratchpad x Col 3B-Intra: Executed Inside `python -I` `seccomp` Child]
- Is It a Sidecar?: NO (`0` GPL `extract-msg`, `0` LibreOffice `soffice`, `0` AGPL `PyMuPDF`).

Hardened Format Coverage:
1. Magic-byte sniffer neutralizing disguised `.xls` (real BIFF8 `D0CF11E0` vs `.xlsx` `PK\\x03\\x04` vs HTML table vs CSV).
2. BIFF8 `.xls` (`xlrd` + `olefile`): cells + merged ranges + `LEGACY_XLS_RPN_FORMULA_OPAQUE` (`8500 bps`) + JFIF/PNG carving.
3. OLE2 `.doc` (`olefile`): FAT stream ceiling (`<= 256`), strips `Macros`/`VBA`, emits `LEGACY_DOC_VISUAL_CONFIRMATION_ADVISORY`.
4. `.docx` / `.xlsx` (`python-docx` / `openpyxl` + `defusedxml`): pre-open zip-bomb (`<= 100:1`, `<= 100 MiB`, `<= 500` entries),
   path-traversal fence, `gridSpan`/`vMerge` tables, and hidden Ruby-hash (`=>`) opaque sidecar detection.
5. `.msg` (`python-oxmsg`) & `.eml` (stdlib `email`): multi-lingual headers (`From:`, `De:`, `Envoyé:`), child attachment extraction
   bounded by `MAX_ATTACHMENT_DEPTH = 2`, `MAX_EMAIL_ATTACHMENTS = 16`, `<= 100 MiB`, blocking executable extensions.
6. `.csv`/`.tsv`/`.txt` (`UTF-8-sig -> UTF-8 -> CP1252 -> latin-1`) & raster images (`Pillow`, `MAX_IMAGE_PIXELS = 40_000_000`,
   EXIF-transposed & PII-stripped).
7. Delegates `.dxf` / `.dwg` to `vector_cad_geometry_parser.py` cleanly.
"""

from __future__ import annotations

import csv
import email
from email import policy as email_policy
import hashlib
from html.parser import HTMLParser
import io
import logging
from pathlib import Path
import re
import struct
from typing import Any
import zipfile

from src.adapters.driven.catalog_ingestion.optical_policy_loader import load_cartridge_optical_policy
from src.adapters.driven.document_intake.vector_cad_geometry_parser import (
    detect_dwg_magic_version,
    looks_like_dxf_bytes,
    parse_cad_document_bytes,
)
from src.core.ports.driven.pdf_sandbox_ports import (
    AirlockAdvisoryCode,
    CarvedEmbeddedImageArtifact,
    ExtractedEmailAttachmentRef,
    NormalizedDocumentFragment,
    SandboxFailureKind,
    SandboxedStructuredDocumentOutput,
    StructuredMediaKind,
)
from src.core.shared_kernel.text_normalization import (
    CANONICAL_MOJIBAKE_REPAIR_PAIRS,
    ScientificTextNormalizationRules,
    normalize_scientific_text,
)

_LOGGER = logging.getLogger(__name__)

OLE2_MAGIC: bytes = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
ZIP_MAGIC: bytes = b"PK\x03\x04"

MAX_ZIP_ARCHIVE_BYTES: int = 100 * 1024 * 1024
MAX_ZIP_UNCOMPRESSED_BYTES: int = 100 * 1024 * 1024
MAX_ZIP_COMPRESSION_RATIO: int = 100
MAX_ZIP_ENTRIES: int = 500
MAX_OLE2_STREAMS: int = 256
MAX_ATTACHMENT_DEPTH: int = 2
MAX_EMAIL_ATTACHMENTS: int = 16
MAX_EMAIL_ATTACHMENT_BYTES: int = 100 * 1024 * 1024
MAX_RASTER_IMAGE_PIXELS: int = 40_000_000

BLOCKED_EXECUTABLE_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".bat",
        ".cmd",
        ".com",
        ".dll",
        ".exe",
        ".hta",
        ".js",
        ".jse",
        ".lnk",
        ".msi",
        ".ps1",
        ".scr",
        ".sh",
        ".vbs",
        ".vbe",
        ".wsf",
    }
)

_RUBY_HASH_RE: re.Pattern[str] = re.compile(r"(?:\"?[A-Za-z0-9_]+\"?\s*=>\s*)")
_HTML_SNIFF_RE: re.Pattern[bytes] = re.compile(rb"^\s*(?:<!doctype\s+html|<html|<table)", re.IGNORECASE)
_PRINTABLE_ASCII_RUN_RE: re.Pattern[bytes] = re.compile(rb"[\x20-\x7e\t]{6,}")
_UTF16_RUN_RE: re.Pattern[bytes] = re.compile(rb"(?:[\x20-\x7e]\x00){6,}")
_JFIF_START: bytes = b"\xff\xd8\xff"
_JFIF_END: bytes = b"\xff\xd9"
_PNG_START: bytes = b"\x89PNG\r\n\x1a\n"
_PNG_END: bytes = b"IEND\xaeB`\x82"


class ArchiveSecurityFenceError(ValueError):
    """Raised when an untrusted ZIP/OpenXML or OLE2 archive breaches zip-bomb or traversal limits."""

    def __init__(self, code: str, *, is_bomb: bool = True) -> None:
        super().__init__(code)
        self.is_bomb = is_bomb


class _HtmlTableExtractor(HTMLParser):
    """Stdlib HTML table parser neutralizing HTML-disguised `.xls` exports."""

    def __init__(self) -> None:
        super().__init__()
        self._in_cell = False
        self._cur_cell: list[str] = []
        self._cur_row: list[str] = []
        self.rows: list[list[str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        _ = attrs
        low = tag.lower()
        if low == "tr":
            self._cur_row = []
        elif low in ("td", "th"):
            self._in_cell = True
            self._cur_cell = []

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._cur_cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        low = tag.lower()
        if low in ("td", "th") and self._in_cell:
            self._cur_row.append("".join(self._cur_cell).strip())
            self._in_cell = False
            self._cur_cell = []
        elif low == "tr" and self._cur_row:
            if any(c for c in self._cur_row):
                self.rows.append(self._cur_row)
            self._cur_row = []


def _default_normalization_rules() -> ScientificTextNormalizationRules:
    pol = load_cartridge_optical_policy()
    return ScientificTextNormalizationRules(
        fake_degree_before_temp_regex=pol.fake_degree_before_temp_regex,
        header_temp_fake_degree_regex=pol.header_temp_fake_degree_regex,
        angular_fake_degree_regex=pol.angular_fake_degree_regex,
        cryo_minus_before_digit_regex=pol.cryo_minus_before_digit_regex,
        mojibake_repair_pairs=CANONICAL_MOJIBAKE_REPAIR_PAIRS,
    )


def decode_text_with_cascade(raw_bytes: bytes) -> tuple[str, str]:
    """Deterministic `UTF-8-sig -> UTF-8 -> CP1252 -> latin-1` codec cascade (`Q-DS-01`)."""
    for codec in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return (raw_bytes.decode(codec), codec)
        except UnicodeDecodeError:
            continue
    return (raw_bytes.decode("latin-1", errors="replace"), "latin-1")


def _is_unsafe_zip_member(filename: str) -> bool:
    norm = filename.replace("\\", "/")
    if norm.startswith("/") or re.match(r"^[A-Za-z]:", norm):
        return True
    return any(part == ".." for part in norm.split("/"))


def validate_zip_archive_fence(raw_bytes: bytes) -> list[str]:
    """Enforces `< 100 MiB`, `<= 100:1` ratio, `<= 500` entries, and zero path traversal BEFORE opening ZIP."""
    if not raw_bytes or len(raw_bytes) > MAX_ZIP_ARCHIVE_BYTES:
        raise ArchiveSecurityFenceError("ZIP_SIZE_EXCEEDED", is_bomb=True)
    if not raw_bytes.startswith(ZIP_MAGIC):
        raise ArchiveSecurityFenceError("ZIP_INVALID_MAGIC", is_bomb=False)
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes), mode="r")
    except zipfile.BadZipFile as exc:
        raise ArchiveSecurityFenceError(f"ZIP_CORRUPT:{exc}", is_bomb=False) from exc

    member_names: list[str] = []
    total_uncompressed = 0
    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            raise ArchiveSecurityFenceError(
                f"ZIP_BOMB_ENTRY_COUNT:{len(infos)}>{MAX_ZIP_ENTRIES}", is_bomb=True
            )
        for info in infos:
            if _is_unsafe_zip_member(info.filename):
                raise ArchiveSecurityFenceError(
                    f"ZIP_PATH_TRAVERSAL:{info.filename}", is_bomb=False
                )
            total_uncompressed += int(info.file_size)
            if total_uncompressed > MAX_ZIP_UNCOMPRESSED_BYTES:
                raise ArchiveSecurityFenceError(
                    f"ZIP_BOMB_UNCOMPRESSED_SIZE:{total_uncompressed}>{MAX_ZIP_UNCOMPRESSED_BYTES}",
                    is_bomb=True,
                )
            comp_sz = max(1, int(info.compress_size))
            if info.file_size > 65_536 and (info.file_size / comp_sz) > MAX_ZIP_COMPRESSION_RATIO:
                raise ArchiveSecurityFenceError(
                    f"ZIP_BOMB_COMPRESSION_RATIO:{info.filename}", is_bomb=True
                )
            member_names.append(info.filename)
    return member_names


def carve_embedded_images_from_bytes(
    stream_bytes: bytes,
    *,
    source_stream_label: str,
    origin_sheet_or_page: str,
    max_images: int = 32,
) -> list[CarvedEmbeddedImageArtifact]:
    """Carves embedded JFIF (`FF D8 FF ... FF D9`) and PNG (`89 50 4E 47 ... IEND`) payloads from OLE2/BIFF streams."""
    carved: list[CarvedEmbeddedImageArtifact] = []
    seen_hashes: set[str] = set()

    # 1. Carve PNG blobs
    pos = 0
    while len(carved) < max_images:
        start = stream_bytes.find(_PNG_START, pos)
        if start < 0:
            break
        end = stream_bytes.find(_PNG_END, start + len(_PNG_START))
        if end < 0:
            break
        blob = stream_bytes[start : end + len(_PNG_END)]
        pos = end + len(_PNG_END)
        if len(blob) >= 32:
            sha = hashlib.sha256(blob).hexdigest()
            if sha not in seen_hashes:
                seen_hashes.add(sha)
                carved.append(
                    CarvedEmbeddedImageArtifact(
                        source_stream_label=source_stream_label,
                        media_type="image/png",
                        content_sha256=sha,
                        raw_bytes=blob,
                        origin_sheet_or_page=origin_sheet_or_page,
                    )
                )

    # 2. Carve JPEG/JFIF blobs
    pos = 0
    while len(carved) < max_images:
        start = stream_bytes.find(_JFIF_START, pos)
        if start < 0:
            break
        end = stream_bytes.find(_JFIF_END, start + len(_JFIF_START))
        if end < 0:
            break
        blob = stream_bytes[start : end + len(_JFIF_END)]
        pos = end + len(_JFIF_END)
        if len(blob) >= 32:
            sha = hashlib.sha256(blob).hexdigest()
            if sha not in seen_hashes:
                seen_hashes.add(sha)
                carved.append(
                    CarvedEmbeddedImageArtifact(
                        source_stream_label=source_stream_label,
                        media_type="image/jpeg",
                        content_sha256=sha,
                        raw_bytes=blob,
                        origin_sheet_or_page=origin_sheet_or_page,
                    )
                )

    return carved


def _biff8_stream_contains_formula_opcode(stream_bytes: bytes) -> bool:
    """Scans BIFF8 record headers (`opcode: uint16, length: uint16`) for `FORMULA` (`0x0006`) or `SHRFMLA` (`0x04BC`)."""
    offset = 0
    total = len(stream_bytes)
    while offset + 4 <= total:
        opcode, length = struct.unpack_from("<HH", stream_bytes, offset)
        if opcode in (0x0006, 0x04BC, 0x0221):
            return True
        offset += 4 + length
        if length == 0 and opcode == 0x000A:  # EOF record
            break
    return False


def _is_raster_image_magic(raw_bytes: bytes) -> bool:
    if len(raw_bytes) < 12:
        return False
    return (
        raw_bytes.startswith(_PNG_START)
        or raw_bytes.startswith(_JFIF_START)
        or (raw_bytes.startswith(b"RIFF") and raw_bytes[8:12] == b"WEBP")
        or raw_bytes.startswith((b"BM", b"II*\x00", b"MM\x00*", b"GIF87a", b"GIF89a"))
    )


def _is_rfc5322_email(raw_bytes: bytes, filename_hint: str) -> bool:
    ext = Path(filename_hint).suffix.lower()
    if ext == ".eml":
        return True
    head_txt = raw_bytes[:1024].decode("latin-1", errors="ignore")
    return bool(
        re.search(r"(?im)^(?:From|De|Subject|Objet|MIME-Version|Message-ID|Envoy[eé])\s*:", head_txt)
        and "\n" in head_txt
    )


def _parse_docx_bytes(
    raw_bytes: bytes,
    *,
    rules: ScientificTextNormalizationRules,
) -> SandboxedStructuredDocumentOutput:
    try:
        validate_zip_archive_fence(raw_bytes)
    except ArchiveSecurityFenceError as exc:
        return SandboxedStructuredDocumentOutput(
            ok=False,
            failure_kind=(
                SandboxFailureKind.DECOMPRESSION_OR_ZIP_BOMB
                if exc.is_bomb
                else SandboxFailureKind.ENCRYPTED_OR_CORRUPT_FILE
            ),
            exit_code=1,
            diagnostic_code=str(exc),
            detected_media_kind=StructuredMediaKind.DOCX,
        )

    import defusedxml.ElementTree as defused_et
    import docx

    # Verify core XML safety against XXE/entity expansion before python-docx loads
    with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
        for xml_member in ("word/document.xml", "word/header1.xml", "word/footer1.xml"):
            if xml_member in zf.namelist():
                try:
                    defused_et.fromstring(zf.read(xml_member))
                except Exception as xml_exc:
                    return SandboxedStructuredDocumentOutput(
                        ok=False,
                        failure_kind=SandboxFailureKind.ENCRYPTED_OR_CORRUPT_FILE,
                        exit_code=1,
                        diagnostic_code=f"DOCX_UNSAFE_XML:{type(xml_exc).__name__}",
                        detected_media_kind=StructuredMediaKind.DOCX,
                    )

    document = docx.Document(io.BytesIO(raw_bytes))
    fragments: list[NormalizedDocumentFragment] = []
    frag_idx = 0

    for p_idx, para in enumerate(document.paragraphs):
        raw_t = (para.text or "").strip()
        if not raw_t:
            continue
        norm_t, receipt = normalize_scientific_text(raw_t, codec_detected="utf-8", rules=rules)
        fragments.append(
            NormalizedDocumentFragment(
                fragment_index=frag_idx,
                source_locator=f"docx:para:{p_idx}",
                normalized_text=norm_t,
                bbox_bps=None,
                confidence_bps=10_000,
                receipt=receipt,
            )
        )
        frag_idx += 1

    # Extract tables preserving gridSpan / vMerge without duplicate phantom cells
    for t_idx, table in enumerate(document.tables):
        prev_row_vals: list[str] = []
        for r_idx, row in enumerate(table.rows):
            seen_tc_ids: set[int] = set()
            row_cells: list[str] = []
            col_cursor = 0
            for cell in row.cells:
                tc_obj = getattr(cell, "_tc", None)
                tc_id = id(tc_obj) if tc_obj is not None else id(cell)
                if tc_id in seen_tc_ids:
                    col_cursor += 1
                    continue
                seen_tc_ids.add(tc_id)
                cell_txt = " ".join((cell.text or "").split())
                if not cell_txt and tc_obj is not None:
                    tc_pr = tc_obj.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tcPr")
                    if tc_pr is not None:
                        vm = tc_pr.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}vMerge")
                        if vm is not None and not vm.attrib.get(
                            "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val"
                        ):
                            if col_cursor < len(prev_row_vals):
                                cell_txt = prev_row_vals[col_cursor]
                row_cells.append(cell_txt)
                col_cursor += 1
            prev_row_vals = list(row_cells)
            line_raw = " | ".join(c for c in row_cells if c)
            if not line_raw:
                continue
            norm_t, receipt = normalize_scientific_text(line_raw, codec_detected="utf-8", rules=rules)
            fragments.append(
                NormalizedDocumentFragment(
                    fragment_index=frag_idx,
                    source_locator=f"docx:table:{t_idx}:row:{r_idx}",
                    normalized_text=norm_t,
                    bbox_bps=None,
                    confidence_bps=10_000,
                    receipt=receipt,
                )
            )
            frag_idx += 1

    return SandboxedStructuredDocumentOutput(
        ok=True,
        failure_kind=SandboxFailureKind.NONE,
        exit_code=0,
        diagnostic_code="DOCX_PARSED_OK",
        detected_media_kind=StructuredMediaKind.DOCX,
        fragments=tuple(fragments),
    )


def _parse_xlsx_bytes(
    raw_bytes: bytes,
    *,
    rules: ScientificTextNormalizationRules,
) -> SandboxedStructuredDocumentOutput:
    try:
        validate_zip_archive_fence(raw_bytes)
    except ArchiveSecurityFenceError as exc:
        return SandboxedStructuredDocumentOutput(
            ok=False,
            failure_kind=(
                SandboxFailureKind.DECOMPRESSION_OR_ZIP_BOMB
                if exc.is_bomb
                else SandboxFailureKind.ENCRYPTED_OR_CORRUPT_FILE
            ),
            exit_code=1,
            diagnostic_code=str(exc),
            detected_media_kind=StructuredMediaKind.XLSX,
        )

    import defusedxml.ElementTree as defused_et
    import openpyxl

    with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
        if "xl/workbook.xml" in zf.namelist():
            try:
                defused_et.fromstring(zf.read("xl/workbook.xml"))
            except Exception as xml_exc:
                return SandboxedStructuredDocumentOutput(
                    ok=False,
                    failure_kind=SandboxFailureKind.ENCRYPTED_OR_CORRUPT_FILE,
                    exit_code=1,
                    diagnostic_code=f"XLSX_UNSAFE_XML:{type(xml_exc).__name__}",
                    detected_media_kind=StructuredMediaKind.XLSX,
                )

    wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=False, keep_vba=False)
    fragments: list[NormalizedDocumentFragment] = []
    opaque_sheets: list[str] = []
    frag_idx = 0

    try:
        for ws in wb.worksheets:
            is_hidden = ws.sheet_state != "visible"
            ruby_hits = 0
            sheet_cells: list[tuple[str, str]] = []
            for row in ws.iter_rows(values_only=False):
                for cell in row:
                    val = cell.value
                    if val is None:
                        continue
                    sval = str(val).strip()
                    if not sval:
                        continue
                    if "=>" in sval and _RUBY_HASH_RE.search(sval):
                        ruby_hits += 1
                    sheet_cells.append((f"{ws.title}!{cell.coordinate}", sval))

            if is_hidden or ruby_hits >= 2:
                opaque_sheets.append(ws.title)
                continue

            for loc, sval in sheet_cells:
                norm_t, receipt = normalize_scientific_text(sval, codec_detected="utf-8", rules=rules)
                fragments.append(
                    NormalizedDocumentFragment(
                        fragment_index=frag_idx,
                        source_locator=loc,
                        normalized_text=norm_t,
                        bbox_bps=None,
                        confidence_bps=10_000,
                        receipt=receipt,
                    )
                )
                frag_idx += 1
    finally:
        wb.close()

    return SandboxedStructuredDocumentOutput(
        ok=True,
        failure_kind=SandboxFailureKind.NONE,
        exit_code=0,
        diagnostic_code="XLSX_PARSED_OK",
        detected_media_kind=StructuredMediaKind.XLSX,
        fragments=tuple(fragments),
        opaque_sidecar_sheet_names=tuple(opaque_sheets),
    )


def _parse_biff8_xls_bytes(
    raw_bytes: bytes,
    *,
    rules: ScientificTextNormalizationRules,
) -> SandboxedStructuredDocumentOutput:
    import olefile
    import xlrd

    advisories: list[AirlockAdvisoryCode] = []
    carved_images: list[CarvedEmbeddedImageArtifact] = []
    has_opaque_rpn = False

    if olefile.isOleFile(io.BytesIO(raw_bytes)):
        with olefile.OleFileIO(io.BytesIO(raw_bytes)) as ole:
            streams = ole.listdir(streams=True, storages=False)
            if len(streams) > MAX_OLE2_STREAMS:
                return SandboxedStructuredDocumentOutput(
                    ok=False,
                    failure_kind=SandboxFailureKind.DECOMPRESSION_OR_ZIP_BOMB,
                    exit_code=1,
                    diagnostic_code=f"OLE2_STREAM_LIMIT_EXCEEDED:{len(streams)}>{MAX_OLE2_STREAMS}",
                    detected_media_kind=StructuredMediaKind.XLS_BIFF8,
                )
            for st_path in streams:
                joined = "/".join(st_path)
                low_joined = joined.lower()
                if "vba" in low_joined or "macro" in low_joined:
                    continue
                st_bytes = ole.openstream(st_path).read()
                if low_joined in ("workbook", "book") and _biff8_stream_contains_formula_opcode(st_bytes):
                    has_opaque_rpn = True
                carved_images.extend(
                    carve_embedded_images_from_bytes(
                        st_bytes,
                        source_stream_label=joined,
                        origin_sheet_or_page=joined,
                    )
                )

    if has_opaque_rpn:
        advisories.append(AirlockAdvisoryCode.LEGACY_XLS_RPN_FORMULA_OPAQUE)

    try:
        try:
            wb = xlrd.open_workbook(file_contents=raw_bytes, formatting_info=True)
        except NotImplementedError:
            wb = xlrd.open_workbook(file_contents=raw_bytes, formatting_info=False)
    except Exception as exc:
        return SandboxedStructuredDocumentOutput(
            ok=False,
            failure_kind=SandboxFailureKind.ENCRYPTED_OR_CORRUPT_FILE,
            exit_code=1,
            diagnostic_code=f"XLS_CORRUPT:{type(exc).__name__}",
            detected_media_kind=StructuredMediaKind.XLS_BIFF8,
        )

    fragments: list[NormalizedDocumentFragment] = []
    opaque_sheets: list[str] = []
    frag_idx = 0
    cell_conf = 8_500 if has_opaque_rpn else 10_000
    for sheet in wb.sheets():
        is_hidden = int(getattr(sheet, "visibility", 0) or 0) != 0
        merged_ranges = getattr(sheet, "merged_cells", ())
        ruby_hits = 0
        sheet_cells: list[tuple[str, str]] = []
        for r_idx in range(sheet.nrows):
            for c_idx in range(sheet.ncols):
                val = sheet.cell_value(r_idx, c_idx)
                if val is None:
                    continue
                sval = str(val).strip()
                if not sval:
                    continue
                if "=>" in sval and _RUBY_HASH_RE.search(sval):
                    ruby_hits += 1
                col_letter = _col_idx_to_excel_letters(c_idx + 1)
                sheet_cells.append((f"{sheet.name}!{col_letter}{r_idx + 1}", sval))
        if is_hidden or ruby_hits >= 2:
            opaque_sheets.append(sheet.name)
            continue
        for loc, sval in sheet_cells:
            norm_t, receipt = normalize_scientific_text(sval, codec_detected="cp1252", rules=rules)
            fragments.append(
                NormalizedDocumentFragment(
                    fragment_index=frag_idx,
                    source_locator=loc,
                    normalized_text=norm_t,
                    bbox_bps=None,
                    confidence_bps=cell_conf,
                    receipt=receipt,
                )
            )
            frag_idx += 1
        if merged_ranges:
            norm_m, receipt_m = normalize_scientific_text(
                f"MERGED_RANGES_COUNT={len(merged_ranges)}",
                codec_detected="utf-8",
                rules=rules,
            )
            fragments.append(
                NormalizedDocumentFragment(
                    fragment_index=frag_idx,
                    source_locator=f"{sheet.name}!MERGED_META",
                    normalized_text=norm_m,
                    bbox_bps=None,
                    confidence_bps=cell_conf,
                    receipt=receipt_m,
                )
            )
            frag_idx += 1

    return SandboxedStructuredDocumentOutput(
        ok=True,
        failure_kind=SandboxFailureKind.NONE,
        exit_code=0,
        diagnostic_code="XLS_BIFF8_PARSED_OK",
        detected_media_kind=StructuredMediaKind.XLS_BIFF8,
        advisories=tuple(dict.fromkeys(advisories)),
        fragments=tuple(fragments),
        opaque_sidecar_sheet_names=tuple(opaque_sheets),
        carved_images=tuple(carved_images),
    )


def extract_ole2_doc_preview_text(raw_bytes: bytes, max_chars: int = 16_384) -> str:
    """Safely extract bounded UTF-16LE and ASCII preview text from OLE2 `.doc` `WordDocument` streams."""
    if not raw_bytes or max_chars <= 0 or not raw_bytes.startswith(OLE2_MAGIC):
        return ""
    import olefile

    if not olefile.isOleFile(io.BytesIO(raw_bytes)):
        return ""
    try:
        with olefile.OleFileIO(io.BytesIO(raw_bytes)) as ole:
            streams = ole.listdir(streams=True, storages=False)
            if len(streams) > MAX_OLE2_STREAMS:
                return ""
            parts: list[str] = []
            seen_runs: set[str] = set()
            total_len = 0
            for st_path in streams:
                joined = "/".join(st_path)
                low_joined = joined.lower()
                if "macro" in low_joined or "vba" in low_joined:
                    continue
                if low_joined != "worddocument":
                    continue
                st_bytes = ole.openstream(st_path).read()
                for m in _UTF16_RUN_RE.finditer(st_bytes):
                    txt = m.group(0).decode("utf-16-le", errors="ignore").strip()
                    if len(txt) >= 6 and txt not in seen_runs:
                        seen_runs.add(txt)
                        parts.append(txt)
                        total_len += len(txt) + 1
                        if total_len >= max_chars:
                            return "\n".join(parts)[:max_chars]
                for m in _PRINTABLE_ASCII_RUN_RE.finditer(st_bytes):
                    txt = m.group(0).decode("cp1252", errors="ignore").strip()
                    if len(txt) >= 6 and txt not in seen_runs:
                        seen_runs.add(txt)
                        parts.append(txt)
                        total_len += len(txt) + 1
                        if total_len >= max_chars:
                            return "\n".join(parts)[:max_chars]
            return "\n".join(parts)[:max_chars]
    except Exception:
        return ""


def _parse_ole2_doc_bytes(
    raw_bytes: bytes,
    *,
    rules: ScientificTextNormalizationRules,
) -> SandboxedStructuredDocumentOutput:
    import olefile

    if not olefile.isOleFile(io.BytesIO(raw_bytes)):
        return SandboxedStructuredDocumentOutput(
            ok=False,
            failure_kind=SandboxFailureKind.ENCRYPTED_OR_CORRUPT_FILE,
            exit_code=1,
            diagnostic_code="DOC_NOT_VALID_OLE2",
            detected_media_kind=StructuredMediaKind.DOC_OLE2,
        )

    fragments: list[NormalizedDocumentFragment] = []
    carved_images: list[CarvedEmbeddedImageArtifact] = []
    frag_idx = 0

    with olefile.OleFileIO(io.BytesIO(raw_bytes)) as ole:
        streams = ole.listdir(streams=True, storages=False)
        if len(streams) > MAX_OLE2_STREAMS:
            return SandboxedStructuredDocumentOutput(
                ok=False,
                failure_kind=SandboxFailureKind.DECOMPRESSION_OR_ZIP_BOMB,
                exit_code=1,
                diagnostic_code=f"OLE2_STREAM_LIMIT_EXCEEDED:{len(streams)}>{MAX_OLE2_STREAMS}",
                detected_media_kind=StructuredMediaKind.DOC_OLE2,
            )
        for st_path in streams:
            joined = "/".join(st_path)
            low_joined = joined.lower()
            # Strictly strip VBA / Macros streams
            if "macro" in low_joined or "vba" in low_joined:
                continue
            st_bytes = ole.openstream(st_path).read()
            carved_images.extend(
                carve_embedded_images_from_bytes(
                    st_bytes,
                    source_stream_label=joined,
                    origin_sheet_or_page=joined,
                )
            )
            if low_joined == "worddocument":
                seen_runs: set[str] = set()
                for m in _UTF16_RUN_RE.finditer(st_bytes):
                    txt = m.group(0).decode("utf-16-le", errors="ignore").strip()
                    if len(txt) >= 6 and txt not in seen_runs:
                        seen_runs.add(txt)
                        norm_t, receipt = normalize_scientific_text(txt, codec_detected="utf-16-le", rules=rules)
                        fragments.append(
                            NormalizedDocumentFragment(
                                fragment_index=frag_idx,
                                source_locator=f"doc:WordDocument:u16:{frag_idx}",
                                normalized_text=norm_t,
                                bbox_bps=None,
                                confidence_bps=8_500,
                                receipt=receipt,
                            )
                        )
                        frag_idx += 1
                for m in _PRINTABLE_ASCII_RUN_RE.finditer(st_bytes):
                    txt = m.group(0).decode("cp1252", errors="ignore").strip()
                    if len(txt) >= 6 and txt not in seen_runs:
                        seen_runs.add(txt)
                        norm_t, receipt = normalize_scientific_text(txt, codec_detected="cp1252", rules=rules)
                        fragments.append(
                            NormalizedDocumentFragment(
                                fragment_index=frag_idx,
                                source_locator=f"doc:WordDocument:ascii:{frag_idx}",
                                normalized_text=norm_t,
                                bbox_bps=None,
                                confidence_bps=8_500,
                                receipt=receipt,
                            )
                        )
                        frag_idx += 1

    return SandboxedStructuredDocumentOutput(
        ok=True,
        failure_kind=SandboxFailureKind.NONE,
        exit_code=0,
        diagnostic_code="DOC_OLE2_PARSED_OK",
        detected_media_kind=StructuredMediaKind.DOC_OLE2,
        advisories=(AirlockAdvisoryCode.LEGACY_DOC_VISUAL_CONFIRMATION_ADVISORY,),
        fragments=tuple(fragments),
        carved_images=tuple(carved_images),
    )


def _filter_email_attachments(
    raw_attachments: list[tuple[str, bytes]],
    *,
    attachment_depth: int,
) -> tuple[tuple[ExtractedEmailAttachmentRef, ...], list[AirlockAdvisoryCode]]:
    advisories: list[AirlockAdvisoryCode] = []
    if attachment_depth >= MAX_ATTACHMENT_DEPTH:
        if raw_attachments:
            advisories.append(AirlockAdvisoryCode.ATTACHMENT_DEPTH_OR_COUNT_CAPPED)
        return ((), advisories)

    out: list[ExtractedEmailAttachmentRef] = []
    next_depth = attachment_depth + 1
    for fname, payload in raw_attachments:
        safe_name = Path(fname or "attachment.bin").name
        ext = Path(safe_name).suffix.lower()
        if ext in BLOCKED_EXECUTABLE_EXTENSIONS:
            advisories.append(AirlockAdvisoryCode.ATTACHMENT_DEPTH_OR_COUNT_CAPPED)
            continue
        if len(payload) > MAX_EMAIL_ATTACHMENT_BYTES:
            advisories.append(AirlockAdvisoryCode.ATTACHMENT_DEPTH_OR_COUNT_CAPPED)
            continue
        if len(out) >= MAX_EMAIL_ATTACHMENTS:
            advisories.append(AirlockAdvisoryCode.ATTACHMENT_DEPTH_OR_COUNT_CAPPED)
            break
        out.append(
            ExtractedEmailAttachmentRef(
                filename=safe_name,
                content_sha256=hashlib.sha256(payload).hexdigest(),
                byte_size=len(payload),
                attachment_depth=next_depth,
                raw_bytes=payload,
            )
        )
    return (tuple(out), advisories)


def _parse_eml_bytes(
    raw_bytes: bytes,
    *,
    attachment_depth: int,
    rules: ScientificTextNormalizationRules,
) -> SandboxedStructuredDocumentOutput:
    msg = email.message_from_bytes(raw_bytes, policy=email_policy.default)
    fragments: list[NormalizedDocumentFragment] = []
    raw_atts: list[tuple[str, bytes]] = []
    frag_idx = 0

    for hdr in ("From", "To", "Cc", "Subject", "Date", "De", "Objet", "Envoyé"):
        val = msg.get(hdr)
        if val:
            norm_t, receipt = normalize_scientific_text(f"{hdr}: {val}", codec_detected="utf-8", rules=rules)
            fragments.append(
                NormalizedDocumentFragment(
                    fragment_index=frag_idx,
                    source_locator=f"eml:header:{hdr}",
                    normalized_text=norm_t,
                    bbox_bps=None,
                    confidence_bps=10_000,
                    receipt=receipt,
                )
            )
            frag_idx += 1

    if msg.is_multipart():
        for p_idx, part in enumerate(msg.walk()):
            cdisp = (part.get_content_disposition() or "").lower()
            fname = part.get_filename()
            if cdisp == "attachment" or fname:
                payload = part.get_payload(decode=True) or b""
                raw_atts.append((fname or f"part_{p_idx}.bin", bytes(payload)))
                continue
            ctype = (part.get_content_type() or "").lower()
            if ctype in ("text/plain", "text/html"):
                payload = part.get_payload(decode=True) or b""
                txt, codec = decode_text_with_cascade(payload)
                if ctype == "text/html":
                    txt = re.sub(r"<[^>]+>", " ", txt)
                    txt = " ".join(txt.split())
                if txt.strip():
                    norm_t, receipt = normalize_scientific_text(txt.strip(), codec_detected=codec, rules=rules)
                    fragments.append(
                        NormalizedDocumentFragment(
                            fragment_index=frag_idx,
                            source_locator=f"eml:body:{p_idx}",
                            normalized_text=norm_t,
                            bbox_bps=None,
                            confidence_bps=10_000,
                            receipt=receipt,
                        )
                    )
                    frag_idx += 1
    else:
        payload = msg.get_payload(decode=True) or raw_bytes
        txt, codec = decode_text_with_cascade(payload)
        if txt.strip():
            norm_t, receipt = normalize_scientific_text(txt.strip(), codec_detected=codec, rules=rules)
            fragments.append(
                NormalizedDocumentFragment(
                    fragment_index=frag_idx,
                    source_locator="eml:body:0",
                    normalized_text=norm_t,
                    bbox_bps=None,
                    confidence_bps=10_000,
                    receipt=receipt,
                )
            )

    attachments, advisories = _filter_email_attachments(raw_atts, attachment_depth=attachment_depth)
    return SandboxedStructuredDocumentOutput(
        ok=True,
        failure_kind=SandboxFailureKind.NONE,
        exit_code=0,
        diagnostic_code="EML_PARSED_OK",
        detected_media_kind=StructuredMediaKind.EML_RFC5322,
        advisories=tuple(dict.fromkeys(advisories)),
        fragments=tuple(fragments),
        email_attachments=attachments,
    )


def _parse_msg_bytes(
    raw_bytes: bytes,
    *,
    attachment_depth: int,
    rules: ScientificTextNormalizationRules,
) -> SandboxedStructuredDocumentOutput:
    import olefile
    from oxmsg import Message

    if olefile.isOleFile(io.BytesIO(raw_bytes)):
        with olefile.OleFileIO(io.BytesIO(raw_bytes)) as ole:
            streams = ole.listdir(streams=True, storages=False)
            if len(streams) > MAX_OLE2_STREAMS:
                return SandboxedStructuredDocumentOutput(
                    ok=False,
                    failure_kind=SandboxFailureKind.DECOMPRESSION_OR_ZIP_BOMB,
                    exit_code=1,
                    diagnostic_code=f"OLE2_STREAM_LIMIT_EXCEEDED:{len(streams)}>{MAX_OLE2_STREAMS}",
                    detected_media_kind=StructuredMediaKind.MSG_OLE2,
                )

    fragments: list[NormalizedDocumentFragment] = []
    raw_atts: list[tuple[str, bytes]] = []
    frag_idx = 0

    try:
        msg = Message.load(io.BytesIO(raw_bytes))
        for label, val in (
            ("From", getattr(msg, "sender", "") or ""),
            ("Subject", getattr(msg, "subject", "") or ""),
            ("Body", getattr(msg, "body", "") or ""),
        ):
            sval = str(val).strip()
            if sval:
                norm_t, receipt = normalize_scientific_text(f"{label}: {sval}", codec_detected="utf-8", rules=rules)
                fragments.append(
                    NormalizedDocumentFragment(
                        fragment_index=frag_idx,
                        source_locator=f"msg:{label.lower()}",
                        normalized_text=norm_t,
                        bbox_bps=None,
                        confidence_bps=10_000,
                        receipt=receipt,
                    )
                )
                frag_idx += 1
        for att in getattr(msg, "attachments", ()) or ():
            fname = str(getattr(att, "file_name", None) or getattr(att, "name", None) or "attachment.bin")
            data = getattr(att, "file_bytes", None)
            if data is None:
                data = getattr(att, "data", b"")
            if isinstance(data, (bytes, bytearray)):
                raw_atts.append((fname, bytes(data)))
    except Exception as exc:
        _LOGGER.warning("python-oxmsg load failed (%s); falling back to safe OLE2 stream scan", exc)
        return SandboxedStructuredDocumentOutput(
            ok=False,
            failure_kind=SandboxFailureKind.ENCRYPTED_OR_CORRUPT_FILE,
            exit_code=1,
            diagnostic_code=f"MSG_CORRUPT:{type(exc).__name__}",
            detected_media_kind=StructuredMediaKind.MSG_OLE2,
        )

    attachments, advisories = _filter_email_attachments(raw_atts, attachment_depth=attachment_depth)
    return SandboxedStructuredDocumentOutput(
        ok=True,
        failure_kind=SandboxFailureKind.NONE,
        exit_code=0,
        diagnostic_code="MSG_PARSED_OK",
        detected_media_kind=StructuredMediaKind.MSG_OLE2,
        advisories=tuple(dict.fromkeys(advisories)),
        fragments=tuple(fragments),
        email_attachments=attachments,
    )


def _parse_html_table_bytes(
    raw_bytes: bytes,
    *,
    rules: ScientificTextNormalizationRules,
) -> SandboxedStructuredDocumentOutput:
    txt, codec = decode_text_with_cascade(raw_bytes)
    parser = _HtmlTableExtractor()
    parser.feed(txt)
    fragments: list[NormalizedDocumentFragment] = []
    for r_idx, row in enumerate(parser.rows):
        joined = " | ".join(row)
        norm_t, receipt = normalize_scientific_text(joined, codec_detected=codec, rules=rules)
        fragments.append(
            NormalizedDocumentFragment(
                fragment_index=r_idx,
                source_locator=f"html_table:row:{r_idx + 1}",
                normalized_text=norm_t,
                bbox_bps=None,
                confidence_bps=10_000,
                receipt=receipt,
            )
        )
    return SandboxedStructuredDocumentOutput(
        ok=True,
        failure_kind=SandboxFailureKind.NONE,
        exit_code=0,
        diagnostic_code="HTML_DISGUISED_XLS_PARSED_OK",
        detected_media_kind=StructuredMediaKind.CSV_TEXT,
        fragments=tuple(fragments),
    )


def _parse_csv_or_text_bytes(
    raw_bytes: bytes,
    *,
    rules: ScientificTextNormalizationRules,
) -> SandboxedStructuredDocumentOutput:
    txt, codec = decode_text_with_cascade(raw_bytes)
    fragments: list[NormalizedDocumentFragment] = []
    frag_idx = 0
    reader = csv.reader(io.StringIO(txt))
    for r_idx, row in enumerate(reader):
        joined = " | ".join(cell.strip() for cell in row if cell.strip())
        if not joined:
            continue
        norm_t, receipt = normalize_scientific_text(joined, codec_detected=codec, rules=rules)
        fragments.append(
            NormalizedDocumentFragment(
                fragment_index=frag_idx,
                source_locator=f"csv:row:{r_idx + 1}",
                normalized_text=norm_t,
                bbox_bps=None,
                confidence_bps=10_000,
                receipt=receipt,
            )
        )
        frag_idx += 1

    return SandboxedStructuredDocumentOutput(
        ok=True,
        failure_kind=SandboxFailureKind.NONE,
        exit_code=0,
        diagnostic_code="CSV_TEXT_PARSED_OK",
        detected_media_kind=StructuredMediaKind.CSV_TEXT,
        fragments=tuple(fragments),
    )


def _parse_raster_image_bytes(
    raw_bytes: bytes,
    *,
    filename_hint: str,
    rules: ScientificTextNormalizationRules,
) -> SandboxedStructuredDocumentOutput:
    from PIL import Image, ImageOps

    Image.MAX_IMAGE_PIXELS = MAX_RASTER_IMAGE_PIXELS
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            if (img.width * img.height) > MAX_RASTER_IMAGE_PIXELS:
                return SandboxedStructuredDocumentOutput(
                    ok=False,
                    failure_kind=SandboxFailureKind.DECOMPRESSION_OR_ZIP_BOMB,
                    exit_code=1,
                    diagnostic_code=f"IMAGE_PIXEL_BOMB:{img.width}x{img.height}",
                    detected_media_kind=StructuredMediaKind.RASTER_IMAGE,
                )
            transposed = ImageOps.exif_transpose(img).convert("RGB")
            w_px, h_px = transposed.size
            out_buf = io.BytesIO()
            # Re-encoding strips all EXIF PII (GPS, camera serial, author)
            transposed.save(out_buf, format="PNG", compress_level=6)
            sanitized_png = out_buf.getvalue()
    except Image.DecompressionBombError as bomb_exc:
        return SandboxedStructuredDocumentOutput(
            ok=False,
            failure_kind=SandboxFailureKind.DECOMPRESSION_OR_ZIP_BOMB,
            exit_code=1,
            diagnostic_code=f"IMAGE_DECOMPRESSION_BOMB:{bomb_exc}",
            detected_media_kind=StructuredMediaKind.RASTER_IMAGE,
        )
    except Exception as exc:
        return SandboxedStructuredDocumentOutput(
            ok=False,
            failure_kind=SandboxFailureKind.ENCRYPTED_OR_CORRUPT_FILE,
            exit_code=1,
            diagnostic_code=f"IMAGE_CORRUPT:{type(exc).__name__}",
            detected_media_kind=StructuredMediaKind.RASTER_IMAGE,
        )

    sha = hashlib.sha256(sanitized_png).hexdigest()
    norm_t, receipt = normalize_scientific_text(
        f"RASTER_IMAGE filename={Path(filename_hint).name} width_px={w_px} height_px={h_px} exif_stripped=true",
        codec_detected="utf-8",
        rules=rules,
    )
    return SandboxedStructuredDocumentOutput(
        ok=True,
        failure_kind=SandboxFailureKind.NONE,
        exit_code=0,
        diagnostic_code="RASTER_IMAGE_SANITIZED_OK",
        detected_media_kind=StructuredMediaKind.RASTER_IMAGE,
        fragments=(
            NormalizedDocumentFragment(
                fragment_index=0,
                source_locator="image:sanitized_png",
                normalized_text=norm_t,
                bbox_bps=None,
                confidence_bps=10_000,
                receipt=receipt,
            ),
        ),
        carved_images=(
            CarvedEmbeddedImageArtifact(
                source_stream_label="raster_root",
                media_type="image/png",
                content_sha256=sha,
                raw_bytes=sanitized_png,
                origin_sheet_or_page="page_1",
            ),
        ),
    )


def _col_idx_to_excel_letters(col_idx_1based: int) -> str:
    letters: list[str] = []
    n = col_idx_1based
    while n > 0:
        n, rem = divmod(n - 1, 26)
        letters.append(chr(ord("A") + rem))
    return "".join(reversed(letters))


def parse_structured_document_bytes(
    raw_bytes: bytes,
    *,
    filename_hint: str,
    attachment_depth: int = 0,
    rules: ScientificTextNormalizationRules | None = None,
) -> SandboxedStructuredDocumentOutput:
    """Magic-byte-first dispatcher for non-PDF buyer packet formats (`Q-DS-01 § 4.2`)."""
    active_rules = rules or _default_normalization_rules()
    ext = Path(filename_hint or "").suffix.lower()

    # 1. CAD formats (.dwg / .dxf)
    if detect_dwg_magic_version(raw_bytes) is not None or ext == ".dwg":
        return parse_cad_document_bytes(raw_bytes, filename_hint=filename_hint, rules=active_rules)
    if looks_like_dxf_bytes(raw_bytes, filename_hint):
        return parse_cad_document_bytes(raw_bytes, filename_hint=filename_hint, rules=active_rules)

    # 2. Raster images by magic bytes
    if _is_raster_image_magic(raw_bytes):
        return _parse_raster_image_bytes(raw_bytes, filename_hint=filename_hint, rules=active_rules)

    # 3. ZIP-based OpenXML (.docx / .xlsx / disguised .xls)
    if raw_bytes.startswith(ZIP_MAGIC) or ext in (".docx", ".xlsx", ".xlsm"):
        if not raw_bytes.startswith(ZIP_MAGIC):
            return SandboxedStructuredDocumentOutput(
                ok=False,
                failure_kind=SandboxFailureKind.ENCRYPTED_OR_CORRUPT_FILE,
                exit_code=1,
                diagnostic_code="OPENXML_INVALID_ZIP_MAGIC",
                detected_media_kind=(
                    StructuredMediaKind.DOCX if ext == ".docx" else StructuredMediaKind.XLSX
                ),
            )
        try:
            members = validate_zip_archive_fence(raw_bytes)
        except ArchiveSecurityFenceError as exc:
            return SandboxedStructuredDocumentOutput(
                ok=False,
                failure_kind=(
                    SandboxFailureKind.DECOMPRESSION_OR_ZIP_BOMB
                    if exc.is_bomb
                    else SandboxFailureKind.ENCRYPTED_OR_CORRUPT_FILE
                ),
                exit_code=1,
                diagnostic_code=str(exc),
                detected_media_kind=(
                    StructuredMediaKind.DOCX if ext == ".docx" else StructuredMediaKind.XLSX
                ),
            )
        if any(m.startswith("word/") for m in members):
            return _parse_docx_bytes(raw_bytes, rules=active_rules)
        if any(m.startswith("xl/") for m in members):
            return _parse_xlsx_bytes(raw_bytes, rules=active_rules)
        return SandboxedStructuredDocumentOutput(
            ok=False,
            failure_kind=SandboxFailureKind.ENCRYPTED_OR_CORRUPT_FILE,
            exit_code=1,
            diagnostic_code="UNSUPPORTED_ZIP_CONTAINER",
            detected_media_kind=StructuredMediaKind.XLSX,
        )

    # 4. OLE2 Compound Documents (.xls BIFF8, .doc, .msg)
    if raw_bytes.startswith(OLE2_MAGIC):
        import olefile

        if olefile.isOleFile(io.BytesIO(raw_bytes)):
            with olefile.OleFileIO(io.BytesIO(raw_bytes)) as ole:
                stream_names = {"/".join(s).lower() for s in ole.listdir(streams=True, storages=False)}
            if any(name.startswith("__substg1.0_") or name == "__properties_version1.0" for name in stream_names) or ext == ".msg":
                return _parse_msg_bytes(raw_bytes, attachment_depth=attachment_depth, rules=active_rules)
            if "workbook" in stream_names or "book" in stream_names:
                return _parse_biff8_xls_bytes(raw_bytes, rules=active_rules)
            if "worddocument" in stream_names or ext == ".doc":
                return _parse_ole2_doc_bytes(raw_bytes, rules=active_rules)
        if ext == ".msg":
            return _parse_msg_bytes(raw_bytes, attachment_depth=attachment_depth, rules=active_rules)
        if ext == ".doc":
            return _parse_ole2_doc_bytes(raw_bytes, rules=active_rules)
        return _parse_biff8_xls_bytes(raw_bytes, rules=active_rules)

    # 5. HTML-disguised .xls exports
    if _HTML_SNIFF_RE.match(raw_bytes[:256]):
        return _parse_html_table_bytes(raw_bytes, rules=active_rules)

    # 6. RFC 5322 .eml email
    if _is_rfc5322_email(raw_bytes, filename_hint):
        return _parse_eml_bytes(raw_bytes, attachment_depth=attachment_depth, rules=active_rules)

    # 7. CSV / TSV / plain text
    return _parse_csv_or_text_bytes(raw_bytes, rules=active_rules)


__all__ = [
    "ArchiveSecurityFenceError",
    "BLOCKED_EXECUTABLE_EXTENSIONS",
    "MAX_ATTACHMENT_DEPTH",
    "MAX_EMAIL_ATTACHMENTS",
    "MAX_OLE2_STREAMS",
    "MAX_RASTER_IMAGE_PIXELS",
    "MAX_ZIP_ARCHIVE_BYTES",
    "MAX_ZIP_COMPRESSION_RATIO",
    "MAX_ZIP_ENTRIES",
    "MAX_ZIP_UNCOMPRESSED_BYTES",
    "carve_embedded_images_from_bytes",
    "decode_text_with_cascade",
    "extract_ole2_doc_preview_text",
    "parse_structured_document_bytes",
    "validate_zip_archive_fence",
]
