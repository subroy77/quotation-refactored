"""Day-1 `TIER_2_BUILT_IN_CANONICAL_PACK`, Downloadable Starter Templates & `30`-Tag Sample Builder (`Q-SS-11` / `CA-08`).

Coordinates (`RULE-03`):
- [Row 1: System of Record (Built-In Fallback) + Row 3: System of State & Flow x Col 1: Pure In-Process Cartridge-Driven Builder]
- Is It a Sidecar?: NO (`0` local template files needed on Day 1; reads active tenant policy
  from `cartridges/<slug>/runtime_policies.json` + authentic `logo-full.png`).
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
from typing import Any
from uuid import UUID, uuid5

import docx
from docx.shared import Inches, Pt
import openpyxl

from src.adapters.driven.cartridge_store.catalog_cartridge_adapter import (
    discover_active_cartridge_dir,
)
from src.adapters.driven.proposal_renderer.openxml_template_sanitizer import (
    OpenXmlTemplateSanitizerGate,
)
from src.adapters.driven.proposal_renderer.weasyprint_pdf_renderer import (
    build_default_isa20_paged_html_template,
)
from src.core.contexts.commercial_pricing.aggregates import CommercialPricingAggregate
from src.core.contexts.commercial_terms_risk.aggregates import CommercialTermsRiskAggregate
from src.core.contexts.intake_triage.aggregates import EnquiryIntakeAggregate
from src.core.contexts.proposal_closure.aggregates import (
    ProposalArtifactAggregate,
    WholeQuoteAggregateState,
)
from src.core.contexts.proposal_closure.output_template_contracts import (
    CANONICAL_CHANNEL_BINDING_CODE_RE,
    CorporateTemplateAssetDescriptor,
    CorporateTemplatePackManifest,
    EXPECTED_MEDIA_TYPE_BY_SLOT,
    MandatorySafetyAnchorSlot,
    MarketProfileScope,
    TemplateArtifactSlot,
    TemplateResolutionTier,
    build_flat_worm_template_uri,
    normalize_channel_binding_scope,
)
from src.core.contexts.requirements_compliance.aggregates import RequirementsComplianceAggregate
from src.core.contexts.sourcing_costing.aggregates import VendorSourcingAggregate
from src.core.contexts.technical_engineering.aggregates import TechnicalConfigurationAggregate
from src.core.shared_kernel.primitives import (
    AbsorbingBottomDecimal,
    CompositeVersionVector,
    EvalSplitPartition,
    FrozenQuoteSnapshot,
    RatifiedConditionalHold,
    SlotEpistemicModality,
    TrafficLightAttention,
)
from src.core.systems.catalog_ontology_engine import StructuralSplitAction
from src.core.systems.quotation_lifecycle_engine import LifecycleStage
from src.core.systems.specification_compliance_engine import (
    ComplianceRegime,
    DeonticComplianceVerdict,
    DeonticModality,
    EpistemicSlotValue,
    SchedulePreservingSpecCluster,
    TagScheduleSubRow,
    VerdictState,
)

_CANONICAL_PACK_NS = UUID("8b7d4160-7218-5f13-9f22-ca4071ca1001")


def _load_active_cartridge_policies(cartridge_dir: Path | None = None) -> tuple[Path | None, dict[str, Any], dict[str, Any]]:
    if cartridge_dir is None:
        return (None, {}, {})
    c_dir = discover_active_cartridge_dir(cartridge_dir)
    pol_path = c_dir / "runtime_policies.json"
    pol_data = json.loads(pol_path.read_text(encoding="utf-8")) if pol_path.is_file() else {}
    return (
        c_dir,
        dict(pol_data.get("proposal_exporter_policy") or {}),
        dict(pol_data.get("commercial_v1_policy") or {}),
    )


def build_canonical_starter_docx_bytes(
    *,
    slot_role: TemplateArtifactSlot,
    cartridge_dir: Path | None = None,
) -> bytes:
    """Builds a real, clean, `Check C8` (`6/6` visible anchors) `.docx` starter template with authentic cartridge logo."""
    c_dir, exp_pol, _comm_pol = _load_active_cartridge_policies(cartridge_dir)
    company_title = str(exp_pol.get("company_title", "ENGINEERING QUOTATION"))
    doc_subtitle = str(exp_pol.get("document_subtitle", "TECHNICAL OFFER"))
    form_code = str(exp_pol.get("form_number", "STD-FORM-01"))
    signoff_line = str(exp_pol.get("signoff_line", "Authorized Signatory"))

    doc = docx.Document()
    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(10)

    logo_path = (c_dir / "assets" / "logo-full.png") if c_dir is not None else None
    if logo_path is not None and logo_path.is_file():
        p_logo = doc.add_paragraph()
        p_logo.add_run().add_picture(str(logo_path), width=Inches(2.1))

    if slot_role is TemplateArtifactSlot.STANDARD_QAP_ANNEXURE_DOCX:
        h = doc.add_paragraph()
        h.add_run(f"{company_title} — STANDARD QUALITY ASSURANCE PLAN (QAP) ANNEXURE ({form_code})").bold = True
        doc.add_paragraph("Reference: {{SLOT:QUOTE_REF_AND_REV_HEADER}}")
        doc.add_paragraph("Inspection & Test Protocol: {{SLOT:statutory_cert_citations}}")
        doc.add_paragraph("Scope Notice: {{SLOT:v1_pricing_scope_exclusion_notice}}")
        doc.add_paragraph(signoff_line)
        doc.add_paragraph("Audit Seal: {{SLOT:cartridge_worm_merkle_footer}}")
    else:
        hdr = doc.add_paragraph()
        hdr.add_run(f"{company_title} — {doc_subtitle} ({form_code})").bold = True
        doc.add_paragraph("Quote Reference & Buyer: {{SLOT:QUOTE_REF_AND_REV_HEADER}}")
        doc.add_paragraph("Commercial Valuation Scope (Wall 1): {{SLOT:v1_pricing_scope_exclusion_notice}}")
        doc.add_paragraph("Safety Veto & Amber Warrant Notice: {{SLOT:safety_veto_or_amber_banner}}")
        doc.add_paragraph("Technical Specification & Tag Schedule: {{SLOT:SPEC_CLUSTER_AND_TAG_REPEAT}}")
        doc.add_paragraph("Epistemic 'Specify' & Open-World 'O' Flags: {{SLOT:epistemic_specify_or_o_flags}}")
        doc.add_paragraph("Pinpoint Technical Query (TQ) Schedule: {{SLOT:pinpoint_tq_schedule}}")
        doc.add_paragraph("Statutory Certificates & Compliance Citations: {{SLOT:statutory_cert_citations}}")
        doc.add_paragraph(
            "Remark: We have quoted the above model as per given data and our standard specifications; "
            "please confirm suitability and open TQs prior to placing a Purchase Order."
        )
        doc.add_paragraph(signoff_line)
        footer_p = doc.sections[0].footer.paragraphs[0]
        footer_p.text = f"Form {form_code} | {{{{SLOT:cartridge_worm_merkle_footer}}}}"

    raw_buf = io.BytesIO()
    doc.save(raw_buf)
    sanitizer = OpenXmlTemplateSanitizerGate()
    verdict = sanitizer.sanitize_and_coalesce_template(
        raw_buf.getvalue(),
        filename=f"starter_{slot_role.value.lower()}.docx",
        template_slot_role=slot_role,
    )
    assert verdict.is_safe and verdict.sanitized_bytes is not None, verdict.rejection_reasons
    return verdict.sanitized_bytes


def build_canonical_starter_xlsx_bytes(*, cartridge_dir: Path | None = None) -> bytes:
    """Builds a real `3`-tab starter Excel schedule template (`Master Schedule`, `Open Holds`, `Compliance Matrix`)."""
    _, exp_pol, _ = _load_active_cartridge_policies(cartridge_dir)
    wb = openpyxl.Workbook()
    ws1 = wb.active
    assert ws1 is not None
    ws1.title = str(exp_pol.get("xlsx_sheet1_name", "Master Schedule"))[:31]
    ws1.append(["Quote Ref", "Tag No.", "Model Code", "Service", "Qty", "Dimensions (mm)", "Commercial Scope"])
    ws1.append(
        [
            "{{SLOT:QUOTE_REF_AND_REV_HEADER}}",
            "{{SLOT:SPEC_CLUSTER_AND_TAG_REPEAT}}",
            "{{SLOT:epistemic_specify_or_o_flags}}",
            "Process Service",
            1,
            "Std",
            "{{SLOT:v1_pricing_scope_exclusion_notice}}",
        ]
    )

    ws2 = wb.create_sheet(title=str(exp_pol.get("xlsx_sheet2_name", "Open Hold Checklist"))[:31])
    ws2.append(["Hold / TQ", "Safety & Amber Warrant", "Epistemic Flags"])
    ws2.append(
        [
            "{{SLOT:pinpoint_tq_schedule}}",
            "{{SLOT:safety_veto_or_amber_banner}}",
            "{{SLOT:epistemic_specify_or_o_flags}}",
        ]
    )

    ws3 = wb.create_sheet(title=str(exp_pol.get("xlsx_sheet3_name", "Compliance Matrix"))[:31])
    ws3.append(["Statutory Certificates", "WORM Merkle Footer"])
    ws3.append(["{{SLOT:statutory_cert_citations}}", "{{SLOT:cartridge_worm_merkle_footer}}"])

    raw_buf = io.BytesIO()
    wb.save(raw_buf)
    wb.close()
    sanitizer = OpenXmlTemplateSanitizerGate()
    verdict = sanitizer.sanitize_and_coalesce_template(
        raw_buf.getvalue(),
        filename="starter_master_schedule_and_tq.xlsx",
        template_slot_role=TemplateArtifactSlot.MASTER_SCHEDULE_AND_TQ_XLSX,
    )
    assert verdict.is_safe and verdict.sanitized_bytes is not None, verdict.rejection_reasons
    return verdict.sanitized_bytes


def build_canonical_starter_html_bytes(*, cartridge_dir: Path | None = None) -> bytes:
    """Builds the canonical `ISA20_DATASHEET_PAGED_HTML` starter file passing `Check C8` `6/6`."""
    _, exp_pol, _ = _load_active_cartridge_policies(cartridge_dir)
    raw_html = build_default_isa20_paged_html_template(
        company_title=str(exp_pol.get("company_title", "ENGINEERING QUOTATION")),
        document_subtitle=str(exp_pol.get("document_subtitle", "TECHNICAL OFFER")),
        form_code=str(exp_pol.get("form_number", "STD-FORM-01")),
        pdf_datasheet_header=str(exp_pol.get("pdf_datasheet_header", "ISA-20 INSTRUMENT TECHNICAL DATASHEET")),
    ).encode("utf-8")
    sanitizer = OpenXmlTemplateSanitizerGate()
    verdict = sanitizer.sanitize_and_coalesce_template(
        raw_html,
        filename="starter_isa20_datasheet_paged.html",
        template_slot_role=TemplateArtifactSlot.ISA20_DATASHEET_PAGED_HTML,
    )
    assert verdict.is_safe and verdict.sanitized_bytes is not None, verdict.rejection_reasons
    return verdict.sanitized_bytes


_CACHED_TIER2_PACK_BYTES: dict[tuple[str, str, str, TemplateArtifactSlot], bytes] = {}


def clear_tier2_template_pack_cache() -> None:
    """Clears in-process Tier-2 canonical template pack byte cache (`INV-EP-01` Cache-Erase Equivalence)."""
    _CACHED_TIER2_PACK_BYTES.clear()


def _coerce_canonical_scope_code(
    market_profile_scope: MarketProfileScope | str,
) -> tuple[MarketProfileScope | str, str]:
    raw = (
        market_profile_scope.value
        if isinstance(market_profile_scope, MarketProfileScope)
        else str(market_profile_scope)
    )
    norm = raw.strip().upper()
    if not CANONICAL_CHANNEL_BINDING_CODE_RE.fullmatch(norm):
        raise ValueError(f"INVALID_MARKET_CHANNEL_BINDING_CODE:{market_profile_scope!r}")
    try:
        typed_scope: MarketProfileScope | str = MarketProfileScope(norm)
    except ValueError:
        typed_scope = norm
    lens_code = normalize_channel_binding_scope(norm)
    return typed_scope, lens_code


def get_builtin_canonical_slot_bytes(
    slot_role: TemplateArtifactSlot,
    *,
    cartridge_dir: Path | None = None,
    market_profile_scope: MarketProfileScope | str = MarketProfileScope.ALL_MARKETS,
    band_b_theme_sha256: str = "",
) -> bytes:
    """Returns deterministic cached bytes for any `TIER_2_BUILT_IN_CANONICAL_PACK` slot."""
    c_dir = discover_active_cartridge_dir(cartridge_dir) if cartridge_dir is not None else None
    _typed_scope, lens_code = _coerce_canonical_scope_code(market_profile_scope)
    clean_theme_sha = (band_b_theme_sha256 or "").strip().lower()
    cache_key = (
        str(c_dir.resolve()) if c_dir is not None else "__stratum_alpha__",
        lens_code,
        clean_theme_sha,
        slot_role,
    )
    if cache_key in _CACHED_TIER2_PACK_BYTES:
        return _CACHED_TIER2_PACK_BYTES[cache_key]

    if slot_role in (
        TemplateArtifactSlot.TECH_OFFER_LETTERHEAD_DOCX,
        TemplateArtifactSlot.STANDARD_QAP_ANNEXURE_DOCX,
        TemplateArtifactSlot.DEFERRED_COMMERCIAL_BOQ_DOCX,
    ):
        data = build_canonical_starter_docx_bytes(slot_role=slot_role, cartridge_dir=c_dir)
    elif slot_role is TemplateArtifactSlot.ISA20_DATASHEET_PAGED_HTML:
        data = build_canonical_starter_html_bytes(cartridge_dir=c_dir)
    elif slot_role is TemplateArtifactSlot.MASTER_SCHEDULE_AND_TQ_XLSX:
        data = build_canonical_starter_xlsx_bytes(cartridge_dir=c_dir)
    else:
        raise ValueError(f"Unsupported starter template slot: {slot_role}")

    _CACHED_TIER2_PACK_BYTES[cache_key] = data
    return data


def build_tier2_builtin_canonical_manifest(
    tenant_id: UUID,
    *,
    market_profile_scope: MarketProfileScope | str = MarketProfileScope.ALL_MARKETS,
    band_b_theme_sha256: str = "",
    cartridge_dir: Path | None = None,
) -> CorporateTemplatePackManifest:
    """Constructs the Day-1 `TIER_2_BUILT_IN_CANONICAL_PACK` manifest (`0` external files required, `6/6 Check C8`)."""
    c_dir = discover_active_cartridge_dir(cartridge_dir) if cartridge_dir is not None else None
    typed_scope, _lens_code = _coerce_canonical_scope_code(market_profile_scope)
    sanitizer = OpenXmlTemplateSanitizerGate()
    active_slots: dict[TemplateArtifactSlot, CorporateTemplateAssetDescriptor] = {}
    filename_map: dict[TemplateArtifactSlot, str] = {
        TemplateArtifactSlot.TECH_OFFER_LETTERHEAD_DOCX: "canonical_tech_offer_letterhead.docx",
        TemplateArtifactSlot.ISA20_DATASHEET_PAGED_HTML: "canonical_isa20_datasheet_paged.html",
        TemplateArtifactSlot.STANDARD_QAP_ANNEXURE_DOCX: "canonical_standard_qap_annexure.docx",
        TemplateArtifactSlot.MASTER_SCHEDULE_AND_TQ_XLSX: "canonical_master_schedule_and_tq.xlsx",
    }

    for slot_role, fname in filename_map.items():
        slot_bytes = get_builtin_canonical_slot_bytes(
            slot_role,
            cartridge_dir=c_dir,
            market_profile_scope=typed_scope,
            band_b_theme_sha256=band_b_theme_sha256,
        )
        verdict = sanitizer.sanitize_and_coalesce_template(
            slot_bytes,
            filename=fname,
            template_slot_role=slot_role,
        )
        assert verdict.is_safe and verdict.asset_sha256 is not None
        asset_id = str(uuid5(_CANONICAL_PACK_NS, f"{tenant_id}|{slot_role.value}|{verdict.asset_sha256}"))
        active_slots[slot_role] = CorporateTemplateAssetDescriptor(
            template_asset_id=asset_id,
            template_slot_role=slot_role,
            tier_kind=TemplateResolutionTier.TIER_2_BUILT_IN_CANONICAL_PACK,
            original_filename=fname,
            media_type=EXPECTED_MEDIA_TYPE_BY_SLOT[slot_role],
            asset_sha256=verdict.asset_sha256,
            size_bytes=verdict.size_bytes,
            worm_blob_uri=build_flat_worm_template_uri(verdict.asset_sha256),
            detected_anchor_slots=verdict.detected_anchor_slots,
            coalesced_placeholders=verdict.coalesced_placeholders,
            market_profile_scope=typed_scope,
            uploaded_by_display="Built-In Canonical Pack (Tier 2)",
            created_at_utc="2026-11-23T00:00:00+00:00",
        )

    return CorporateTemplatePackManifest(
        schema_version="template_pack_manifest_v1",
        tenant_id=str(tenant_id),
        market_profile_scope=typed_scope,
        active_slots=active_slots,
    )


def build_multipage_sample_offer_and_isa20_fixture(
    *,
    tag_count: int = 30,
    cartridge_dir: Path | None = None,
) -> tuple[FrozenQuoteSnapshot, WholeQuoteAggregateState, str]:
    """Builds a realistic `30`-tag multi-page Offer & `ISA-20` fixture exercising `°C ± ½ μm Ω` & `0` truncation."""
    _, exp_pol, comm_pol = _load_active_cartridge_policies(cartridge_dir)
    del exp_pol
    ref_no = "SAMPLE-STATIONERY-PREVIEW/NOT-A-QUOTE"
    now_iso = datetime.now(timezone.utc).isoformat()
    safe_tag_count = max(12, min(60, int(tag_count)))

    half_n = safe_tag_count // 2
    mlg_rows = tuple(
        TagScheduleSubRow(
            sub_cluster_id=f"SC-001.{i}",
            lexorank_order=f"{i * 10:04d}",
            tag_number=f"LG-{i:03d}",
            service_description=f"Hydrocarbon Surge Drum #{i} — 180 °C, ±2 mm accuracy, ½\" NPT drain, 25 μm filter, 250 Ω HART",
            quantity=1 if i % 3 else 2,
            continuous_input_dims_mm={"center_to_center_mm": Decimal(str(1200 + (i % 5) * 300))},
            derived_output_dims_mm={"visibility_mm": Decimal(str(1050 + (i % 5) * 300))},
            split_action=StructuralSplitAction.NONE_SINGLE_PIECE,
            split_remark="Single Piece Standard (Statutory Pressure Test Form + Hydrotest 1.5x MAWP)",
        )
        for i in range(1, half_n + 1)
    )
    rfg_rows = tuple(
        TagScheduleSubRow(
            sub_cluster_id=f"SC-002.{i - half_n}",
            lexorank_order=f"{i * 10:04d}",
            tag_number=f"LT-{i:03d}",
            service_description=f"Boiler Steam Drum #{i} — 240 °C saturated steam, ±1.5 mm, ½\" SW vent, thermal shield, Technical Scope Only (Wall 1)",
            quantity=1,
            continuous_input_dims_mm={"center_to_center_mm": Decimal(str(1500 + (i % 4) * 250))},
            derived_output_dims_mm={"visibility_mm": Decimal(str(1350 + (i % 4) * 250))},
            split_action=StructuralSplitAction.NONE_SINGLE_PIECE,
            split_remark="Thermal Protection Shield Mandatory for Steam > 150 °C",
        )
        for i in range(half_n + 1, safe_tag_count + 1)
    )

    c1_hash = hashlib.sha256(b"SAMPLE-CLUSTER-1-PRIMARY-PREMISE").hexdigest()
    c2_hash = hashlib.sha256(b"SAMPLE-CLUSTER-2-SECONDARY-PREMISE").hexdigest()
    cluster_1 = SchedulePreservingSpecCluster(
        cluster_id="SC-001",
        lexorank_block_order="0010",
        item_letter_label="A",
        family_id="SAMPLE-FAM-A",
        family_display_title="Sample Primary Process Instrument (Side Mounted — Class 300 RF)",
        leaflet_enclosure_code="L-SAMPLE-01",
        morphology="FLAT_POSITIONAL",
        selected_model_code="SAMPLE-A-S-300-2NB-1500-EX",
        admissible_cone_codes=("SAMPLE-A-S-300-2NB-1500-EX",),
        resolved_slots=(
            EpistemicSlotValue(
                slot_id="wetted_moc",
                label_in_offer_block="Chamber & Float MOC",
                resolved_code_token="S",
                display_value="SS316L (Seamless Sch 40, ±0.5 mm tolerance)",
                modality=SlotEpistemicModality.EXPLICIT_BUYER_FACT,
                attention=TrafficLightAttention.GREEN,
            ),
            EpistemicSlotValue(
                slot_id="operating_temp_c",
                label_in_offer_block="Max Operating Temp / Pressure",
                resolved_code_token="T180",
                display_value="180 °C @ 18.5 bar(g) (Hydrotest 27.8 bar(g))",
                modality=SlotEpistemicModality.EXPLICIT_BUYER_FACT,
                attention=TrafficLightAttention.GREEN,
            ),
            EpistemicSlotValue(
                slot_id="process_conn",
                label_in_offer_block="Process & Drain Connections",
                resolved_code_token="2NB",
                display_value='2" NB ASME B16.5 300# RF + ½" NPT(F) Drain',
                modality=SlotEpistemicModality.EXPLICIT_BUYER_FACT,
                attention=TrafficLightAttention.GREEN,
            ),
            EpistemicSlotValue(
                slot_id="transmitter_output",
                label_in_offer_block="Transmitter Loop & Surface Finish",
                resolved_code_token="H",
                display_value="4–20 mA + HART (250 Ω load), Ra <= 0.8 μm",
                modality=SlotEpistemicModality.EXPLICIT_BUYER_FACT,
                attention=TrafficLightAttention.GREEN,
            ),
            EpistemicSlotValue(
                slot_id="specific_gravity",
                label_in_offer_block="Minimum Fluid Specific Gravity",
                resolved_code_token="Specify",
                display_value="Specify exact operating SG (assumed 0.72 — confirm before PO)",
                modality=SlotEpistemicModality.UNKNOWN_ABSTAINED_SPECIFY,
                attention=TrafficLightAttention.AMBER_RATIFIED_HOLD,
            ),
        ),
        safety_veto_passed=True,
        requires_engineer_red_hold=False,
        premise_constraint_hash=c1_hash,
        cegar_tombstones=(),
        schedule_rows=mlg_rows,
    )

    cluster_2 = SchedulePreservingSpecCluster(
        cluster_id="SC-002",
        lexorank_block_order="0020",
        item_letter_label="B",
        family_id="SAMPLE-FAM-B",
        family_display_title="Sample High-Pressure Thermal Sight Assembly (Saturated Steam Service)",
        leaflet_enclosure_code="L-SAMPLE-02",
        morphology="FLAT_POSITIONAL",
        selected_model_code="SAMPLE-B-A105-300-SHIELD-O",
        admissible_cone_codes=("SAMPLE-B-A105-300-SHIELD-O",),
        resolved_slots=(
            EpistemicSlotValue(
                slot_id="body_moc",
                label_in_offer_block="Body & Cover Plate MOC",
                resolved_code_token="A105",
                display_value="Forged Carbon Steel ASTM A105 + Thermal Shield",
                modality=SlotEpistemicModality.EXPLICIT_BUYER_FACT,
                attention=TrafficLightAttention.GREEN,
            ),
            EpistemicSlotValue(
                slot_id="steam_temp",
                label_in_offer_block="Saturated Steam Design Rating",
                resolved_code_token="T240",
                display_value="240 °C @ 32 bar(g) (±1.5 mm center-to-center)",
                modality=SlotEpistemicModality.EXPLICIT_BUYER_FACT,
                attention=TrafficLightAttention.GREEN,
            ),
            EpistemicSlotValue(
                slot_id="special_nozzle",
                label_in_offer_block="Custom Nozzle Orientation",
                resolved_code_token="O",
                display_value="O — Custom side-back 45° nozzle per buyer drawing (TQ required)",
                modality=SlotEpistemicModality.REGIME_III_OPEN_WORLD_O,
                attention=TrafficLightAttention.AMBER_RATIFIED_HOLD,
            ),
        ),
        safety_veto_passed=True,
        requires_engineer_red_hold=False,
        premise_constraint_hash=c2_hash,
        cegar_tombstones=(),
        schedule_rows=rfg_rows,
    )

    v_live = CompositeVersionVector(1, 1, 1, 1, 1, 1, 1)
    cart_sha = hashlib.sha256(b"ACTIVE-CARTRIDGE-EPOCH-SAMPLE-MERKLE-ROOT").hexdigest()
    state = WholeQuoteAggregateState(
        canonical_case_id="SAMPLE-PREVIEW",
        lifecycle_stage=LifecycleStage.S8_FROZEN_PROPOSAL_ISSUED,
        v_live=v_live,
        lsn_watermark=1,
        enquiry_intake=EnquiryIntakeAggregate(
            canonical_case_id="SAMPLE-PREVIEW",
            tenant_id="00000000-0000-0000-0000-000000000000",
            pinned_cartridge_sha256=cart_sha,
            eval_partition=EvalSplitPartition.LIVE_PRODUCTION,
            active_revision_label="R0",
            v_intake=1,
            admitted_artifacts=(),
            quarantined_artifacts=(),
            active_spans=(),
            buyer_name="SAMPLE STATIONERY TEST RENDER — NOT A VALID QUOTATION",
            enquiry_reference="SAMPLE-STATIONERY-PROOF",
            enquiry_date_str=now_iso[:10],
        ),
        requirements_compliance=RequirementsComplianceAggregate(
            canonical_case_id="SAMPLE-PREVIEW",
            v_compliance=1,
            v_intake_basis=1,
            verdicts=(
                DeonticComplianceVerdict(
                    verdict_id="V-HAZ-01",
                    clause_domain="STATUTORY_HAZARDOUS_AREA_CERT",
                    deontic_modality=DeonticModality.SHALL,
                    authority_stratum="T1",
                    compliance_regime=ComplianceRegime.REGIME_I,
                    verdict_state=VerdictState.SATISFIED,
                    summary_text="Hazardous Area Ex d IIC T6 Gb Flameproof Certificate (Active Sample Preview).",
                ),
                DeonticComplianceVerdict(
                    verdict_id="V-PRESS-02",
                    clause_domain="STATUTORY_PRESSURE_STEAM_CERT",
                    deontic_modality=DeonticModality.SHALL,
                    authority_stratum="T1",
                    compliance_regime=ComplianceRegime.REGIME_I,
                    verdict_state=VerdictState.SATISFIED,
                    summary_text="Boiler / Pressure Vessel Certificate + Thermal Shield enforced for steam > 150 °C.",
                ),
            ),
        ),
        technical_configuration=TechnicalConfigurationAggregate(
            canonical_case_id="SAMPLE-PREVIEW",
            v_bom=1,
            v_intake_basis=1,
            v_compliance_basis=1,
            spec_clusters=(cluster_1, cluster_2),
        ),
        vendor_sourcing=VendorSourcingAggregate(
            canonical_case_id="SAMPLE-PREVIEW",
            v_sourcing=1,
            v_bom_basis=1,
            standard_delivery_weeks_note=str(comm_pol.get("standard_delivery_weeks_note", "4-6 Weeks")),
        ),
        commercial_pricing=CommercialPricingAggregate(
            canonical_case_id="SAMPLE-PREVIEW",
            v_pricing=1,
            v_bom_basis=1,
            v_sourcing_basis=1,
            total_net_amount=AbsorbingBottomDecimal.bottom_out_of_scope_v1(),
        ),
        commercial_terms=CommercialTermsRiskAggregate(
            canonical_case_id="SAMPLE-PREVIEW",
            v_terms=1,
            v_compliance_basis=1,
            v_pricing_basis=1,
            delivery_term_note=str(comm_pol.get("delivery_term_note", "4-6 Weeks")),
            inspection_note=str(comm_pol.get("inspection_note", "Internal / As per approved QAP")),
            documentation_note=str(comm_pol.get("documentation_note", "Warranty & Test Certificate")),
            validity_note=str(comm_pol.get("validity_note", "30 Days")),
            warranty_note=str(comm_pol.get("warranty_note", "12 months from dispatch")),
        ),
        proposal_artifact=ProposalArtifactAggregate(
            canonical_case_id="SAMPLE-PREVIEW",
            v_proposal=1,
            quote_reference_no=ref_no,
            latest_snapshot_id="SNAP-SAMPLE-M208",
        ),
        ratified_holds=(
            RatifiedConditionalHold(
                hold_id="HOLD-SG-001",
                cluster_id="SC-001",
                slot_id="specific_gravity",
                hold_origin="UNOBSERVABLE_MANDATORY_SLOT",
                rendered_proposal_token="Specify",
                premise_constraint_hash=c1_hash,
                engineer_id="STEWARD-SAMPLE-PREVIEW",
                rationale_note="Confirm minimum operating SG for float buoyancy sizing before PO.",
            ),
            RatifiedConditionalHold(
                hold_id="HOLD-NOZ-002",
                cluster_id="SC-002",
                slot_id="special_nozzle",
                hold_origin="REGIME_III_OPEN_WORLD_O",
                rendered_proposal_token="O",
                premise_constraint_hash=c2_hash,
                engineer_id="STEWARD-SAMPLE-PREVIEW",
                rationale_note="Submit buyer GAD for 45° side-back boiler nozzle alignment.",
            ),
        ),
    )

    payload_json = json.dumps(
        {"ref_no": ref_no, "tag_count": safe_tag_count, "issued_at_iso": now_iso},
        sort_keys=True,
        separators=(",", ":"),
    )
    snap_sha = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
    prev_worm = "0" * 64
    chain_sha = hashlib.sha256(f"WORM-CHAIN|{prev_worm}|{snap_sha}".encode("utf-8")).hexdigest()
    sig_hex = hashlib.sha512(f"ED25519-SAMPLE-PREVIEW|{chain_sha}".encode("utf-8")).hexdigest()

    snapshot = FrozenQuoteSnapshot(
        snapshot_id="SNAP-SAMPLE-M208",
        parent_snapshot_id=None,
        canonical_case_id="SAMPLE-PREVIEW",
        revision_label="R0",
        quote_reference_no=ref_no,
        v_live_sealed=v_live.as_tuple(),
        pinned_cartridge_sha256=cart_sha,
        conditional_holds_count=len(state.ratified_holds),
        snapshot_payload_json=payload_json,
        snapshot_sha256=snap_sha,
        prev_worm_sha256=prev_worm,
        worm_chain_sha256=chain_sha,
        notary_grant_sig_hex=sig_hex,
    )
    return snapshot, state, ref_no
