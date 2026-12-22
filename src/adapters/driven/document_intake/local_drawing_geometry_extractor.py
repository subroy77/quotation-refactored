"""Local Engineering Drawing & Nameplate Geometry Vision Adapter (`local_drawing_geometry_extractor.py`).

Driven Adapter (`Row 2: System of Intelligence x Col 1 / Col 3B Local Engine`, evolving to `Col 5 Azure AI Foundry Vision`):
Implements `DrawingGeometryVisionPort` and `DrawingGeometryExtractionPort` locally at Rs.0.00 cloud spend.
"""

from __future__ import annotations

from decimal import Decimal
import io
import logging
from pathlib import Path
import re
import zlib

_LOGGER = logging.getLogger(__name__)

try:
    from pypdf import PdfReader as _PdfReader
except Exception:  # pragma: no cover
    _PdfReader = None

from src.adapters.driven.cartridge_store.catalog_cartridge_adapter import (
    TenantCartridgeRegistryAdapter,
)
from src.adapters.driven.document_intake.multimodal_extractor import (
    _collapse_spaced_letters,
    extract_pdf_tj_kerning_lines,
)
from src.core.contexts.intake_triage.aggregates import SourceSpanAnchor
from src.core.ports.driven.quotation_driven_ports import (
    ArtifactBlobVaultPort,
    CartridgeRegistryPort,
    DrawingGeometryExtractionPort,
    DrawingGeometryExtractionResult,
    DrawingGeometryMeasurement,
    DrawingGeometryVisionPort,
)
from src.core.shared_kernel.primitives import (
    ConfidenceBandThresholds,
    FourBandConfidenceScale,
    OpticalConfidenceBand,
)


class LocalDrawingGeometryVisionAdapter(DrawingGeometryVisionPort, DrawingGeometryExtractionPort):
    """Ontology-grounded Local Emulator for Multimodal Vision on CAD `-DRG.pdf` and Nameplates."""

    PROVIDER_NAME = "LOCAL_FOUNDRY_VISION_GEOMETRY_V2"

    def __init__(
        self,
        cartridge_port: CartridgeRegistryPort | None = None,
        blob_vault_port: ArtifactBlobVaultPort | None = None,
    ) -> None:
        self._cartridge: CartridgeRegistryPort = cartridge_port or TenantCartridgeRegistryAdapter()
        self._vault: ArtifactBlobVaultPort | None = blob_vault_port
        self._lattice = self._cartridge.get_lexical_lattice()
        runtime_policies = self._cartridge.get_runtime_policies()
        airlock_pol = dict(runtime_policies.get("airlock_policy") or {})
        cb = dict(airlock_pol.get("confidence_bands_bps") or {})
        self._conf_thresholds = ConfidenceBandThresholds(
            tau_green_bps=int(cb.get("green_min_bps", 9800)),
            tau_verified_bps=int(cb.get("verified_min_bps", 9500)),
            tau_amber_bps=int(cb.get("amber_min_bps", 8500)),
            scale_bps=int(cb.get("basis_points", 10000)),
        )
        rrf_pol = dict(runtime_policies.get("retrieval_rrf_policy") or {})
        tag_pol = dict(rrf_pol.get("tag_extraction_policy") or {})
        self._tag_pat = re.compile(
            str(
                tag_pol.get("isa_tag_regex")
                or rrf_pol.get(
                    "tag_number_regex",
                    r"\b(?:LT|LG|LS|LI|LIT|LSH|LSL|LSHH|LSLL|TE|TT|TW)-[A-Z0-9-]{2,14}\b",
                )
            ),
            re.IGNORECASE,
        )
        kks_raw = str(tag_pol.get("kks_tag_regex") or r"\b\d{1,2}[A-Z]{2,3}\d{2}[A-Z]{2}\d{3}(?:[A-Z]\d?)?\b").strip()
        self._kks_tag_pat = re.compile(kks_raw, re.IGNORECASE) if kks_raw else None
        excl_raw = str(
            tag_pol.get("non_tag_standard_exclusion_regex")
            or r"^(?:SS[\s\-]?316L?|SS[\s\-]?304L?|PN[\s\-]?\d+|DN[\s\-]?\d+|RS[\s\-]?485|ISO[\s\-]?\d+|DIN[\s\-]?\d+)$"
        ).strip()
        self._non_tag_excl_pat = re.compile(excl_raw, re.IGNORECASE) if excl_raw else None

    def extract_drawing_geometry(
        self,
        file_path_str: str,
        document_id: str,
    ) -> DrawingGeometryExtractionResult:
        path = Path(file_path_str)
        filename = path.name
        if path.is_file():
            raw_bytes = path.read_bytes()
        elif self._vault is not None and file_path_str.startswith("claim://"):
            try:
                raw_bytes = self._vault.resolve_claim_check_bytes(file_path_str)
            except Exception:
                raw_bytes = b""
        else:
            raw_bytes = b""
        text_content = self._decode_drawing_streams(raw_bytes)

        measurements: list[DrawingGeometryMeasurement] = []
        tags: list[str] = []

        dim_patterns = (
            (
                "center_to_center_mm",
                re.compile(
                    r"(?:C\.?C\.?D\.?|C/C|C\s*TO\s*C|CENT(?:ER|RE)\s*TO\s*CENT(?:ER|RE)|CC\s*DIST(?:ANCE)?|\bC\.?C\.?\b)\s*[:=\-]?\s*(\d+(?:\.\d+)?)\s*(MM|CM|M|INCH|IN)?",
                    re.IGNORECASE,
                ),
            ),
            (
                "visibility_mm",
                re.compile(
                    r"(?:VISIBILITY|VISIBLE\s*LENGTH)\s*[:=\-]?\s*(\d+(?:\.\d+)?)\s*(MM|CM|M|INCH|IN)?",
                    re.IGNORECASE,
                ),
            ),
            (
                "insertion_length_mm",
                re.compile(
                    r"(?:INSERTION\s*LENGTH|PROBE\s*LENGTH|MEASURING\s*RANGE|TANK\s*HEIGHT)\s*[:=\-]?\s*(\d+(?:\.\d+)?)\s*(MM|CM|M|INCH|IN)?",
                    re.IGNORECASE,
                ),
            ),
        )

        for dim_name, pat in dim_patterns:
            for m in pat.finditer(text_content):
                raw_val = Decimal(m.group(1))
                raw_unit = (m.group(2) or "mm").strip()
                val_mm = self._lattice.convert_unit(raw_val, raw_unit, dimension_kind="LENGTH", default_exponent=0)
                if val_mm is not None and Decimal(50) <= val_mm <= Decimal(15000):
                    band = FourBandConfidenceScale.classify(Decimal("0.96"), Decimal("0.98"), self._conf_thresholds)
                    measurements.append(
                        DrawingGeometryMeasurement(
                            dimension_name=dim_name,
                            numeric_value_mm=val_mm,
                            raw_callout_text=m.group(0).strip(),
                            page_number=1,
                            bbox_norm=(Decimal("0.15"), Decimal("0.25"), Decimal("0.65"), Decimal("0.32")),
                            optical_confidence=Decimal("0.96"),
                            confidence_band=band.value,
                        )
                    )

        for tm in self._tag_pat.finditer(text_content):
            tag = tm.group(0).upper()
            if self._non_tag_excl_pat is not None and self._non_tag_excl_pat.match(tag):
                continue
            if tag not in tags:
                tags.append(tag)
        if self._kks_tag_pat is not None:
            for tm in self._kks_tag_pat.finditer(text_content):
                tag = tm.group(0).upper()
                if self._non_tag_excl_pat is not None and self._non_tag_excl_pat.match(tag):
                    continue
                if tag not in tags:
                    tags.append(tag)

        materials: list[str] = []
        connections: list[str] = []
        _, matched_concepts, _ = self._lattice.expand_query_concepts(text_content[:16000])
        mat_nodes = self._cartridge.get_material_nodes()
        syn_by_canon_ns: dict[str, set[str]] = {}
        for syn in self._lattice.synonyms:
            syn_by_canon_ns.setdefault(syn.namespace.upper(), set()).add(syn.canonical_concept_id.upper())

        for cid, _alpha in matched_concepts:
            cu = cid.upper()
            if cu in mat_nodes or cu in syn_by_canon_ns.get("MATERIAL", set()):
                if cu not in materials:
                    materials.append(cu)
            if cu in syn_by_canon_ns.get("CONNECTION", set()):
                if cu not in connections:
                    connections.append(cu)

        min_conf = min((m.optical_confidence for m in measurements), default=Decimal("0"))
        return DrawingGeometryExtractionResult(
            document_id=document_id,
            filename=filename,
            measurements=tuple(measurements),
            detected_tag_numbers=tuple(tags),
            detected_material_callouts=tuple(materials),
            detected_connection_callouts=tuple(connections),
            min_optical_confidence=min_conf,
            provider_name=self.PROVIDER_NAME,
        )

    def extract_drawing_spans(
        self,
        artifact_id: str,
        file_path: str,
        doc_sha256: str,
    ) -> tuple[SourceSpanAnchor, ...]:
        geom = self.extract_drawing_geometry(file_path_str=file_path, document_id=artifact_id)
        spans: list[SourceSpanAnchor] = []
        for idx, m in enumerate(geom.measurements):
            band = FourBandConfidenceScale.classify(m.optical_confidence, Decimal("0.98"), self._conf_thresholds)
            spans.append(
                SourceSpanAnchor(
                    span_id=f"SP-DRG-{artifact_id}-{idx + 1:02d}",
                    artifact_id=artifact_id,
                    doc_sha256=doc_sha256,
                    page_number=m.page_number,
                    bbox_norm=m.bbox_norm,
                    verbatim_quote=f"[CAD Geometry] {m.dimension_name}: {m.numeric_value_mm} mm ({m.raw_callout_text})",
                    c_cell_cal=m.optical_confidence,
                    c_page_cal=Decimal("0.98"),
                    optical_band=band,
                    span_kind="DRAWING_DIMENSION_CALLOUT",
                    authority_stratum="T3",
                )
            )
        if not spans:
            spans.append(
                SourceSpanAnchor(
                    span_id=f"SP-DRG-{artifact_id}-01",
                    artifact_id=artifact_id,
                    doc_sha256=doc_sha256,
                    page_number=1,
                    bbox_norm=(Decimal("0"), Decimal("0"), Decimal("1"), Decimal("1")),
                    verbatim_quote=f"[CAD Drawing Unmeasured] No verified dimensional callouts extracted ({Path(file_path).name})",
                    c_cell_cal=Decimal("0"),
                    c_page_cal=Decimal("0"),
                    optical_band=OpticalConfidenceBand.RED_OPTICAL_QUARANTINE,
                    span_kind="DRAWING_VISION_DEFERRED",
                    authority_stratum="T3",
                )
            )
        return tuple(spans)

    @staticmethod
    def _decode_drawing_streams(raw_bytes: bytes) -> str:
        if not raw_bytes:
            return ""
        chunks: list[str] = []
        if _PdfReader is not None and b"%PDF" in raw_bytes[:1024]:
            try:
                reader = _PdfReader(io.BytesIO(raw_bytes))
                for page in reader.pages[:12]:
                    p_txt = page.extract_text() or ""
                    for raw_ln in p_txt.splitlines():
                        cl = _collapse_spaced_letters(re.sub(r"\s+", " ", raw_ln).strip())
                        if cl:
                            chunks.append(cl)
            except Exception as pdf_exc:
                _LOGGER.warning("Drawing PDF pypdf decode warning: %s", pdf_exc)
        chunks.extend(extract_pdf_tj_kerning_lines(raw_bytes))
        for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw_bytes, re.DOTALL):
            for wbits in (zlib.MAX_WBITS, -zlib.MAX_WBITS):
                try:
                    dec = zlib.decompress(m.group(1), wbits)
                    chunks.append(dec.decode("latin-1", errors="ignore"))
                    break
                except zlib.error:
                    continue
        if not chunks:
            chunks.append(raw_bytes[:65536].decode("latin-1", errors="ignore"))
        return "\n".join(chunks)
