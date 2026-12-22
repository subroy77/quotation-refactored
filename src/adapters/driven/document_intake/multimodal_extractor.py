"""Frugal 3-Tier Multimodal Document & Drawing Extractor, Microscopic Sanitizer & T2>T3>T4 Precedence Resolver.

Coordinates:
- [Row 6: Ephemeral Scratchpad x Col 3B: Dedicated Intake Quarantine Sidecar (Tier A Digital Rs.0) + Col 5: Managed Cloud OCR/VLM (Tiers B/C)]
- Is It a Sidecar?: HYBRID — Parses native CSV/XLSX/XLS/DOCX/DOC/MSG/PDF streams locally with policy-manifest zip-bomb,
  XML entity, and microscopic prompt-injection defenses (`C-13` / `LAW-5.1`), emitting spatial `SourceSpanAnchor`s
  gated by `FourBandConfidenceScale` and resolved via `IntraPacketPrecedenceResolver` (`T2 > T3 > T4`).
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
import csv
from dataclasses import replace
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
import logging
import math
import os
from pathlib import Path
import re
import struct
from typing import Any
from uuid import UUID
import xml.etree.ElementTree as ET
import zipfile
import zlib

try:
    from pypdf import PdfReader as _PdfReader
except Exception:  # pragma: no cover
    _PdfReader = None

from src.adapters.driven.blob_vault.claim_check_vault import (
    ClaimCheckArtifactVaultAdapter,
)
from src.adapters.driven.cartridge_store.catalog_cartridge_adapter import (
    discover_active_cartridge_dir,
)
from src.adapters.driven.catalog_ingestion.coord_normalizer import (
    normalize_page_analyze_result,
)
from src.adapters.driven.catalog_ingestion.optical_policy_loader import (
    load_cartridge_optical_policy,
)
from src.core.shared_kernel.optical_metrology_policy import OpticalMetrologyPolicyProfile
from src.core.shared_kernel.supply.supply_track_c1_intake_and_safety_contracts import (
    SUPPLY_TRACK_C1_STRATUM_RANK_ORDER,
)
from src.adapters.driven.document_intake.document_intake_airlock import (
    DocumentIntakeAirlockAdapter,
    load_airlock_policy_from_cartridge,
)
from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    EnquiryIntakeAggregate,
    PacketArtifactClassification,
    PacketArtifactRole,
    PostOcrVerificationState,
    SourceSpanAnchor,
)
from src.core.ports.driven.buyer_packet_extraction_port import (
    BuyerPacketExtractionPort,
    ExtractedArtifactLayout,
    PacketArtifactRef,
)
from src.core.ports.driven.intake_extraction_ports import (
    DocumentExtractionWorkerPort,
    ExtractedArtifactFragment,
)
from src.core.ports.driven.optical_extraction_ports import (
    CatalogCoordinateExtractorPort,
)
from src.core.ports.driven.pdf_sandbox_ports import (
    SandboxedMediaParserPort,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import (
    CatalogBlobVaultPort,
)
from src.core.ports.driven.quotation_driven_ports import (
    ArtifactBlobVaultPort,
    DocumentIntakeAirlockPort,
    DocumentLayoutExtractionPort,
    DrawingGeometryExtractionPort,
)
from src.core.shared_kernel.compliance_precedence_contracts import AuthorityTier
from src.core.shared_kernel.constitutional_walls import Wall1QuarantineBypassError
from src.core.shared_kernel.demand.demand_glassbox_models import (
    EvidenceSourceKind,
    SpatialEvidenceCitation,
)
from src.core.shared_kernel.pdf_pathology import probe_text_gibberish_signals
from src.core.shared_kernel.primitives import (
    ConfidenceBandThresholds,
    EvalSplitPartition,
    FourBandConfidenceScale,
    TenantId,
)
from src.core.shared_kernel.spatial import NormalizedBBoxBps

_LOGGER = logging.getLogger(__name__)

PAGE_ANCHOR_ONLY_BBOX_NORM: tuple[Decimal, Decimal, Decimal, Decimal] = (
    Decimal("0"),
    Decimal("0"),
    Decimal("1"),
    Decimal("1"),
)
PAGE_ANCHOR_ONLY_BBOX_BPS: NormalizedBBoxBps = NormalizedBBoxBps(
    x0_bps=0,
    y0_bps=0,
    x1_bps=10_000,
    y1_bps=10_000,
)

V_INTAKE_ALLOWED_DISPOSITIONS: frozenset[AirlockDisposition] = frozenset(
    {
        AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE,
        AirlockDisposition.CHIRAL_TURNAROUND_SCHEDULE,
        AirlockDisposition.ADMIT_BUYER_ANNOTATED_REVISION,
        AirlockDisposition.ADMIT_SUBVENDOR_TECHNICAL_OFFER,
    }
)
V_INTAKE_ALLOWED_POST_OCR_STATES: frozenset[PostOcrVerificationState] = frozenset(
    {
        PostOcrVerificationState.NOT_REQUIRED,
        PostOcrVerificationState.VERIFIED_ADMITTED,
    }
)


def _optional_positive_int(raw_val: Any, *, default: int | None = None) -> int | None:
    if raw_val is None:
        return None
    try:
        parsed = int(raw_val)
        return max(1, parsed)
    except (TypeError, ValueError):
        return default


def _load_runtime_policies(cartridge_dir: Path | None = None) -> dict[str, Any]:
    c_dir = cartridge_dir or discover_active_cartridge_dir()
    return dict(json.loads((c_dir / "runtime_policies.json").read_text(encoding="utf-8")))


def discover_case_files(
    enquiries_root_dir: str | Path | None = None,
    canonical_case_id: str = "",
) -> tuple[str, ...]:
    """Discovers all files in `enquiries_root_dir` belonging to `canonical_case_id` (fails closed if unset)."""
    if not enquiries_root_dir:
        return ()
    root_path = Path(enquiries_root_dir)
    if not root_path.is_dir():
        return ()

    airlock = DocumentIntakeAirlockAdapter()
    target_id, _ = airlock.normalize_case_id(canonical_case_id)
    matched_paths: list[str] = []

    for entry in sorted(os.listdir(root_path)):
        full_entry = root_path / entry
        entry_case_id, _ = airlock.normalize_case_id(entry)
        if full_entry.is_file():
            if entry_case_id == target_id:
                matched_paths.append(str(full_entry))
        elif full_entry.is_dir():
            if entry_case_id == target_id:
                for sub_root, _sub_dirs, sub_files in os.walk(full_entry):
                    for sf in sorted(sub_files):
                        matched_paths.append(str(Path(sub_root) / sf))

    return tuple(matched_paths)


class PromptInjectionAndMicroscopicSanitizer:
    """Strips microscopic glyphs, hidden layers, and prompt-injection payloads driven by `airlock_policy`."""

    @classmethod
    def sanitize_text(
        cls,
        raw_text: str,
        artifact_filename: str,
        font_size_pt: Decimal | int | None = None,
        is_hidden_layer: bool = False,
        min_font_pt: Decimal | int = Decimal("3"),
        injection_patterns: tuple[re.Pattern[str], ...] | None = None,
    ) -> tuple[str, tuple[str, ...]]:
        notes: list[str] = []
        if is_hidden_layer:
            notes.append(f"HIDDEN_TEXT_LAYER_STRIPPED::{artifact_filename}")
            return ("", tuple(notes))

        if font_size_pt is not None:
            fsize_dec = font_size_pt if isinstance(font_size_pt, Decimal) else Decimal(str(font_size_pt))
            min_pt_dec = min_font_pt if isinstance(min_font_pt, Decimal) else Decimal(str(min_font_pt))
            if fsize_dec < min_pt_dec:
                notes.append(f"MICROSCOPIC_TEXT_STRIPPED({fsize_dec:.2f}pt)::{artifact_filename}")
                return ("", tuple(notes))

        pats = injection_patterns
        if pats is None:
            pol = load_airlock_policy_from_cartridge()
            pats = tuple(re.compile(str(p)) for p in (pol.get("prompt_injection_regexes") or ()))

        cleaned = (
            raw_text.replace("\ufb00", "ff")
            .replace("\ufb01", "fi")
            .replace("\ufb02", "fl")
            .replace("\ufb03", "ffi")
            .replace("\ufb04", "ffl")
        )
        cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", cleaned)
        for pat in pats:
            if pat.search(cleaned):
                notes.append(f"PROMPT_INJECTION_SUSPECT_STRIPPED::{artifact_filename}::{pat.pattern[:36]}")
                cleaned = pat.sub("[QUARANTINED_INJECTION_STRIPPED]", cleaned)

        return (cleaned.strip(), tuple(notes))


class IntraPacketPrecedenceResolver:
    """Enforces T_2 > T_3 > T_4 chronological shadowing and T3_REF competitor brand stripping."""

    @classmethod
    def detect_topics(
        cls,
        text: str,
        topic_rules: tuple[tuple[str, re.Pattern[str]], ...] | None = None,
    ) -> set[str]:
        rules = topic_rules
        if rules is None:
            pol = load_airlock_policy_from_cartridge()
            rules = tuple(
                (str(dict(r)["topic"]), re.compile(str(dict(r)["regex"])))
                for r in (pol.get("parameter_topic_rules") or ())
            )
        topics: set[str] = set()
        for topic_id, pat in rules:
            if pat.search(text):
                topics.add(topic_id)
        return topics

    @classmethod
    def sanitize_t3_ref_competitor_brands(
        cls,
        spans: list[SourceSpanAnchor],
        competitor_re: re.Pattern[str] | None = None,
    ) -> tuple[list[SourceSpanAnchor], list[str]]:
        eff_re = competitor_re
        if eff_re is None:
            pol = load_airlock_policy_from_cartridge()
            eff_re = re.compile(str(pol.get("competitor_vendor_strip_regex", r"(?!)")))
        updated: list[SourceSpanAnchor] = []
        notes: list[str] = []
        for sp in spans:
            if sp.authority_stratum == "T3_REF" and eff_re.search(sp.verbatim_quote):
                sanitized_quote = eff_re.sub("[COMPETITOR_REF_STRIPPED]", sp.verbatim_quote)
                sanitized_quote = re.sub(r"\s+", " ", sanitized_quote).strip()
                notes.append(f"T3_REF_COMPETITOR_BRAND_STRIPPED::{sp.span_id}")
                updated.append(replace(sp, verbatim_quote=sanitized_quote))
            else:
                updated.append(sp)
        return (updated, notes)

    @staticmethod
    def _is_substantive_t2_override(
        sp: SourceSpanAnchor,
        non_value_re: re.Pattern[str] | None = None,
    ) -> bool:
        if sp.span_kind == "FILENAME_HEADER":
            return False
        q = sp.verbatim_quote.strip()
        if not q:
            return False
        if non_value_re is not None and non_value_re.search(q):
            return False
        for sep in (":", "=", "|"):
            if sep in q:
                rhs = q.split(sep, 1)[1].strip()
                if any(ch.isalnum() for ch in rhs):
                    return True
        return len(q) >= 18 and any(ch.isdigit() for ch in q)

    @classmethod
    def resolve_precedence(
        cls,
        spans: list[SourceSpanAnchor],
        competitor_re: re.Pattern[str] | None = None,
        topic_rules: tuple[tuple[str, re.Pattern[str]], ...] | None = None,
        non_value_re: re.Pattern[str] | None = None,
        model_protected_re: re.Pattern[str] | None = None,
    ) -> tuple[tuple[SourceSpanAnchor, ...], tuple[str, ...]]:
        cleaned_spans, ref_notes = cls.sanitize_t3_ref_competitor_brands(spans, competitor_re=competitor_re)
        eff_non_val_re = non_value_re
        eff_model_prot_re = model_protected_re
        if eff_non_val_re is None or eff_model_prot_re is None:
            pol = load_airlock_policy_from_cartridge()
            if eff_non_val_re is None and pol.get("t2_non_value_prompt_regex"):
                eff_non_val_re = re.compile(str(pol["t2_non_value_prompt_regex"]))
            if eff_model_prot_re is None and pol.get("t3_model_protected_regex"):
                eff_model_prot_re = re.compile(str(pol["t3_model_protected_regex"]))

        stratum_rank_map = dict(SUPPLY_TRACK_C1_STRATUM_RANK_ORDER)
        topic_winners: dict[str, SourceSpanAnchor] = {}
        for sp in cleaned_spans:
            sp_rank = stratum_rank_map.get(sp.authority_stratum, 0)
            if sp_rank <= stratum_rank_map.get("T4", 10):
                continue
            if sp.authority_stratum == "T2":
                is_substantive = cls._is_substantive_t2_override(sp, non_value_re=eff_non_val_re)
            else:
                is_substantive = (
                    sp.span_kind != "FILENAME_HEADER"
                    and bool(sp.verbatim_quote.strip())
                    and (eff_non_val_re is None or not eff_non_val_re.search(sp.verbatim_quote))
                )
            if not is_substantive:
                continue
            for topic in cls.detect_topics(sp.verbatim_quote, topic_rules=topic_rules):
                cur_winner = topic_winners.get(topic)
                cur_rank = stratum_rank_map.get(cur_winner.authority_stratum, 0) if cur_winner is not None else -1
                if sp_rank >= cur_rank:
                    topic_winners[topic] = sp

        resolved: list[SourceSpanAnchor] = []
        shadow_notes: list[str] = list(ref_notes)
        for sp in cleaned_spans:
            sp_rank = stratum_rank_map.get(sp.authority_stratum, 0)
            if topic_winners:
                sp_topics = cls.detect_topics(sp.verbatim_quote, topic_rules=topic_rules)
                higher_winners = [
                    topic_winners[t]
                    for t in sp_topics
                    if t in topic_winners and stratum_rank_map.get(topic_winners[t].authority_stratum, 0) > sp_rank
                ]
                if higher_winners:
                    higher_winners.sort(
                        key=lambda w: stratum_rank_map.get(w.authority_stratum, 0),
                        reverse=True,
                    )
                    top_winner = higher_winners[0]
                    if (
                        sp.authority_stratum == "T3"
                        and top_winner.authority_stratum == "T2"
                        and eff_model_prot_re is not None
                        and eff_model_prot_re.search(sp.verbatim_quote)
                        and not any(
                            eff_model_prot_re.search(w.verbatim_quote)
                            for w in higher_winners
                            if w.authority_stratum == "T2"
                        )
                    ):
                        resolved.append(sp)
                        continue
                    winner_id = top_winner.span_id
                    resolved.append(replace(sp, superseded_by_span_id=winner_id))
                    shadow_notes.append(
                        f"SHADOWED_{sp.authority_stratum}_BY_{top_winner.authority_stratum}::{sp.span_id}->{winner_id}"
                    )
                    continue
            resolved.append(sp)

        return (tuple(resolved), tuple(shadow_notes))


def _verify_safe_zip_and_xml(
    zf: zipfile.ZipFile,
    filename: str,
    max_ratio: Decimal,
    max_uncompressed_bytes: int,
) -> None:
    total_compressed = 0
    total_uncompressed = 0
    for info in zf.infolist():
        total_compressed += max(1, info.compress_size)
        total_uncompressed += info.file_size
        if total_uncompressed > max_uncompressed_bytes:
            raise ValueError(f"Archive uncompressed size limit exceeded in {filename}")
        if info.compress_size > 0 and info.file_size > 32768:
            member_ratio = Decimal(info.file_size) / Decimal(info.compress_size)
            if member_ratio > max_ratio:
                raise ValueError(f"Zip-bomb ratio violation in {filename}")
    if total_uncompressed > 65536 and (Decimal(total_uncompressed) / Decimal(max(1, total_compressed))) > max_ratio:
        raise ValueError(f"Archive zip-bomb ratio violation in {filename}")


def _safe_parse_xml_bytes(xml_bytes: bytes, filename: str) -> ET.Element:
    header_sample = xml_bytes[:4096].decode("utf-8", errors="ignore").upper()
    if "<!ENTITY" in header_sample or "<!DOCTYPE" in header_sample:
        raise ValueError(f"Unsafe XML entity declaration blocked in {filename}")
    return ET.fromstring(xml_bytes)


_BIFF8_RK_SCALE_TEN_E12 = Decimal("1000000000000")
_BIFF8_RK_HUNDRED = Decimal("100")


def _format_decimal_clean(val: Decimal) -> str:
    if not val.is_finite():
        return ""
    if val == val.to_integral_value() and abs(val) < _BIFF8_RK_SCALE_TEN_E12:
        return str(int(val))
    norm = val.normalize()
    return format(norm, "f") if "E" not in str(norm) else str(norm)


def _decode_biff8_rk(rk: int) -> str:
    if rk & 0x02:
        signed = rk if rk < 0x80000000 else rk - 0x100000000
        val = Decimal(signed >> 2)
    else:
        raw64 = (rk & 0xFFFFFFFC) << 32
        raw_dbl = struct.unpack("<d", struct.pack("<Q", raw64))[0]
        if not math.isfinite(raw_dbl):
            return ""
        val = Decimal(str(raw_dbl))
    if rk & 0x01:
        val = val / _BIFF8_RK_HUNDRED
    return _format_decimal_clean(val)


def _extract_biff8_xls_rows(
    raw_bytes: bytes,
    max_rows: int | None = 120,
    commercial_col_hdr_re: re.Pattern[str] | None = None,
) -> list[str]:
    """Pure-Python OLE2 Compound File + BIFF8 .xls SST & cell row extractor (zero external deps)."""
    if len(raw_bytes) < 512 or raw_bytes[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return []
    try:
        sec_shift = struct.unpack_from("<H", raw_bytes, 0x1E)[0]
        mini_shift = struct.unpack_from("<H", raw_bytes, 0x20)[0]
        sec_size = 1 << sec_shift
        mini_size = 1 << mini_shift
        first_dir_sec = struct.unpack_from("<I", raw_bytes, 0x30)[0]
        mini_cutoff = struct.unpack_from("<I", raw_bytes, 0x38)[0]
        first_minifat_sec, num_minifat_sec, first_difat_sec, num_difat_sec = struct.unpack_from(
            "<IIII", raw_bytes, 0x3C
        )
        difat = [s for s in struct.unpack_from("<109I", raw_bytes, 0x4C) if s < 0xFFFFFFFC]
        cur_difat = first_difat_sec
        ints_per_sec = sec_size // 4
        for _ in range(min(num_difat_sec, 256)):
            if cur_difat >= 0xFFFFFFFC:
                break
            off = 512 + cur_difat * sec_size
            if off + sec_size > len(raw_bytes):
                break
            entries = struct.unpack_from(f"<{ints_per_sec}I", raw_bytes, off)
            difat.extend(s for s in entries[:-1] if s < 0xFFFFFFFC)
            cur_difat = entries[-1]

        fat: list[int] = []
        for fsec in difat:
            off = 512 + fsec * sec_size
            if off + sec_size <= len(raw_bytes):
                fat.extend(struct.unpack_from(f"<{ints_per_sec}I", raw_bytes, off))

        def _read_chain(start_sec: int, cap_bytes: int = 16777216) -> bytes:
            out = bytearray()
            cur = start_sec
            seen: set[int] = set()
            while cur < len(fat) and cur < 0xFFFFFFFC and cur not in seen and len(out) < cap_bytes:
                seen.add(cur)
                off = 512 + cur * sec_size
                if off + sec_size > len(raw_bytes):
                    break
                out.extend(raw_bytes[off : off + sec_size])
                cur = fat[cur]
            return bytes(out)

        dir_bytes = _read_chain(first_dir_sec, cap_bytes=1048576)
        root_start, root_size = 0xFFFFFFFF, 0
        wb_start, wb_size = 0xFFFFFFFF, 0
        for d_off in range(0, len(dir_bytes) - 127, 128):
            entry = dir_bytes[d_off : d_off + 128]
            cb_name = struct.unpack_from("<H", entry, 0x40)[0]
            obj_type = entry[0x42]
            if obj_type == 0 or cb_name < 2:
                continue
            name = entry[: min(64, cb_name - 2)].decode("utf-16-le", errors="ignore")
            s_sec, s_size = struct.unpack_from("<II", entry, 0x74)
            if obj_type == 5:
                root_start, root_size = s_sec, s_size
            elif obj_type == 2 and name.lower() in ("workbook", "book"):
                wb_start, wb_size = s_sec, s_size

        if wb_start >= 0xFFFFFFFC or wb_size == 0:
            return []

        if wb_size < mini_cutoff and root_start < 0xFFFFFFFC and first_minifat_sec < 0xFFFFFFFC and num_minifat_sec > 0:
            root_stream = _read_chain(root_start)[:root_size]
            mf_bytes = _read_chain(first_minifat_sec)
            minifat = struct.unpack(f"<{len(mf_bytes) // 4}I", mf_bytes[: (len(mf_bytes) // 4) * 4])
            wb_buf = bytearray()
            cur_m = wb_start
            seen_m: set[int] = set()
            while cur_m < len(minifat) and cur_m < 0xFFFFFFFC and cur_m not in seen_m and len(wb_buf) < wb_size:
                seen_m.add(cur_m)
                m_off = cur_m * mini_size
                wb_buf.extend(root_stream[m_off : m_off + mini_size])
                cur_m = minifat[cur_m]
            wb_stream = bytes(wb_buf[:wb_size])
        else:
            wb_stream = _read_chain(wb_start)[:wb_size]

        records: list[tuple[int, bytes]] = []
        pos = 0
        while pos + 4 <= len(wb_stream):
            rid, rlen = struct.unpack_from("<HH", wb_stream, pos)
            records.append((rid, wb_stream[pos + 4 : pos + 4 + rlen]))
            pos += 4 + rlen

        sst_strings: list[str] = []
        rec_idx = 0
        while rec_idx < len(records):
            rid, rdata = records[rec_idx]
            if rid == 0x00FC and len(rdata) >= 8:
                chunks = [rdata]
                nxt = rec_idx + 1
                while nxt < len(records) and records[nxt][0] == 0x003C:
                    chunks.append(records[nxt][1])
                    nxt += 1
                cst_unique = struct.unpack_from("<I", chunks[0], 4)[0]
                c_i, c_off = 0, 8
                for _ in range(min(cst_unique, 15000)):
                    while c_i < len(chunks) and c_off >= len(chunks[c_i]):
                        c_i += 1
                        c_off = 0
                    if c_i >= len(chunks) or c_off + 3 > len(chunks[c_i]):
                        break
                    cch, flags = struct.unpack_from("<HB", chunks[c_i], c_off)
                    c_off += 3
                    rt_runs = 0
                    ext_len = 0
                    if flags & 0x08:
                        if c_off + 2 > len(chunks[c_i]):
                            break
                        rt_runs = struct.unpack_from("<H", chunks[c_i], c_off)[0]
                        c_off += 2
                    if flags & 0x04:
                        if c_off + 4 > len(chunks[c_i]):
                            break
                        ext_len = struct.unpack_from("<I", chunks[c_i], c_off)[0]
                        c_off += 4
                    is_u16 = bool(flags & 0x01)
                    rem = cch
                    parts: list[str] = []
                    while rem > 0 and c_i < len(chunks):
                        if c_off >= len(chunks[c_i]):
                            c_i += 1
                            if c_i >= len(chunks) or len(chunks[c_i]) == 0:
                                break
                            is_u16 = bool(chunks[c_i][0] & 0x01)
                            c_off = 1
                        step = 2 if is_u16 else 1
                        avail = (len(chunks[c_i]) - c_off) // step
                        take = min(rem, avail)
                        if take <= 0:
                            c_off = len(chunks[c_i])
                            continue
                        raw_seg = chunks[c_i][c_off : c_off + take * step]
                        parts.append(
                            raw_seg.decode("utf-16-le" if is_u16 else "latin-1", errors="ignore")
                        )
                        c_off += take * step
                        rem -= take
                    skip_b = rt_runs * 4 + ext_len
                    while skip_b > 0 and c_i < len(chunks):
                        avail_b = len(chunks[c_i]) - c_off
                        if avail_b <= 0:
                            c_i += 1
                            c_off = 0
                            continue
                        used = min(skip_b, avail_b)
                        c_off += used
                        skip_b -= used
                    sst_strings.append(re.sub(r"\s+", " ", "".join(parts)).strip())
                rec_idx = nxt
                continue
            rec_idx += 1

        rows_map: dict[tuple[int, int], list[tuple[int, str]]] = {}
        sheet_idx = 0
        for rid, rdata in records:
            if rid == 0x0809 and len(rdata) >= 4:
                sub_type = struct.unpack_from("<H", rdata, 2)[0]
                if sub_type == 0x0010:
                    sheet_idx += 1
            elif rid == 0x00FD and len(rdata) >= 10:
                r_no, c_no, _xf, s_idx = struct.unpack_from("<HHHI", rdata, 0)
                if 0 <= s_idx < len(sst_strings) and sst_strings[s_idx]:
                    rows_map.setdefault((sheet_idx, r_no), []).append((c_no, sst_strings[s_idx]))
            elif rid == 0x0204 and len(rdata) >= 9:
                r_no, c_no, _xf, cch, flg = struct.unpack_from("<HHHHB", rdata, 0)
                is_u16 = bool(flg & 0x01)
                raw_s = rdata[9 : 9 + cch * (2 if is_u16 else 1)]
                val_s = re.sub(
                    r"\s+",
                    " ",
                    raw_s.decode("utf-16-le" if is_u16 else "latin-1", errors="ignore"),
                ).strip()
                if val_s:
                    rows_map.setdefault((sheet_idx, r_no), []).append((c_no, val_s))
            elif rid == 0x0203 and len(rdata) >= 14:
                r_no, c_no, _xf, num_v = struct.unpack_from("<HHHd", rdata, 0)
                if math.isfinite(num_v):
                    s_num = _format_decimal_clean(Decimal(str(num_v)))
                    if s_num:
                        rows_map.setdefault((sheet_idx, r_no), []).append((c_no, s_num))
            elif rid == 0x027E and len(rdata) >= 10:
                r_no, c_no, _xf, rk_v = struct.unpack_from("<HHHI", rdata, 0)
                s_rk = _decode_biff8_rk(rk_v)
                if s_rk:
                    rows_map.setdefault((sheet_idx, r_no), []).append((c_no, s_rk))
            elif rid == 0x00BD and len(rdata) >= 10:
                r_no, first_c = struct.unpack_from("<HH", rdata, 0)
                n_rks = (len(rdata) - 6) // 6
                for k_i in range(n_rks):
                    _xf, rk_v = struct.unpack_from("<HI", rdata, 4 + k_i * 6)
                    s_rk = _decode_biff8_rk(rk_v)
                    if s_rk:
                        rows_map.setdefault((sheet_idx, r_no), []).append((first_c + k_i, s_rk))

        out_rows: list[str] = []
        scrubbed_cols_by_sheet: dict[int, set[int]] = {}
        for key in sorted(rows_map.keys()):
            s_id, _r_id = key
            row_cells = sorted(rows_map[key], key=lambda x: x[0])
            scrubbed = scrubbed_cols_by_sheet.setdefault(s_id, set())
            if commercial_col_hdr_re is not None and not scrubbed and len(row_cells) >= 3:
                for col_id, val in row_cells:
                    if commercial_col_hdr_re.search(val.strip()):
                        scrubbed.add(col_id)
            ordered_cells = [val for col_id, val in row_cells if val and col_id not in scrubbed]
            if ordered_cells:
                out_rows.append(" | ".join(ordered_cells))
                if max_rows is not None and len(out_rows) >= max_rows:
                    break
        return out_rows
    except Exception as exc:
        _LOGGER.warning("BIFF8 XLS raw record decode skipped: %s", exc)
        return []


def _extract_ole2_or_binary_text_runs(raw_bytes: bytes, max_runs: int | None = 80) -> list[str]:
    """Extracts UTF-16LE and printable ASCII text runs from legacy OLE2 (.xls, .doc, .msg) streams."""
    lines: list[str] = []
    # 1. UTF-16LE runs (used heavily in BIFF8 .xls, Word .doc, and Outlook .msg streams)
    for m16 in re.finditer(rb"(?:[\x20-\x7e]\x00){4,}", raw_bytes):
        decoded = m16.group(0).decode("utf-16-le", errors="ignore").strip()
        if len(decoded) >= 4 and any(ch.isalpha() for ch in decoded):
            lines.append(decoded)
            if max_runs is not None and len(lines) >= max_runs:
                break
    # 2. Printable ASCII runs
    if max_runs is None or len(lines) < max_runs:
        for m8 in re.finditer(rb"[\x20-\x7e]{6,}", raw_bytes):
            decoded = m8.group(0).decode("latin-1", errors="ignore").strip()
            # Skip binary OLE2 directory boilerplate
            if any(
                noise in decoded
                for noise in ("Root Entry", "SummaryInformation", "DocumentSummaryInformation", "__substg1.0_")
            ):
                continue
            if len(decoded) >= 6 and sum(ch.isalnum() for ch in decoded) >= 4:
                lines.append(decoded)
                if max_runs is not None and len(lines) >= max_runs:
                    break
    return lines


def _parse_pdf_cmap(dec: bytes) -> dict[str, str]:
    cmap: dict[str, str] = {}
    for block in re.findall(rb"beginbfchar(.*?)endbfchar", dec, re.S):
        for src, dst in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
            try:
                cmap[src.upper().decode("ascii")] = bytes.fromhex(dst.decode("ascii")).decode(
                    "utf-16-be", errors="ignore"
                )
            except (ValueError, UnicodeDecodeError) as cmap_exc:
                _LOGGER.debug("PDF CMap bfchar decode skipped: %s", cmap_exc)
    for block in re.findall(rb"beginbfrange(.*?)endbfrange", dec, re.S):
        for s_hex, e_hex, d_hex in re.findall(
            rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block
        ):
            try:
                s_val, e_val, d_val = int(s_hex, 16), int(e_hex, 16), int(d_hex, 16)
                width = len(s_hex)
                for idx in range(min(256, e_val - s_val + 1)):
                    cmap[f"{s_val + idx:0{width}X}"] = chr(d_val + idx)
            except (ValueError, OverflowError) as cmap_exc:
                _LOGGER.debug("PDF CMap bfrange decode skipped: %s", cmap_exc)
        for s_hex, _e_hex, arr in re.findall(
            rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*\[(.*?)\]", block, re.S
        ):
            try:
                s_val = int(s_hex, 16)
                width = len(s_hex)
                dsts = re.findall(rb"<([0-9A-Fa-f]+)>", arr)
                for idx, d_hex in enumerate(dsts):
                    cmap[f"{s_val + idx:0{width}X}"] = bytes.fromhex(d_hex.decode("ascii")).decode(
                        "utf-16-be", errors="ignore"
                    )
            except (ValueError, UnicodeDecodeError) as cmap_exc:
                _LOGGER.debug("PDF CMap bfrange-array decode skipped: %s", cmap_exc)
    return cmap


def extract_pdf_tj_kerning_lines(raw_bytes: bytes) -> list[str]:
    """Reconstructs contiguous words from PDF `[(...)] TJ` kerning arrays (`(T)(-20)(T)(-20)(G)` -> `TTG`)."""
    lines: list[str] = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw_bytes, re.DOTALL):
        chunk = m.group(1)
        dec = b""
        for wbits in (zlib.MAX_WBITS, -zlib.MAX_WBITS):
            try:
                dec = zlib.decompress(chunk, wbits)
                break
            except zlib.error:
                continue
        if not dec:
            dec = chunk
        if b"Tj" not in dec and b"TJ" not in dec:
            continue
        text_s = dec.decode("latin-1", errors="ignore")
        for tj_arr in re.findall(r"\[([^\]]+)\]\s*TJ", text_s):
            parts: list[str] = []
            for tok in re.finditer(r"\((?:\\.|[^\\)])*\)|<([0-9a-fA-F]+)>|(-?\d+(?:\.\d+)?)", tj_arr):
                s = tok.group(0)
                if s.startswith("("):
                    inner = s[1:-1].replace("\\(", "(").replace("\\)", ")").replace("\\\\", "\\")
                    parts.append(inner)
                elif s.startswith("<"):
                    hex_s = tok.group(1)
                    if len(hex_s) % 4 == 0:
                        chars = [
                            chr(int(hex_s[i : i + 4], 16))
                            for i in range(0, len(hex_s), 4)
                            if 32 <= int(hex_s[i : i + 4], 16) <= 126
                        ]
                        parts.append("".join(chars))
                else:
                    try:
                        if Decimal(s) <= Decimal("-180"):
                            parts.append(" ")
                    except InvalidOperation as tok_exc:
                        _LOGGER.debug("PDF TJ numeric kerning token ignored (%r): %s", s, tok_exc)
            line = re.sub(r"\s+", " ", "".join(parts)).strip()
            if len(line) >= 3 and (sum(c.isprintable() for c in line) * 5) >= (len(line) * 4):
                lines.append(line)
    return lines


def _is_boilerplate_noise_line(
    line: str,
    boilerplate_res: tuple[re.Pattern[str], ...] = (),
) -> bool:
    stripped = line.strip()
    if not stripped:
        return True
    return any(pat.search(stripped) for pat in boilerplate_res)


def _page_has_large_embedded_image(page: Any, min_width: int = 350, min_height: int = 120) -> bool:
    try:
        resources = page.get("/Resources")
        if not resources:
            return False
        res_obj = resources.get_object() if hasattr(resources, "get_object") else resources
        xobjs = res_obj.get("/XObject") if hasattr(res_obj, "get") else None
        if not xobjs:
            return False
        xobj_dict = xobjs.get_object() if hasattr(xobjs, "get_object") else xobjs
        strip_height_sum = 0
        for val in xobj_dict.values():
            obj = val.get_object() if hasattr(val, "get_object") else val
            subtype = str(obj.get("/Subtype", ""))
            if subtype == "/Image":
                w = int(obj.get("/Width", 0) or 0)
                h = int(obj.get("/Height", 0) or 0)
                if (w >= min_width and h >= min_height) or (h >= min_width and w >= min_height):
                    return True
                if w >= min_width and h > 0:
                    strip_height_sum += h
                    if strip_height_sum >= min_height:
                        return True
            elif subtype == "/Form":
                f_res = obj.get("/Resources") if hasattr(obj, "get") else None
                f_res_obj = f_res.get_object() if hasattr(f_res, "get_object") else f_res
                f_xobjs = f_res_obj.get("/XObject") if hasattr(f_res_obj, "get") else None
                f_xdict = f_xobjs.get_object() if hasattr(f_xobjs, "get_object") else f_xobjs
                if f_xdict:
                    for sub_val in f_xdict.values():
                        sub_obj = sub_val.get_object() if hasattr(sub_val, "get_object") else sub_val
                        if str(sub_obj.get("/Subtype", "")) == "/Image":
                            sw = int(sub_obj.get("/Width", 0) or 0)
                            sh = int(sub_obj.get("/Height", 0) or 0)
                            if (sw >= min_width and sh >= min_height) or (sh >= min_width and sw >= min_height):
                                return True
                            if sw >= min_width and sh > 0:
                                strip_height_sum += sh
                                if strip_height_sum >= min_height:
                                    return True
    except Exception:
        return False
    return False


def _collapse_spaced_letters(text: str) -> str:
    """Rejoins kerning-spaced single-character runs ('P u r c h a s e' -> 'Purchase')."""
    return re.sub(
        r"(?<![A-Za-z0-9])(?:[A-Za-z]\s){3,}[A-Za-z](?![A-Za-z0-9])",
        lambda m: m.group(0).replace(" ", ""),
        text,
    )


def _extract_pdf_lines_and_notes(
    raw_bytes: bytes,
    filename: str,
    min_font_pt: Decimal,
    injection_patterns: tuple[re.Pattern[str], ...],
    max_pages: int | None = None,
    max_scan_bytes: int = 524288,
    boilerplate_res: tuple[re.Pattern[str], ...] = (),
) -> tuple[list[tuple[int, str, Decimal]], list[str]]:
    has_pdf_header = bool(raw_bytes and b"%PDF" in raw_bytes[:1024])
    scan_slice = raw_bytes[:max_scan_bytes] if (_PdfReader is not None and has_pdf_header) else raw_bytes
    objs: dict[int, tuple[bytes, bytes]] = {}
    for m in re.finditer(rb"(\d+)\s+0\s+obj\b(.*?)endobj", scan_slice, re.S):
        oid = int(m.group(1))
        body = m.group(2)
        sm = re.search(rb"stream\r?\n(.*?)\r?\nendstream", body, re.S)
        if sm:
            s_bytes = sm.group(1)
            dec = s_bytes
            for wbits in (zlib.MAX_WBITS, -zlib.MAX_WBITS):
                try:
                    dec = zlib.decompress(s_bytes, wbits)
                    break
                except zlib.error:
                    continue
            objs[oid] = (body[: sm.start()], dec)
        else:
            objs[oid] = (body, b"")

    extracted_lines: list[tuple[int, str, Decimal]] = []
    security_notes: list[str] = []
    microscopic_fragments: set[str] = set()

    token_re = re.compile(
        rb"/([A-Za-z0-9_.+-]+)\s+(-?[0-9.]+)\s+Tf|\[([^\]]+)\]\s*TJ|\(([^()\\]*(?:\\.[^()\\]*)*)\)|<([0-9A-Fa-f]+)>"
    )
    pre_scan_re = re.compile(
        rb"(\bBT\b)"
        rb"|(-?[0-9.]+)\s+-?[0-9.]+\s+-?[0-9.]+\s+(-?[0-9.]+)\s+-?[0-9.]+\s+-?[0-9.]+\s+Tm"
        rb"|/([A-Za-z0-9_.+-]+)\s+(-?[0-9.]+)\s+Tf"
        rb"|\[([^\]]+)\]\s*TJ|\(([^()\\]*(?:\\.[^()\\]*)*)\)"
    )

    # 1. Pre-scan raw streams for microscopic (< min_font_pt) text layers (accounting for Tm matrix scale)
    for oid in sorted(objs):
        _hdr, dec = objs[oid]
        if not dec or b"Tf" not in dec:
            continue
        cur_fsize = Decimal("10")
        tm_scale = Decimal("1")
        for tok in pre_scan_re.finditer(dec):
            bt_b, tm_a_b, tm_d_b, fname_b, fsize_b, tj_arr_b, ptxt_b = tok.groups()
            if bt_b is not None:
                tm_scale = Decimal("1")
            elif tm_a_b is not None:
                try:
                    tm_scale = max(
                        abs(Decimal(tm_a_b.decode("ascii"))),
                        abs(Decimal(tm_d_b.decode("ascii"))),
                    ) or Decimal("1")
                except (InvalidOperation, UnicodeDecodeError):
                    tm_scale = Decimal("1")
            elif fname_b is not None:
                try:
                    cur_fsize = abs(Decimal(fsize_b.decode("ascii")))
                except (InvalidOperation, UnicodeDecodeError):
                    cur_fsize = Decimal("10")
            elif (cur_fsize * tm_scale) < min_font_pt and (ptxt_b is not None or tj_arr_b is not None):
                eff_pt = cur_fsize * tm_scale
                raw_frag = (ptxt_b or tj_arr_b or b"").decode("latin-1", errors="ignore").strip()
                if raw_frag:
                    _cl, m_notes = PromptInjectionAndMicroscopicSanitizer.sanitize_text(
                        raw_frag,
                        filename,
                        font_size_pt=eff_pt,
                        min_font_pt=min_font_pt,
                        injection_patterns=injection_patterns,
                    )
                    security_notes.extend(m_notes)
                    if len(raw_frag) >= 3:
                        microscopic_fragments.add(raw_frag)

    # 2. Primary PDF 1.5+ (/ObjStm & CMap aware) extraction via pypdf + Shared-Kernel 5-Signal Pathology Probe
    if _PdfReader is not None and has_pdf_header:
        pages_lines_map: dict[int, list[str]] = {}
        try:
            reader = _PdfReader(io.BytesIO(raw_bytes))
            pol = load_cartridge_optical_policy()
            pages_slice = reader.pages[: max(1, max_pages)] if max_pages is not None else reader.pages
            for p_idx, page in enumerate(pages_slice, start=1):
                page_txt = page.extract_text() or ""
                p_valid: list[str] = []
                for raw_ln in page_txt.splitlines():
                    ln = _collapse_spaced_letters(re.sub(r"\s+", " ", raw_ln).strip())
                    if not ln:
                        continue
                    for m_frag in microscopic_fragments:
                        if m_frag in ln:
                            ln = ln.replace(m_frag, "").strip()
                    if len(ln) < 2:
                        continue
                    if probe_text_gibberish_signals(ln, policy=pol).text_layer_corrupt and len(ln) >= 15:
                        continue
                    if _is_boilerplate_noise_line(ln, boilerplate_res=boilerplate_res):
                        continue
                    clean_ln, ln_notes = PromptInjectionAndMicroscopicSanitizer.sanitize_text(
                        ln,
                        filename,
                        font_size_pt=Decimal("10"),
                        min_font_pt=min_font_pt,
                        injection_patterns=injection_patterns,
                    )
                    security_notes.extend(ln_notes)
                    if len(clean_ln) >= 2:
                        p_valid.append(clean_ln[:400])
                pages_lines_map[p_idx] = p_valid
        except Exception as pdf_exc:
            _LOGGER.warning("pypdf extraction fallback for %s: %s", filename, pdf_exc)

        for p_no in sorted(pages_lines_map):
            for ln_s in pages_lines_map[p_no]:
                extracted_lines.append((max(1, p_no), ln_s, Decimal("10")))

        if extracted_lines or microscopic_fragments:
            return (extracted_lines, list(dict.fromkeys(security_notes)))

    # 3. Fallback raw stream & CMap decoder for headerless / synthetic test PDFs
    font_oid_to_cmap: dict[int, dict[str, str]] = {}
    for oid, (hdr, _dec) in objs.items():
        tu = re.search(rb"/ToUnicode\s+(\d+)\s+0\s+R", hdr)
        if tu:
            tu_oid = int(tu.group(1))
            if tu_oid in objs:
                font_oid_to_cmap[oid] = _parse_pdf_cmap(objs[tu_oid][1])

    global_font_map: dict[str, dict[str, str]] = {}
    for _oid, (hdr, dec) in objs.items():
        for fname, foid in re.findall(rb"/([A-Za-z0-9_.+-]+)\s+(\d+)\s+0\s+R", hdr + b" " + dec):
            f_oid = int(foid)
            if f_oid in font_oid_to_cmap:
                global_font_map[fname.decode("latin-1")] = font_oid_to_cmap[f_oid]

    page_counter = 0

    for oid in sorted(objs):
        _hdr, dec = objs[oid]
        if not dec or b"beginbf" in dec:
            continue
        if b"BT" not in dec and b"(" not in dec and b"TJ" not in dec:
            continue

        page_counter += 1
        cur_cmap = next(iter(global_font_map.values()), {})
        cur_font_size = Decimal("10")
        tokens: list[str] = []

        for tok in token_re.finditer(dec):
            fname, fsize, tj_arr_bytes, ptxt, htxt = tok.groups()
            if fname is not None:
                fn_s = fname.decode("latin-1")
                if fn_s in global_font_map:
                    cur_cmap = global_font_map[fn_s]
                try:
                    cur_font_size = abs(Decimal(fsize.decode("ascii")))
                except (InvalidOperation, UnicodeDecodeError):
                    cur_font_size = Decimal("10")
            elif tj_arr_bytes is not None:
                arr_s = tj_arr_bytes.decode("latin-1", errors="ignore")
                parts: list[str] = []
                for sub_tok in re.finditer(r"\((?:\\.|[^\\)])*\)|<([0-9a-fA-F]+)>|(-?\d+(?:\.\d+)?)", arr_s):
                    st = sub_tok.group(0)
                    if st.startswith("("):
                        parts.append(st[1:-1].replace("\\(", "(").replace("\\)", ")").replace("\\\\", "\\"))
                    elif st.startswith("<") and cur_cmap:
                        hstr = sub_tok.group(1).upper()
                        key_len = 4 if any(len(k) == 4 for k in cur_cmap) and len(hstr) % 4 == 0 else 2
                        parts.append("".join(cur_cmap.get(hstr[i : i + key_len], "") for i in range(0, len(hstr), key_len)))
                    else:
                        try:
                            if Decimal(st) <= Decimal("-180"):
                                parts.append(" ")
                        except InvalidOperation as tok_exc:
                            _LOGGER.debug("PDF fallback TJ numeric kerning token ignored (%r): %s", st, tok_exc)
                word = "".join(parts)
                if word and (sum(c.isprintable() for c in word) * 4) >= max(4, len(word) * 3):
                    clean_w, notes = PromptInjectionAndMicroscopicSanitizer.sanitize_text(
                        word,
                        filename,
                        font_size_pt=cur_font_size,
                        min_font_pt=min_font_pt,
                        injection_patterns=injection_patterns,
                    )
                    security_notes.extend(notes)
                    if clean_w:
                        tokens.append(clean_w)
            elif ptxt is not None:
                s = re.sub(rb"\\([()\\])", rb"\1", ptxt)
                t = s.decode("latin-1", errors="ignore")
                if (sum(c.isprintable() for c in t) * 4) >= max(4, len(t) * 3):
                    clean_t, notes = PromptInjectionAndMicroscopicSanitizer.sanitize_text(
                        t,
                        filename,
                        font_size_pt=cur_font_size,
                        min_font_pt=min_font_pt,
                        injection_patterns=injection_patterns,
                    )
                    security_notes.extend(notes)
                    if clean_t:
                        tokens.append(clean_t)
            elif htxt is not None and cur_cmap:
                hstr = htxt.upper().decode("ascii")
                key_len = 4 if any(len(k) == 4 for k in cur_cmap) and len(hstr) % 4 == 0 else 2
                chars = [cur_cmap.get(hstr[i : i + key_len], "") for i in range(0, len(hstr), key_len)]
                word = "".join(chars)
                if word:
                    clean_w, notes = PromptInjectionAndMicroscopicSanitizer.sanitize_text(
                        word,
                        filename,
                        font_size_pt=cur_font_size,
                        min_font_pt=min_font_pt,
                        injection_patterns=injection_patterns,
                    )
                    security_notes.extend(notes)
                    if clean_w:
                        tokens.append(clean_w)

        if tokens:
            joined = _collapse_spaced_letters(re.sub(r"\s+", " ", " ".join(tokens)).strip())
            if len(joined) > 4:
                clauses = re.split(
                    r"(?=(?:Item[-\s]*\d+|MODEL\s+NO|LIQUID\s*:|CC\s+DIST|Quantity\s*:|Tag\s+No|Service\s*:|Subject\s*:|Dear\s+))",
                    joined,
                    flags=re.IGNORECASE,
                )
                for cl in clauses:
                    cl_clean = cl.strip()
                    if len(cl_clean) >= 4:
                        extracted_lines.append((max(1, min(page_counter, 50)), cl_clean[:400], cur_font_size))

    return (extracted_lines, list(dict.fromkeys(security_notes)))


def _pdf_has_large_scan_image(raw_bytes: bytes, *, max_pages: int | None = None) -> bool:
    """Returns True if any inspected PDF page embeds a large raster image (`/Image` XObject)."""
    if _PdfReader is None or not raw_bytes or b"%PDF" not in raw_bytes[:1024]:
        return False
    try:
        reader = _PdfReader(io.BytesIO(raw_bytes))
        pages_slice = reader.pages[: max(1, max_pages)] if max_pages is not None else reader.pages
        return any(_page_has_large_embedded_image(page) for page in pages_slice)
    except Exception:
        return False


_STRAY_HEADER_SPAN_RE = re.compile(
    r"^(?:page\s+\d+(?:\s+of\s+\d+)?|attachment\s*:|file\s*:|scanned\b|confidential\b|\d+\s*$)",
    re.IGNORECASE,
)


def _spans_represent_sparse_or_stray_headers(spans: Sequence[SourceSpanAnchor]) -> bool:
    """True when `<= 8` extracted spans lack substantive body text and look like stray headers."""
    if not spans:
        return True
    if len(spans) > 8:
        return False
    non_stray_chars = 0
    substantive_spec_spans = 0
    for sp in spans:
        q = sp.verbatim_quote.strip()
        if not q or _STRAY_HEADER_SPAN_RE.match(q):
            continue
        non_stray_chars += len(q)
        if len(q) >= 30 or (
            sp.span_kind == "TABLE_CELL"
            and re.search(r"\b\d+(?:\.\d+)?\s*(?:bar|kg|°?c|deg|mm|nb|dn)\b", q, re.IGNORECASE)
        ):
            substantive_spec_spans += 1
    return non_stray_chars < 200 and substantive_spec_spans < 2


class FrugalMultimodalIntakeAdapter(DocumentLayoutExtractionPort, DrawingGeometryExtractionPort):
    """Concrete policy-driven multimodal extractor with zero hardcoded domain literals or leak indexes."""

    def __init__(
        self,
        airlock_port: DocumentIntakeAirlockPort | None = None,
        blob_vault_port: ArtifactBlobVaultPort | None = None,
        tenant_id: str | None = None,
        runtime_policies: dict[str, Any] | None = None,
    ) -> None:
        pol_root = runtime_policies if runtime_policies is not None else _load_runtime_policies()
        airlock_pol = dict(pol_root.get("airlock_policy") or {})
        self._vault: ArtifactBlobVaultPort = blob_vault_port or ClaimCheckArtifactVaultAdapter()
        self._airlock: DocumentIntakeAirlockPort = airlock_port or DocumentIntakeAirlockAdapter(
            blob_vault=self._vault,
            airlock_policy=airlock_pol,
        )
        self._tenant_id = tenant_id or str(pol_root.get("tenant_id", "DEFAULT_TENANT"))
        self._airlock_policy = airlock_pol

        cb = dict(airlock_pol.get("confidence_bands_bps") or {})
        self._conf_thresholds = ConfidenceBandThresholds(
            tau_green_bps=int(cb.get("green_min_bps", 9800)),
            tau_verified_bps=int(cb.get("verified_min_bps", 9500)),
            tau_amber_bps=int(cb.get("amber_min_bps", 8500)),
            scale_bps=int(cb.get("basis_points", 10000)),
        )
        self._zip_max_ratio = Decimal(str(airlock_pol.get("zip_max_compression_ratio", 100)))
        self._zip_max_bytes = int(airlock_pol.get("zip_max_uncompressed_bytes", 209715200))
        self._min_pdf_pt = Decimal(str(airlock_pol.get("microscopic_pdf_tf_pt_limit", 3)))
        self._min_docx_pt = Decimal(str(airlock_pol.get("microscopic_docx_half_pt_limit", 6))) / Decimal("2")
        sched_limits = dict(pol_root.get("schedule_limits_policy") or {})
        self._pdf_max_pages_spec = _optional_positive_int(
            sched_limits["pdf_max_pages_spec"]
            if "pdf_max_pages_spec" in sched_limits
            else airlock_pol.get("pdf_max_pages_spec", None)
        )
        self._pdf_max_pages_gtc = _optional_positive_int(
            sched_limits["pdf_max_pages_gtc"]
            if "pdf_max_pages_gtc" in sched_limits
            else airlock_pol.get("pdf_max_pages_gtc", None)
        )
        self._pdf_scan_max_bytes = int(airlock_pol.get("pdf_raw_stream_scan_max_bytes", 524288))
        self._pdf_max_spans_per_doc = _optional_positive_int(
            sched_limits["pdf_max_spans_per_doc"]
            if "pdf_max_spans_per_doc" in sched_limits
            else airlock_pol.get("pdf_max_spans_per_doc", None)
        )
        self._boilerplate_res = tuple(
            re.compile(str(p)) for p in (airlock_pol.get("boilerplate_noise_line_regexes") or ())
        )
        self._drawing_keep_re = re.compile(str(airlock_pol.get("drawing_line_keep_regex", r".*")))
        self._dedup_by_sha256 = bool(airlock_pol.get("deduplicate_admitted_by_sha256", True))
        self._ole2_max_runs = _optional_positive_int(
            sched_limits["ole2_max_text_runs"]
            if "ole2_max_text_runs" in sched_limits
            else airlock_pol.get("ole2_max_text_runs", None)
        )
        self._default_buyer_name = str(airlock_pol.get("default_buyer_name", "Customer"))
        self._default_iso_date = str(airlock_pol.get("default_effective_iso_timestamp", "2026-08-10"))[:10]
        self._injection_patterns = tuple(
            re.compile(str(p)) for p in (airlock_pol.get("prompt_injection_regexes") or ())
        )
        self._competitor_re = re.compile(str(airlock_pol.get("competitor_vendor_strip_regex", r"(?!)")))
        self._gtc_filter_re = re.compile(str(airlock_pol.get("gtc_tech_filter_regex", r".*")))
        self._topic_rules = tuple(
            (str(dict(r)["topic"]), re.compile(str(dict(r)["regex"])))
            for r in (airlock_pol.get("parameter_topic_rules") or ())
        )
        t2_nv_pat = airlock_pol.get("t2_non_value_prompt_regex")
        self._t2_non_val_re = re.compile(str(t2_nv_pat)) if t2_nv_pat else None
        t3_mp_pat = airlock_pol.get("t3_model_protected_regex")
        self._t3_model_prot_re = re.compile(str(t3_mp_pat)) if t3_mp_pat else None
        comm_col_pat = str(airlock_pol.get("commercial_column_header_regex", "")).strip()
        self._commercial_col_hdr_re = re.compile(comm_col_pat) if comm_col_pat else None
        self._offer_markers = tuple(str(m).lower() for m in (airlock_pol.get("offer_xml_markers") or ()))

    def _build_filename_subject_span(self, art: PacketArtifactClassification) -> SourceSpanAnchor | None:
        """Extracts non-ID subject words from admitted filename (stripping leading case numbers)."""
        stem = os.path.splitext(art.original_filename)[0]
        cleaned = re.sub(r"^0*\d{4,6}(?:[\s_-]*R\d+)?[\s_.-]*", "", stem, flags=re.IGNORECASE)
        cleaned = re.sub(r"[_\-.]+", " ", cleaned).strip()
        if len(cleaned) < 2 or cleaned.isdigit():
            return None
        c_cell, c_page = Decimal("0.96"), Decimal("0.96")
        return SourceSpanAnchor(
            span_id=f"SPAN-{art.artifact_id}-FNAME",
            artifact_id=art.artifact_id,
            doc_sha256=art.doc_sha256,
            page_number=1,
            bbox_norm=PAGE_ANCHOR_ONLY_BBOX_NORM,
            bbox_bps=PAGE_ANCHOR_ONLY_BBOX_BPS,
            verbatim_quote=f"Attachment Subject: {cleaned}",
            c_cell_cal=c_cell,
            c_page_cal=c_page,
            optical_band=FourBandConfidenceScale.classify(c_cell, c_page, self._conf_thresholds),
            span_kind="FILENAME_HEADER",
            authority_stratum=art.authority_stratum or "T3",
        )

    def _extract_csv_spans(
        self,
        art: PacketArtifactClassification,
        raw_bytes: bytes,
    ) -> tuple[list[SourceSpanAnchor], list[str]]:
        text = raw_bytes.decode("utf-8", errors="ignore")
        reader = csv.reader(io.StringIO(text))
        rows = [[cell.strip() for cell in row] for row in reader if any(cell.strip() for cell in row)]
        spans: list[SourceSpanAnchor] = []
        notes: list[str] = []
        if not rows:
            return (spans, notes)

        headers = rows[0]
        for r_idx, row in enumerate(rows[1:], start=1):
            pairs: list[str] = []
            for c_idx, val in enumerate(row):
                if not val:
                    continue
                hdr = headers[c_idx].strip() if c_idx < len(headers) and headers[c_idx].strip() else f"Col_{c_idx + 1}"
                if self._commercial_col_hdr_re is not None and self._commercial_col_hdr_re.search(hdr):
                    continue
                pairs.append(f"{hdr}: {val}")
            if not pairs:
                continue
            row_summary = " | ".join(pairs)
            clean_summary, row_notes = PromptInjectionAndMicroscopicSanitizer.sanitize_text(
                row_summary,
                art.original_filename,
                min_font_pt=self._min_pdf_pt,
                injection_patterns=self._injection_patterns,
            )
            notes.extend(row_notes)
            if not clean_summary:
                continue
            c_cell, c_page = Decimal("0.99"), Decimal("0.99")
            spans.append(
                SourceSpanAnchor(
                    span_id=f"SPAN-{art.artifact_id}-CSV-R{r_idx:03d}",
                    artifact_id=art.artifact_id,
                    doc_sha256=art.doc_sha256,
                    page_number=1,
                    bbox_norm=PAGE_ANCHOR_ONLY_BBOX_NORM,
                    bbox_bps=PAGE_ANCHOR_ONLY_BBOX_BPS,
                    verbatim_quote=clean_summary[:400],
                    c_cell_cal=c_cell,
                    c_page_cal=c_page,
                    optical_band=FourBandConfidenceScale.classify(c_cell, c_page, self._conf_thresholds),
                    span_kind="TABLE_CELL",
                    authority_stratum=art.authority_stratum or "T3",
                )
            )
        return (spans, notes)

    def _extract_xlsx_spans(
        self,
        art: PacketArtifactClassification,
        raw_bytes: bytes,
    ) -> tuple[list[SourceSpanAnchor], list[str]]:
        spans: list[SourceSpanAnchor] = []
        notes: list[str] = []
        if raw_bytes.startswith(b"\xd0\xcf\x11\xe0"):
            runs = _extract_biff8_xls_rows(
                raw_bytes,
                max_rows=self._ole2_max_runs,
                commercial_col_hdr_re=self._commercial_col_hdr_re,
            )
            if not runs:
                runs = _extract_ole2_or_binary_text_runs(raw_bytes, max_runs=60)
            for r_idx, run_str in enumerate(runs, start=1):
                clean_run, r_notes = PromptInjectionAndMicroscopicSanitizer.sanitize_text(
                    run_str,
                    art.original_filename,
                    min_font_pt=self._min_pdf_pt,
                    injection_patterns=self._injection_patterns,
                )
                notes.extend(r_notes)
                if clean_run:
                    c_cell, c_page = Decimal("0.96"), Decimal("0.96")
                    spans.append(
                        SourceSpanAnchor(
                            span_id=f"SPAN-{art.artifact_id}-BIFF-R{r_idx:03d}",
                            artifact_id=art.artifact_id,
                            doc_sha256=art.doc_sha256,
                            page_number=1,
                            bbox_norm=PAGE_ANCHOR_ONLY_BBOX_NORM,
                            bbox_bps=PAGE_ANCHOR_ONLY_BBOX_BPS,
                            verbatim_quote=clean_run[:400],
                            c_cell_cal=c_cell,
                            c_page_cal=c_page,
                            optical_band=FourBandConfidenceScale.classify(c_cell, c_page, self._conf_thresholds),
                            span_kind="TABLE_CELL",
                            authority_stratum=art.authority_stratum or "T3",
                        )
                    )
            return (spans, notes)
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
                _verify_safe_zip_and_xml(zf, art.original_filename, self._zip_max_ratio, self._zip_max_bytes)
                shared_strings: list[str] = []
                if "xl/sharedStrings.xml" in zf.namelist():
                    ss_root = _safe_parse_xml_bytes(zf.read("xl/sharedStrings.xml"), art.original_filename)
                    for si in ss_root.iter():
                        if si.tag.endswith("}si") or si.tag == "si":
                            texts = [t.text or "" for t in si.iter() if (t.tag.endswith("}t") or t.tag == "t")]
                            shared_strings.append("".join(texts).strip())

                sheet_names = sorted(
                    n for n in zf.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
                )
                for s_idx, s_name in enumerate(sheet_names, start=1):
                    ws_root = _safe_parse_xml_bytes(zf.read(s_name), art.original_filename)
                    row_index = 0
                    scrubbed_cols: set[str] = set()
                    for row_el in ws_root.iter():
                        if not (row_el.tag.endswith("}row") or row_el.tag == "row"):
                            continue
                        row_pairs: list[tuple[str, str]] = []
                        for c_el in row_el:
                            if not (c_el.tag.endswith("}c") or c_el.tag == "c"):
                                continue
                            col_ref = re.sub(r"[^A-Za-z]", "", c_el.attrib.get("r", "")).upper()
                            c_type = c_el.attrib.get("t", "")
                            v_text = ""
                            for child in c_el:
                                if child.tag.endswith("}v") or child.tag == "v":
                                    v_text = (child.text or "").strip()
                                elif child.tag.endswith("}is") or child.tag == "is":
                                    v_text = "".join(
                                        t.text or "" for t in child.iter() if (t.tag.endswith("}t") or t.tag == "t")
                                    ).strip()
                            if c_type == "s" and v_text.isdigit():
                                idx_val = int(v_text)
                                if 0 <= idx_val < len(shared_strings):
                                    v_text = shared_strings[idx_val]
                            if v_text:
                                row_pairs.append((col_ref, v_text))
                        if self._commercial_col_hdr_re is not None and len(row_pairs) >= 3 and not scrubbed_cols:
                            for col_r, val_s in row_pairs:
                                if col_r and self._commercial_col_hdr_re.search(val_s.strip()):
                                    scrubbed_cols.add(col_r)
                        cell_vals = [
                            val_s for col_r, val_s in row_pairs if not (col_r and col_r in scrubbed_cols)
                        ]
                        if cell_vals:
                            row_index += 1
                            row_str = " | ".join(cell_vals)
                            clean_row, r_notes = PromptInjectionAndMicroscopicSanitizer.sanitize_text(
                                row_str,
                                art.original_filename,
                                min_font_pt=self._min_pdf_pt,
                                injection_patterns=self._injection_patterns,
                            )
                            notes.extend(r_notes)
                            if clean_row:
                                c_cell, c_page = Decimal("0.99"), Decimal("0.99")
                                spans.append(
                                    SourceSpanAnchor(
                                        span_id=f"SPAN-{art.artifact_id}-XLS-S{s_idx}R{row_index:03d}",
                                        artifact_id=art.artifact_id,
                                        doc_sha256=art.doc_sha256,
                                        page_number=s_idx,
                                        bbox_norm=PAGE_ANCHOR_ONLY_BBOX_NORM,
                                        bbox_bps=PAGE_ANCHOR_ONLY_BBOX_BPS,
                                        verbatim_quote=clean_row[:400],
                                        c_cell_cal=c_cell,
                                        c_page_cal=c_page,
                                        optical_band=FourBandConfidenceScale.classify(
                                            c_cell, c_page, self._conf_thresholds
                                        ),
                                        span_kind="TABLE_CELL",
                                        authority_stratum=art.authority_stratum or "T3",
                                    )
                                )
                return (spans, notes)
        except zipfile.BadZipFile:
            # Legacy BIFF8 OLE2 .xls workbook fallback: parse SST + worksheet cell records first
            runs = _extract_biff8_xls_rows(
                raw_bytes,
                max_rows=self._ole2_max_runs,
                commercial_col_hdr_re=self._commercial_col_hdr_re,
            )
            if not runs:
                runs = _extract_ole2_or_binary_text_runs(raw_bytes, max_runs=60)
            for r_idx, run_str in enumerate(runs, start=1):
                clean_run, r_notes = PromptInjectionAndMicroscopicSanitizer.sanitize_text(
                    run_str,
                    art.original_filename,
                    min_font_pt=self._min_pdf_pt,
                    injection_patterns=self._injection_patterns,
                )
                notes.extend(r_notes)
                if clean_run:
                    c_cell, c_page = Decimal("0.96"), Decimal("0.96")
                    spans.append(
                        SourceSpanAnchor(
                            span_id=f"SPAN-{art.artifact_id}-BIFF-R{r_idx:03d}",
                            artifact_id=art.artifact_id,
                            doc_sha256=art.doc_sha256,
                            page_number=1,
                            bbox_norm=PAGE_ANCHOR_ONLY_BBOX_NORM,
                            bbox_bps=PAGE_ANCHOR_ONLY_BBOX_BPS,
                            verbatim_quote=clean_run[:400],
                            c_cell_cal=c_cell,
                            c_page_cal=c_page,
                            optical_band=FourBandConfidenceScale.classify(c_cell, c_page, self._conf_thresholds),
                            span_kind="TABLE_CELL",
                            authority_stratum=art.authority_stratum or "T3",
                        )
                    )
        except Exception as exc:
            notes.append(f"XLSX_PARSE_WARNING::{art.original_filename}::{type(exc).__name__}")
        return (spans, notes)

    def _extract_docx_or_doc_spans(
        self,
        art: PacketArtifactClassification,
        raw_bytes: bytes,
    ) -> tuple[list[SourceSpanAnchor], list[str]]:
        spans: list[SourceSpanAnchor] = []
        notes: list[str] = []
        lower = art.original_filename.lower()

        if lower.endswith(".docx"):
            try:
                with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
                    _verify_safe_zip_and_xml(zf, art.original_filename, self._zip_max_ratio, self._zip_max_bytes)
                    if "word/document.xml" in zf.namelist():
                        root = _safe_parse_xml_bytes(zf.read("word/document.xml"), art.original_filename)
                        row_idx = 0
                        # 1. Extract structured table rows first so Key | Value stay paired
                        for tbl in root.iter():
                            if not (tbl.tag.endswith("}tbl") or tbl.tag == "tbl"):
                                continue
                            for tr in tbl:
                                if not (tr.tag.endswith("}tr") or tr.tag == "tr"):
                                    continue
                                row_cells: list[str] = []
                                for tc in tr:
                                    if not (tc.tag.endswith("}tc") or tc.tag == "tc"):
                                        continue
                                    cell_parts: list[str] = []
                                    for r_el in tc.iter():
                                        if not (r_el.tag.endswith("}r") or r_el.tag == "r"):
                                            continue
                                        font_pt: Decimal | None = None
                                        is_hidden = False
                                        r_chars: list[str] = []
                                        for sub in r_el.iter():
                                            if sub.tag.endswith("}vanish") or sub.tag == "vanish":
                                                is_hidden = True
                                            elif sub.tag.endswith("}sz") or sub.tag == "sz":
                                                for k, v in sub.attrib.items():
                                                    if k.endswith("val") and str(v).isdigit():
                                                        font_pt = Decimal(int(v)) / Decimal("2")
                                            elif (sub.tag.endswith("}t") or sub.tag == "t") and sub.text:
                                                r_chars.append(sub.text)
                                        raw_run = "".join(r_chars)
                                        if raw_run:
                                            clean_r, r_notes = PromptInjectionAndMicroscopicSanitizer.sanitize_text(
                                                raw_run,
                                                art.original_filename,
                                                font_size_pt=font_pt,
                                                is_hidden_layer=is_hidden,
                                                min_font_pt=self._min_docx_pt,
                                                injection_patterns=self._injection_patterns,
                                            )
                                            notes.extend(r_notes)
                                            if clean_r:
                                                cell_parts.append(clean_r)
                                    c_str = re.sub(r"\s+", " ", " ".join(cell_parts)).strip()
                                    if c_str:
                                        row_cells.append(c_str)
                                if row_cells:
                                    row_idx += 1
                                    joined_row = " | ".join(row_cells)
                                    c_cell, c_page = Decimal("0.99"), Decimal("0.99")
                                    spans.append(
                                        SourceSpanAnchor(
                                            span_id=f"SPAN-{art.artifact_id}-DOCX-T{row_idx:03d}",
                                            artifact_id=art.artifact_id,
                                            doc_sha256=art.doc_sha256,
                                            page_number=1 + (row_idx // 25),
                                            bbox_norm=PAGE_ANCHOR_ONLY_BBOX_NORM,
                                            bbox_bps=PAGE_ANCHOR_ONLY_BBOX_BPS,
                                            verbatim_quote=joined_row[:400],
                                            c_cell_cal=c_cell,
                                            c_page_cal=c_page,
                                            optical_band=FourBandConfidenceScale.classify(
                                                c_cell, c_page, self._conf_thresholds
                                            ),
                                            span_kind="TABLE_CELL",
                                            authority_stratum=art.authority_stratum or "T3",
                                        )
                                    )

                        # 2. Extract top-level body paragraphs
                        body = next((el for el in root if el.tag.endswith("}body") or el.tag == "body"), root)
                        para_idx = 0
                        for elem in body:
                            if not (elem.tag.endswith("}p") or elem.tag == "p"):
                                continue
                            run_texts: list[str] = []
                            for r_el in elem.iter():
                                if r_el.tag.endswith("}r") or r_el.tag == "r":
                                    font_pt = None
                                    is_hidden = False
                                    r_chars = []
                                    for sub in r_el.iter():
                                        if sub.tag.endswith("}vanish") or sub.tag == "vanish":
                                            is_hidden = True
                                        elif sub.tag.endswith("}sz") or sub.tag == "sz":
                                            for k, v in sub.attrib.items():
                                                if k.endswith("val") and str(v).isdigit():
                                                    font_pt = Decimal(int(v)) / Decimal("2")
                                        elif (sub.tag.endswith("}t") or sub.tag == "t") and sub.text:
                                            r_chars.append(sub.text)
                                    raw_run = "".join(r_chars)
                                    if raw_run:
                                        clean_r, r_notes = PromptInjectionAndMicroscopicSanitizer.sanitize_text(
                                            raw_run,
                                            art.original_filename,
                                            font_size_pt=font_pt,
                                            is_hidden_layer=is_hidden,
                                            min_font_pt=self._min_docx_pt,
                                            injection_patterns=self._injection_patterns,
                                        )
                                        notes.extend(r_notes)
                                        if clean_r:
                                            run_texts.append(clean_r)
                            line_str = re.sub(r"\s+", " ", " ".join(run_texts)).strip()
                            if len(line_str) >= 3:
                                para_idx += 1
                                c_cell, c_page = Decimal("0.99"), Decimal("0.99")
                                spans.append(
                                    SourceSpanAnchor(
                                        span_id=f"SPAN-{art.artifact_id}-DOCX-P{para_idx:03d}",
                                        artifact_id=art.artifact_id,
                                        doc_sha256=art.doc_sha256,
                                        page_number=1 + (para_idx // 25),
                                        bbox_norm=PAGE_ANCHOR_ONLY_BBOX_NORM,
                                        bbox_bps=PAGE_ANCHOR_ONLY_BBOX_BPS,
                                        verbatim_quote=line_str[:400],
                                        c_cell_cal=c_cell,
                                        c_page_cal=c_page,
                                        optical_band=FourBandConfidenceScale.classify(
                                            c_cell, c_page, self._conf_thresholds
                                        ),
                                        span_kind="PROSE_CLAUSE",
                                        authority_stratum=art.authority_stratum or "T3",
                                    )
                                )
                return (spans, notes)
            except Exception as exc:
                notes.append(f"DOCX_PARSE_FALLBACK::{art.original_filename}::{type(exc).__name__}")

        # HTML or legacy OLE2 binary .doc fallback
        if raw_bytes.startswith(b"\xd0\xcf\x11\xe0"):
            doc_runs = _extract_ole2_or_binary_text_runs(raw_bytes, max_runs=60)
            combined = " | ".join(doc_runs)
        else:
            text = raw_bytes.decode("utf-8", errors="ignore")
            text_no_tags = re.sub(r"<style[^>]*>.*?</style>", " ", text, flags=re.S | re.I)
            text_no_tags = re.sub(r"<[^>]+>", " ", text_no_tags)
            combined = re.sub(r"\s+", " ", text_no_tags).strip()

        clean_doc, d_notes = PromptInjectionAndMicroscopicSanitizer.sanitize_text(
            combined,
            art.original_filename,
            min_font_pt=self._min_docx_pt,
            injection_patterns=self._injection_patterns,
        )
        notes.extend(d_notes)
        if clean_doc:
            chunks = [clean_doc[i : i + 320] for i in range(0, min(len(clean_doc), 3200), 320)]
            for idx, ch in enumerate(chunks, start=1):
                c_cell, c_page = Decimal("0.96"), Decimal("0.96")
                spans.append(
                    SourceSpanAnchor(
                        span_id=f"SPAN-{art.artifact_id}-DOC-C{idx:03d}",
                        artifact_id=art.artifact_id,
                        doc_sha256=art.doc_sha256,
                        page_number=1,
                        bbox_norm=PAGE_ANCHOR_ONLY_BBOX_NORM,
                        bbox_bps=PAGE_ANCHOR_ONLY_BBOX_BPS,
                        verbatim_quote=ch,
                        c_cell_cal=c_cell,
                        c_page_cal=c_page,
                        optical_band=FourBandConfidenceScale.classify(c_cell, c_page, self._conf_thresholds),
                        span_kind="PROSE_CLAUSE",
                        authority_stratum=art.authority_stratum or "T3",
                    )
                )
        return (spans, notes)

    def _extract_msg_or_text_spans(
        self,
        art: PacketArtifactClassification,
        raw_bytes: bytes,
    ) -> tuple[list[SourceSpanAnchor], list[str]]:
        spans: list[SourceSpanAnchor] = []
        notes: list[str] = []
        if raw_bytes.startswith(b"\xd0\xcf\x11\xe0"):
            runs = _extract_ole2_or_binary_text_runs(raw_bytes, max_runs=self._ole2_max_runs)
        else:
            txt = raw_bytes.decode("utf-8", errors="ignore")
            txt = re.sub(r"<[^>]+>", " ", txt)
            runs = [ln.strip() for ln in txt.splitlines() if len(ln.strip()) >= 4]

        for idx, r_txt in enumerate(runs, start=1):
            clean_txt, r_notes = PromptInjectionAndMicroscopicSanitizer.sanitize_text(
                r_txt,
                art.original_filename,
                min_font_pt=self._min_pdf_pt,
                injection_patterns=self._injection_patterns,
            )
            notes.extend(r_notes)
            if clean_txt:
                c_cell, c_page = Decimal("0.97"), Decimal("0.97")
                spans.append(
                    SourceSpanAnchor(
                        span_id=f"SPAN-{art.artifact_id}-MSG-{idx:03d}",
                        artifact_id=art.artifact_id,
                        doc_sha256=art.doc_sha256,
                        page_number=1,
                        bbox_norm=PAGE_ANCHOR_ONLY_BBOX_NORM,
                        bbox_bps=PAGE_ANCHOR_ONLY_BBOX_BPS,
                        verbatim_quote=clean_txt[:400],
                        c_cell_cal=c_cell,
                        c_page_cal=c_page,
                        optical_band=FourBandConfidenceScale.classify(c_cell, c_page, self._conf_thresholds),
                        span_kind="PROSE_CLAUSE",
                        authority_stratum=art.authority_stratum or "T4",
                    )
                )
        return (spans, notes)

    def extract_drawing_spans(
        self,
        artifact_id: str,
        file_path: str,
        doc_sha256: str,
    ) -> tuple[SourceSpanAnchor, ...]:
        path_obj = Path(file_path)
        filename = os.path.basename(file_path.replace("\\", "/"))
        lower = filename.lower()
        if path_obj.is_file():
            raw_bytes = path_obj.read_bytes()
        elif file_path.startswith("claim://"):
            try:
                raw_bytes = self._vault.resolve_claim_check_bytes(file_path)
            except Exception as exc:
                _LOGGER.warning("Claim-check read failed for %s: %s", file_path, exc)
                raw_bytes = b""
        else:
            raw_bytes = b""

        if lower.endswith((".jpeg", ".jpg", ".png", ".bmp", ".webp", ".tif", ".tiff")):
            c_cell, c_page = Decimal("0.91"), Decimal("0.90")
            return (
                SourceSpanAnchor(
                    span_id=f"SPAN-{artifact_id}-IMG-001",
                    artifact_id=artifact_id,
                    doc_sha256=doc_sha256,
                    page_number=1,
                    bbox_norm=PAGE_ANCHOR_ONLY_BBOX_NORM,
                    bbox_bps=PAGE_ANCHOR_ONLY_BBOX_BPS,
                    verbatim_quote=f"SITE_OR_NAMEPLATE_PHOTO ({filename}): Deferred to DemandVisionInspectionPort",
                    c_cell_cal=c_cell,
                    c_page_cal=c_page,
                    optical_band=FourBandConfidenceScale.classify(c_cell, c_page, self._conf_thresholds),
                    span_kind="PHOTO_NAMEPLATE",
                    authority_stratum="T3",
                ),
            )

        lines, _notes = _extract_pdf_lines_and_notes(
            raw_bytes,
            filename,
            min_font_pt=self._min_pdf_pt,
            injection_patterns=self._injection_patterns,
            max_pages=self._pdf_max_pages_spec,
            max_scan_bytes=self._pdf_scan_max_bytes,
            boilerplate_res=self._boilerplate_res,
        )
        spans: list[SourceSpanAnchor] = []
        selected_lines: list[tuple[int, str, float]] = []
        seen_drg: set[tuple[int, str]] = set()
        for ln in [*lines[:6], *(x for x in lines if self._drawing_keep_re.search(x[1]))]:
            key_drg = (ln[0], ln[1].strip().lower())
            if key_drg not in seen_drg:
                seen_drg.add(key_drg)
                selected_lines.append(ln)
        if not selected_lines:
            selected_lines = lines
        for idx, (page_no, text_line, _fsize) in enumerate(selected_lines, start=1):
            has_numeric_dim = bool(re.search(r"\b\d{2,5}\b", text_line))
            c_cell = Decimal("0.96") if has_numeric_dim else Decimal("0.92")
            c_page = Decimal("0.95") if has_numeric_dim else Decimal("0.92")
            spans.append(
                SourceSpanAnchor(
                    span_id=f"SPAN-{artifact_id}-DRG-{idx:03d}",
                    artifact_id=artifact_id,
                    doc_sha256=doc_sha256,
                    page_number=page_no,
                    bbox_norm=PAGE_ANCHOR_ONLY_BBOX_NORM,
                    bbox_bps=PAGE_ANCHOR_ONLY_BBOX_BPS,
                    verbatim_quote=text_line[:400],
                    c_cell_cal=c_cell,
                    c_page_cal=c_page,
                    optical_band=FourBandConfidenceScale.classify(c_cell, c_page, self._conf_thresholds),
                    span_kind="DRAWING_DIMENSION",
                    authority_stratum="T3",
                )
            )

        if not spans:
            c_cell, c_page = Decimal("0.90"), Decimal("0.90")
            spans.append(
                SourceSpanAnchor(
                    span_id=f"SPAN-{artifact_id}-DRG-001",
                    artifact_id=artifact_id,
                    doc_sha256=doc_sha256,
                    page_number=1,
                    bbox_norm=PAGE_ANCHOR_ONLY_BBOX_NORM,
                    bbox_bps=PAGE_ANCHOR_ONLY_BBOX_BPS,
                    verbatim_quote=f"CAD_DRAWING_GEOMETRY ({filename}): Deferred to optical/vision pipeline",
                    c_cell_cal=c_cell,
                    c_page_cal=c_page,
                    optical_band=FourBandConfidenceScale.classify(c_cell, c_page, self._conf_thresholds),
                    span_kind="DRAWING_DIMENSION",
                    authority_stratum="T3",
                )
            )
        return tuple(spans)

    def _extract_pdf_artifact_spans(
        self,
        art: PacketArtifactClassification,
        file_path_str: str,
        raw_bytes: bytes,
    ) -> tuple[list[SourceSpanAnchor], list[str]]:
        if art.artifact_role in (
            PacketArtifactRole.ENGINEERING_DRAWING_CAD,
            PacketArtifactRole.SITE_OR_NAMEPLATE_PHOTO,
        ):
            eff_path = file_path_str if Path(file_path_str).is_file() else (art.claim_check_blob_uri or file_path_str)
            drg_spans = self.extract_drawing_spans(art.artifact_id, eff_path, art.doc_sha256)
            return (
                [replace(sp, authority_stratum=art.authority_stratum or "T3") for sp in drg_spans],
                [],
            )

        page_cap = (
            self._pdf_max_pages_gtc
            if art.artifact_role == PacketArtifactRole.BUYER_GTC_TENDER_TERMS
            else self._pdf_max_pages_spec
        )
        lines, sec_notes = _extract_pdf_lines_and_notes(
            raw_bytes,
            art.original_filename,
            min_font_pt=self._min_pdf_pt,
            injection_patterns=self._injection_patterns,
            max_pages=page_cap,
            max_scan_bytes=self._pdf_scan_max_bytes,
            boilerplate_res=self._boilerplate_res,
        )
        spans: list[SourceSpanAnchor] = []

        if art.artifact_role == PacketArtifactRole.BUYER_GTC_TENDER_TERMS:
            filtered_lines = [ln for ln in lines if self._gtc_filter_re.search(ln[1])]
            lines = filtered_lines if filtered_lines else lines

        effective_lines = lines[: self._pdf_max_spans_per_doc] if self._pdf_max_spans_per_doc is not None else lines
        for idx, (page_no, line_txt, _fsize) in enumerate(effective_lines, start=1):
            c_cell = Decimal("0.98") if art.authority_stratum in ("T2", "T3") else Decimal("0.96")
            c_page = Decimal("0.98") if art.authority_stratum in ("T2", "T3") else Decimal("0.96")
            kind = "TABLE_CELL" if (":" in line_txt or "|" in line_txt) else "PROSE_CLAUSE"
            spans.append(
                SourceSpanAnchor(
                    span_id=f"SPAN-{art.artifact_id}-PDF-{idx:03d}",
                    artifact_id=art.artifact_id,
                    doc_sha256=art.doc_sha256,
                    page_number=page_no,
                    bbox_norm=PAGE_ANCHOR_ONLY_BBOX_NORM,
                    bbox_bps=PAGE_ANCHOR_ONLY_BBOX_BPS,
                    verbatim_quote=line_txt[:400],
                    c_cell_cal=c_cell,
                    c_page_cal=c_page,
                    optical_band=FourBandConfidenceScale.classify(c_cell, c_page, self._conf_thresholds),
                    span_kind=kind,
                    authority_stratum=art.authority_stratum or "T3",
                )
            )

        is_sparse_scanned = (not spans) or (
            len(spans) <= 8
            and (
                _pdf_has_large_scan_image(raw_bytes, max_pages=page_cap)
                or _spans_represent_sparse_or_stray_headers(spans)
            )
        )
        if is_sparse_scanned:
            c_cell, c_page = Decimal("0.91"), Decimal("0.90")
            spans.append(
                SourceSpanAnchor(
                    span_id=f"SPAN-{art.artifact_id}-SCAN-001",
                    artifact_id=art.artifact_id,
                    doc_sha256=art.doc_sha256,
                    page_number=1,
                    bbox_norm=PAGE_ANCHOR_ONLY_BBOX_NORM,
                    bbox_bps=PAGE_ANCHOR_ONLY_BBOX_BPS,
                    verbatim_quote=f"SCANNED_DOCUMENT_PAGE ({art.original_filename}): Deferred to optical extraction pipeline",
                    c_cell_cal=c_cell,
                    c_page_cal=c_page,
                    optical_band=FourBandConfidenceScale.classify(c_cell, c_page, self._conf_thresholds),
                    span_kind="PROSE_CLAUSE",
                    authority_stratum=art.authority_stratum or "T3",
                )
            )

        return (spans, sec_notes)

    def _infer_buyer_metadata(
        self,
        spans: tuple[SourceSpanAnchor, ...],
        canonical_case_id: str,
    ) -> tuple[str, str, str]:
        buyer_name = self._default_buyer_name
        enquiry_ref = f"ENQ-{canonical_case_id}"
        enquiry_date = self._default_iso_date

        for sp in spans:
            txt = sp.verbatim_quote
            m_from = re.search(r"From\s*([A-Za-z0-9 .,&_-]{3,45}?)(?:\s*<|\s+Date|\s+Sent|$)", txt)
            if m_from:
                cand_buyer = m_from.group(1).strip(" -:")
                if not any(m in cand_buyer.lower() for m in self._offer_markers):
                    buyer_name = cand_buyer
            m_rfq = re.search(r"\b(?:RFQ|GeM-Bidding|Tender\s*No|EMQ)[_:\s-]*([A-Za-z0-9/_-]{4,30})", txt, re.I)
            if m_rfq:
                enquiry_ref = m_rfq.group(0).strip()
            m_date = re.search(r"\b(\d{1,2}[-./][A-Za-z]{3}[-./]\d{2,4}|\d{2}[./-]\d{2}[./-]\d{2,4})\b", txt)
            if m_date:
                enquiry_date = m_date.group(1)

        return (buyer_name, enquiry_ref, enquiry_date)

    @staticmethod
    def _rev_num(rev_str: str) -> int:
        return int(rev_str[1:]) if rev_str.startswith("R") and rev_str[1:].isdigit() else 0

    def ingest_case_packet(
        self,
        canonical_case_id: str,
        pinned_cartridge_sha256: str,
        file_paths: tuple[str, ...],
    ) -> EnquiryIntakeAggregate:
        norm_case_id, rev_from_case = self._airlock.normalize_case_id(canonical_case_id)
        resolved_paths = file_paths or ()
        admitted, quarantined = self._airlock.classify_and_airlock_files(norm_case_id, resolved_paths)
        if self._dedup_by_sha256 and len(admitted) > 1:
            seen_hashes: set[str] = set()
            unique_admitted: list[PacketArtifactClassification] = []
            for art in admitted:
                if art.doc_sha256 in seen_hashes:
                    continue
                seen_hashes.add(art.doc_sha256)
                unique_admitted.append(art)
            admitted = tuple(unique_admitted)

        case_rev_num = self._rev_num(rev_from_case)
        within_horizon = [
            art
            for art in admitted
            if self._rev_num(self._airlock.normalize_case_id(art.original_filename)[1]) <= case_rev_num
        ]
        if within_horizon:
            admitted = tuple(within_horizon)

        max_t2_rev_num = max(
            (
                self._rev_num(self._airlock.normalize_case_id(art.original_filename)[1])
                for art in admitted
                if art.authority_stratum == "T2"
            ),
            default=0,
        )
        if max_t2_rev_num > 0:
            admitted = tuple(
                replace(art, authority_stratum="T3_REF")
                if (
                    art.authority_stratum == "T2"
                    and 0 < self._rev_num(self._airlock.normalize_case_id(art.original_filename)[1]) < max_t2_rev_num
                )
                else art
                for art in admitted
            )

        active_rev = rev_from_case
        for art in admitted:
            _, file_rev = self._airlock.normalize_case_id(art.original_filename)
            if self._rev_num(file_rev) > self._rev_num(active_rev):
                active_rev = file_rev

        name_to_path: dict[str, str] = {}
        for p in resolved_paths:
            bn = os.path.basename(p.replace("\\", "/"))
            if bn not in name_to_path:
                name_to_path[bn] = p

        raw_spans: list[SourceSpanAnchor] = []
        security_notes: list[str] = []

        for art in admitted:
            fname_span = self._build_filename_subject_span(art)
            if fname_span is not None:
                raw_spans.append(fname_span)

            fpath = name_to_path.get(art.original_filename, art.original_filename)
            p_obj = Path(fpath)
            if p_obj.is_file():
                raw_bytes = p_obj.read_bytes()
            else:
                try:
                    raw_bytes = self._vault.resolve_claim_check_bytes(art.claim_check_blob_uri)
                except Exception as vault_exc:
                    _LOGGER.warning(
                        "Claim-check byte resolution failed for %s (%s): %s",
                        art.original_filename,
                        art.claim_check_blob_uri,
                        vault_exc,
                    )
                    security_notes.append(f"VAULT_READ_FAILED::{art.original_filename}::{type(vault_exc).__name__}")
                    raw_bytes = b""

            lower = art.original_filename.lower()
            if lower.endswith(".csv"):
                art_spans, notes = self._extract_csv_spans(art, raw_bytes)
            elif lower.endswith((".xlsx", ".xls")):
                art_spans, notes = self._extract_xlsx_spans(art, raw_bytes)
            elif lower.endswith((".docx", ".doc")):
                art_spans, notes = self._extract_docx_or_doc_spans(art, raw_bytes)
            elif lower.endswith((".msg", ".eml", ".txt")):
                art_spans, notes = self._extract_msg_or_text_spans(art, raw_bytes)
            elif lower.endswith((".jpeg", ".jpg", ".png", ".bmp", ".webp", ".tif", ".tiff")):
                drg_spans = self.extract_drawing_spans(art.artifact_id, fpath, art.doc_sha256)
                art_spans = [replace(sp, authority_stratum=art.authority_stratum or "T3") for sp in drg_spans]
                notes = []
            else:
                art_spans, notes = self._extract_pdf_artifact_spans(art, fpath, raw_bytes)

            raw_spans.extend(art_spans)
            security_notes.extend(notes)

        resolved_spans, precedence_notes = IntraPacketPrecedenceResolver.resolve_precedence(
            raw_spans,
            competitor_re=self._competitor_re,
            topic_rules=self._topic_rules,
            non_value_re=self._t2_non_val_re,
            model_protected_re=self._t3_model_prot_re,
        )
        security_notes.extend(precedence_notes)

        buyer_name, enquiry_ref, enquiry_date = self._infer_buyer_metadata(resolved_spans, norm_case_id)
        eval_partition = EvalSplitPartition.LIVE_PRODUCTION

        return EnquiryIntakeAggregate(
            canonical_case_id=norm_case_id,
            tenant_id=self._tenant_id,
            pinned_cartridge_sha256=pinned_cartridge_sha256,
            eval_partition=eval_partition,
            active_revision_label=active_rev,
            v_intake=1,
            admitted_artifacts=admitted,
            quarantined_artifacts=quarantined,
            active_spans=resolved_spans,
            buyer_name=buyer_name,
            enquiry_reference=enquiry_ref,
            enquiry_date_str=enquiry_date,
            security_quarantine_notes=tuple(security_notes),
        )


def _split_sanitized_blob_uri(uri: str, *, default_container: str) -> tuple[str, str]:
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


def _enforce_v_intake_p15_allowlist(
    *,
    disposition: AirlockDisposition,
    post_ocr_state: PostOcrVerificationState,
    blob_uri: str,
    context_label: str,
) -> None:
    """Conjunctive P-15 4-Set v_intake admission fence raising `Wall1QuarantineBypassError` before OCR/parsing."""
    if disposition not in V_INTAKE_ALLOWED_DISPOSITIONS:
        raise Wall1QuarantineBypassError(
            f"WALL1_P15_DISPOSITION_BLOCKED ({context_label}): disposition={disposition.value!r} not in 4-set v_intake allowlist."
        )
    if post_ocr_state not in V_INTAKE_ALLOWED_POST_OCR_STATES:
        raise Wall1QuarantineBypassError(
            f"WALL1_P15_POST_OCR_STATE_BLOCKED ({context_label}): post_ocr_state={post_ocr_state.value!r} must be NOT_REQUIRED or VERIFIED_ADMITTED."
        )
    if disposition is AirlockDisposition.CHIRAL_TURNAROUND_SCHEDULE and "/chiral_redacted/" not in blob_uri:
        raise Wall1QuarantineBypassError(
            f"WALL1_P15_CHIRAL_UNREDACTED_URI_BLOCKED ({context_label}): CHIRAL_TURNAROUND_SCHEDULE must read strictly from redacted_projection_blob_uri."
        )


class MultimodalBuyerPacketExtractorAdapter(BuyerPacketExtractionPort, DocumentExtractionWorkerPort):
    """Single-mode production Demand extractor reusing Supply 300-DPI sandbox, OCR, and `coord_normalizer` (`Q-DS-02`).

    Enforces:
    - Conjunctive `P-15` 4-Set `v_intake` allowlist (`Wall1QuarantineBypassError` BEFORE blob read, sandbox, or OCR).
    - Zero parallel optical stacks (`SandboxedMediaParserPort` + `CatalogCoordinateExtractorPort` + `coord_normalizer`).
    - Strict Cache-Erase Equivalence (`f(x) == (clear_cache(); f(x))`).
    - Read-only `DocumentExtractionWorkerPort` (`0` DB commit handles).
    """

    def __init__(
        self,
        *,
        blob_vault: CatalogBlobVaultPort,
        sandbox_parser: SandboxedMediaParserPort,
        coord_extractor: CatalogCoordinateExtractorPort,
        default_container: str = "demand-rfq-sanitized",
        optical_policy: OpticalMetrologyPolicyProfile | None = None,
    ) -> None:
        if blob_vault is None:
            raise ValueError("EXTRACTOR_BLOB_VAULT_REQUIRED: bound CatalogBlobVaultPort is required.")
        if sandbox_parser is None:
            raise ValueError("EXTRACTOR_SANDBOX_PARSER_REQUIRED: bound SandboxedMediaParserPort is required.")
        if coord_extractor is None:
            raise ValueError("EXTRACTOR_COORD_EXTRACTOR_REQUIRED: bound CatalogCoordinateExtractorPort is required.")
        self._blob_vault = blob_vault
        self._sandbox_parser = sandbox_parser
        self._coord_extractor = coord_extractor
        self._default_container = default_container
        self._optical_policy = optical_policy
        self._ephemeral_layout_memo: dict[tuple[UUID, str, str, int], ExtractedArtifactLayout] = {}

    def clear_cache(self) -> None:
        """Clears ephemeral in-process memo to prove Cache-Erase Equivalence (`f(x) == (clear_cache(); f(x))`)."""
        self._ephemeral_layout_memo.clear()

    async def extract_artifact_layout_async(
        self,
        *,
        tenant_id: TenantId,
        artifact_ref: PacketArtifactRef,
        sanitized_blob_uri: str,
        ocr_page_budget: int,
    ) -> ExtractedArtifactLayout:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_EXTRACTION")
        if not isinstance(ocr_page_budget, int) or isinstance(ocr_page_budget, bool) or ocr_page_budget < 0:
            raise ValueError("ocr_page_budget must be strict non-negative int")

        # Strict P-15 Conjunctive Allowlist BEFORE touching blob bytes, sandbox, or OCR!
        _enforce_v_intake_p15_allowlist(
            disposition=artifact_ref.airlock_disposition,
            post_ocr_state=artifact_ref.post_ocr_state,
            blob_uri=sanitized_blob_uri,
            context_label="BuyerPacketExtractionPort",
        )

        memo_key = (tenant_id.value, artifact_ref.doc_sha256, sanitized_blob_uri, ocr_page_budget)
        cached = self._ephemeral_layout_memo.get(memo_key)
        if cached is not None:
            return cached

        container_name, blob_name = _split_sanitized_blob_uri(
            sanitized_blob_uri,
            default_container=self._default_container,
        )
        raw_bytes = await self._blob_vault.get_claim_check_bytes(
            container_name=container_name,
            blob_name=blob_name,
            tenant_id=tenant_id.value,
        )

        pol = (
            self._optical_policy
            if self._optical_policy is not None
            else await asyncio.to_thread(load_cartridge_optical_policy)
        )
        effective_budget = min(ocr_page_budget, pol.demand_auto_raster_page_cap)
        fname_lower = artifact_ref.original_filename.lower()
        is_pdf = fname_lower.endswith(".pdf") or raw_bytes.startswith(b"%PDF")

        citations: list[SpatialEvidenceCitation] = []
        markdown_lines: list[str] = []
        page_count = 1
        ocr_pages_billed = 0
        min_conf_bps = 10_000

        if is_pdf:
            env_out = await self._sandbox_parser.inspect_or_unlock_pdf_isolated(pdf_bytes=raw_bytes)
            if not env_out.ok or env_out.envelope is None:
                raise RuntimeError(f"PDF_SANDBOX_ENVELOPE_FAILED:{env_out.diagnostic_code}")
            eff_pdf = env_out.unlocked_pdf_bytes if env_out.unlocked_pdf_bytes is not None else raw_bytes
            page_count = max(1, env_out.envelope.page_count)
            subbatch = max(1, pol.subbatch_pages_count)

            for start_p in range(1, page_count + 1, subbatch):
                end_p = min(page_count, start_p + subbatch - 1)
                batch_indices = tuple(range(start_p, end_p + 1))
                render_out = await self._sandbox_parser.render_pdf_units_isolated(
                    pdf_bytes=eff_pdf,
                    unit_indices=batch_indices,
                )
                if not render_out.ok:
                    raise RuntimeError(f"PDF_SANDBOX_RENDER_FAILED:{render_out.diagnostic_code}")

                optical_units = []
                for unit in render_out.rendered_units:
                    needs_optical = (
                        unit.text_layer_corrupt
                        or unit.has_invisible_tr3_ghost
                        or (not unit.native_spans and not unit.annotation_witnesses)
                    )
                    if needs_optical and (ocr_pages_billed + len(optical_units)) < effective_budget:
                        optical_units.append(unit)
                    else:
                        for nsp in unit.native_spans:
                            if not nsp.text.strip():
                                continue
                            markdown_lines.append(nsp.text.strip())
                            citations.append(
                                SpatialEvidenceCitation(
                                    source_kind=EvidenceSourceKind.BUYER_ARTIFACT,
                                    document_id=str(artifact_ref.artifact_id),
                                    document_label=artifact_ref.original_filename,
                                    authority_tier=AuthorityTier.T3A_PROJECT_SPEC_BOQ_GAD,
                                    page_number=unit.unit_index,
                                    bbox_bps=nsp.bbox_bps,
                                    verbatim_excerpt=nsp.text.strip()[:400],
                                    calibrated_conf_bps=9_900,
                                )
                            )
                            min_conf_bps = min(min_conf_bps, 9_900)
                        for aw in unit.annotation_witnesses:
                            if not aw.quad_bboxes_bps:
                                continue
                            excerpt = aw.contents_text.strip() or f"[{aw.subtype}] {aw.subject_label}".strip()
                            if not excerpt:
                                continue
                            markdown_lines.append(excerpt)
                            citations.append(
                                SpatialEvidenceCitation(
                                    source_kind=EvidenceSourceKind.BUYER_ARTIFACT,
                                    document_id=str(artifact_ref.artifact_id),
                                    document_label=artifact_ref.original_filename,
                                    authority_tier=AuthorityTier.T2_LINE_DATASHEET_OR_EMAIL,
                                    page_number=unit.unit_index,
                                    bbox_bps=aw.quad_bboxes_bps[0],
                                    verbatim_excerpt=excerpt[:400],
                                    calibrated_conf_bps=9_800,
                                )
                            )
                            min_conf_bps = min(min_conf_bps, 9_800)

                if optical_units:
                    ocr_payloads = await self._coord_extractor.extract_uncached_batch(
                        fontless_raster_pdf_bytes=render_out.fontless_raster_pdf_bytes,
                        units=optical_units,
                    )
                    unit_by_idx = {u.unit_index: u for u in optical_units}
                    for payload in ocr_payloads:
                        ocr_pages_billed += 1
                        u_obj = unit_by_idx.get(payload.unit_index)
                        if u_obj is None:
                            continue
                        anchors, _inline, _zst, _dig, page_conf, _ang, _wms = normalize_page_analyze_result(
                            raw_vendor_json_zst=payload.raw_vendor_json_zst,
                            unit_index=u_obj.unit_index,
                            unit_sha256=u_obj.unit_sha256,
                            artifact_id_seed=str(artifact_ref.artifact_id),
                            effective_dpi=u_obj.effective_dpi,
                            text_layer_corrupt=u_obj.text_layer_corrupt,
                            native_spans=u_obj.native_spans,
                            vector_grid_hints=u_obj.vector_grid_hints,
                            policy=pol,
                        )
                        min_conf_bps = min(min_conf_bps, page_conf)
                        for anc in anchors:
                            txt_preview = anc.markdown_preview.strip()
                            if not txt_preview:
                                continue
                            markdown_lines.append(txt_preview)
                            citations.append(
                                SpatialEvidenceCitation(
                                    source_kind=EvidenceSourceKind.BUYER_ARTIFACT,
                                    document_id=str(artifact_ref.artifact_id),
                                    document_label=artifact_ref.original_filename,
                                    authority_tier=AuthorityTier.T3A_PROJECT_SPEC_BOQ_GAD,
                                    page_number=u_obj.unit_index,
                                    bbox_bps=anc.bbox_bps,
                                    verbatim_excerpt=txt_preview[:400],
                                    calibrated_conf_bps=anc.optical_conf_bps,
                                )
                            )
                            min_conf_bps = min(min_conf_bps, anc.optical_conf_bps)
        else:
            struct_out = await self._sandbox_parser.parse_structured_document_isolated(
                raw_bytes=raw_bytes,
                filename_hint=artifact_ref.original_filename,
            )
            if not struct_out.ok:
                raise RuntimeError(f"STRUCTURED_SANDBOX_PARSE_FAILED:{struct_out.diagnostic_code}")
            for frag in struct_out.fragments:
                txt = frag.normalized_text.strip()
                if not txt:
                    continue
                markdown_lines.append(txt)
                citations.append(
                    SpatialEvidenceCitation(
                        source_kind=EvidenceSourceKind.BUYER_ARTIFACT,
                        document_id=str(artifact_ref.artifact_id),
                        document_label=artifact_ref.original_filename,
                        authority_tier=AuthorityTier.T3A_PROJECT_SPEC_BOQ_GAD,
                        page_number=1,
                        bbox_bps=frag.bbox_bps or PAGE_ANCHOR_ONLY_BBOX_BPS,
                        verbatim_excerpt=txt[:400],
                        calibrated_conf_bps=frag.confidence_bps,
                    )
                )
                min_conf_bps = min(min_conf_bps, frag.confidence_bps)

        extracted_md = "\n".join(markdown_lines)
        digest_payload = json.dumps(
            {
                "artifact_id": str(artifact_ref.artifact_id),
                "doc_sha256": artifact_ref.doc_sha256,
                "page_count": page_count,
                "ocr_pages_billed": ocr_pages_billed,
                "min_optical_conf_bps": min_conf_bps,
                "extracted_markdown": extracted_md,
                "citations": [
                    (
                        c.page_number,
                        c.bbox_bps.x0_bps,
                        c.bbox_bps.y0_bps,
                        c.bbox_bps.x1_bps,
                        c.bbox_bps.y1_bps,
                        c.bbox_bps.poly8_bps,
                        c.verbatim_excerpt,
                        c.calibrated_conf_bps,
                    )
                    for c in citations
                ],
            },
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        cache_erase_digest = hashlib.sha256(digest_payload).hexdigest()

        layout = ExtractedArtifactLayout(
            artifact_id=artifact_ref.artifact_id,
            doc_sha256=artifact_ref.doc_sha256,
            page_count=page_count,
            ocr_pages_billed=ocr_pages_billed,
            cache_hit_pages=0,
            min_optical_conf_bps=min_conf_bps,
            extracted_markdown=extracted_md,
            citations=tuple(citations),
            provider_fingerprint=self._coord_extractor.engine_fingerprint,
            cache_erase_digest_sha256=cache_erase_digest,
        )
        self._ephemeral_layout_memo[memo_key] = layout
        return layout

    async def extract_document_fragments(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        artifacts: tuple[PacketArtifactClassification, ...],
    ) -> tuple[ExtractedArtifactFragment, ...]:
        """Read-only `DocumentExtractionWorkerPort` enforcing strict conjunctive P-15 4-Set allowlist (`0` DB writes)."""
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_DOCUMENT_EXTRACTION")

        # Validate ALL artifacts fail-closed BEFORE any blob I/O or OCR call!
        for art in artifacts:
            _enforce_v_intake_p15_allowlist(
                disposition=art.disposition,
                post_ocr_state=art.post_ocr_state,
                blob_uri=art.claim_check_blob_uri,
                context_label="DocumentExtractionWorkerPort",
            )

        out_fragments: list[ExtractedArtifactFragment] = []
        tid_vo = TenantId(tenant_id)
        for art in artifacts:
            art_uuid = (
                UUID(art.artifact_id)
                if len(art.artifact_id) == 36
                else UUID(bytes=hashlib.sha256(art.artifact_id.encode("utf-8")).digest()[:16])
            )
            ref = PacketArtifactRef(
                artifact_id=art_uuid,
                quote_case_uuid=quote_case_uuid,
                revision_label="R0",
                original_filename=art.original_filename,
                media_type="application/pdf" if art.original_filename.lower().endswith(".pdf") else "application/octet-stream",
                doc_sha256=art.doc_sha256,
                airlock_disposition=art.disposition,
                post_ocr_state=art.post_ocr_state,
                sanitized_blob_uri=art.claim_check_blob_uri,
            )
            layout = await self.extract_artifact_layout_async(
                tenant_id=tid_vo,
                artifact_ref=ref,
                sanitized_blob_uri=art.claim_check_blob_uri,
                ocr_page_budget=25,
            )
            for idx, cit in enumerate(layout.citations, start=1):
                mod_kind = (
                    "PDF_ANNOTATION_OR_PUA"
                    if cit.authority_tier is AuthorityTier.T2_LINE_DATASHEET_OR_EMAIL
                    else "DOCUMENT_TEXT_OR_TABLE"
                )
                out_fragments.append(
                    ExtractedArtifactFragment(
                        fragment_id=f"frag-{art.doc_sha256[:12]}-{cit.page_number:03d}-{idx:05d}",
                        source_doc_sha256=art.doc_sha256,
                        relative_path=art.original_filename,
                        page_num=cit.page_number,
                        lexo_rank=f"{cit.page_number:04d}.{idx:06d}",
                        modality_kind=mod_kind,
                        verbatim_text=cit.verbatim_excerpt,
                        bbox=cit.bbox_bps,
                        optical_conf_bps=cit.calibrated_conf_bps,
                    )
                )
        return tuple(out_fragments)
