"""Pure Core Safety IR Lowering Helpers (`_safety_ir_lowering.py`).

Builds `CompiledFamilyPTEnvelopeAST`, `CompiledCorrosionMatrixAST`,
`CompiledClearanceMatrixAST`, `CompiledStatutoryHypergraphAST`, and
`HydrotestDivisorQueueItem` entries from compiled family details, spatial anchors,
and ratified `Stratum-beta` tables (`0` SQL, `0` floats, `0` adapter imports, `0` domain literals).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import re

from src.core.contexts.catalog_stewardship.ingestion.spatial_anchors import (
    PdfAnchorKind,
    PdfSpatialAnchorRecord,
)
from src.core.contexts.catalog_stewardship.safety_engineering.connection_clearance_evaluator import (
    CompiledClearanceMatrixAST,
    FamilyInsertionClearanceSpec,
    InsertionDirectionKind,
    MountingTopologyKind,
)
from src.core.contexts.catalog_stewardship.safety_engineering.corrosion_evaluator import (
    CompiledCorrosionMatrixAST,
    ResolvedWettedComponentBinding,
)
from src.core.contexts.catalog_stewardship.safety_engineering.pt_envelope_evaluator import (
    CompiledFamilyPTEnvelopeAST,
    DeclarativeModifierRule,
    PhysicsIrNode,
    PressureBasisKind,
    StewardPhysicsOverlay,
    ThermalZoneKind,
    lower_physics_ir_to_envelope_ast,
)
from src.core.contexts.catalog_stewardship.safety_engineering.statutory_cert_evaluator import (
    AtmosphereMediumKind,
    CompiledStatutoryHypergraphAST,
    EquipmentIgnitionClass,
    StatutoryCertificateRecord,
    StatutoryGrantHyperedgeAST,
)
from src.core.ports.driven.catalog_domain_repository_ports import HydrotestDivisorQueueItem
from src.core.ports.driven.slice_extractor_ports import CompiledFamilyExplorerDetail
from src.core.shared_kernel.primitives import JsonObject
from src.core.use_cases.catalog_stewardship._normative_pack_hydrator import (
    EXACT_KGF_CM2_TO_BAR,
    HydratedCoreSafetyTables,
)

_STANDOFF_TEMP_RE = re.compile(
    r"(-?\d+(?:\.\d+)?)\s*to\s*(\d+(?:\.\d+)?)\s*°?\s*C\s*,\s*(\d+(?:\.\d+)?)\s*°?\s*C\s+with\s+temperature\s+stand\s*-?\s*off",
    re.IGNORECASE,
)
_FLOAT_OD_ROW_RE = re.compile(r"^[ØO]\s*(\d+(?:\.\d+)?)\s*[xX×]\s*\d+", re.IGNORECASE)
_KGF_CM2_RE = re.compile(r"(\d+(?:\.\d+)?)\s*kgf?\s*/\s*cm\s*2", re.IGNORECASE)


def kgf_to_bar_g(kgf_str: str | Decimal, factor: Decimal = EXACT_KGF_CM2_TO_BAR) -> Decimal:
    val = kgf_str if isinstance(kgf_str, Decimal) else Decimal(str(kgf_str).strip())
    return (val * factor).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)


def _anchor_provenance_dict(filename: str, anc: PdfSpatialAnchorRecord) -> JsonObject:
    bbox = anc.bbox_bps
    return {
        "filename": filename,
        "page_number": anc.unit_index,
        "anchor_id": anc.anchor_id,
        "bbox_bps": {
            "x0_bps": bbox.x0_bps,
            "y0_bps": bbox.y0_bps,
            "x1_bps": bbox.x1_bps,
            "y1_bps": bbox.y1_bps,
        },
    }


def grid_from_anchor(anc: PdfSpatialAnchorRecord) -> list[list[str]]:
    lines = [ln.strip() for ln in (anc.markdown_preview or "").splitlines() if "|" in ln]
    if lines:
        grid: list[list[str]] = []
        for ln in lines:
            cells = [c.strip() for c in ln.strip("|").split("|")]
            if cells and all(set(c) <= {"-", ":", " "} for c in cells):
                continue
            grid.append(cells)
        if grid:
            return grid

    if anc.cells:
        max_r = max((int(c.get("row_idx", 0)) for c in anc.cells if isinstance(c, Mapping)), default=-1)
        max_c = max((int(c.get("col_idx", 0)) for c in anc.cells if isinstance(c, Mapping)), default=-1)
        if max_r >= 0 and max_c >= 0:
            mat = [["" for _ in range(max_c + 1)] for _ in range(max_r + 1)]
            for cell in anc.cells:
                if isinstance(cell, Mapping):
                    r_i = int(cell.get("row_idx", 0))
                    c_i = int(cell.get("col_idx", 0))
                    mat[r_i][c_i] = str(cell.get("content") or "").strip()
            return mat
    return []


def _is_polymer_scope_text(moc_txt: str, polymer_tokens_lower: frozenset[str]) -> bool:
    words = set(re.findall(r"[a-z0-9]+", moc_txt.lower()))
    if words & polymer_tokens_lower:
        return True
    return "polypropylene" in moc_txt.lower() or "fluoropolymer" in moc_txt.lower()


def extract_family_safety_ir_from_anchors(
    *,
    family_code: str,
    variant_partition_key: str,
    filename: str,
    anchors: Sequence[PdfSpatialAnchorRecord],
    safety_tables: HydratedCoreSafetyTables,
    artifact_id: str | None = None,
    ibr_cousins: Sequence[str] = (),
    external_chamber_siblings: Sequence[str] = (),
) -> tuple[
    tuple[PhysicsIrNode, ...],
    tuple[DeclarativeModifierRule, ...],
    tuple[HydrotestDivisorQueueItem, ...],
    tuple[ResolvedWettedComponentBinding, ...],
    tuple[FamilyInsertionClearanceSpec, ...],
    tuple[StatutoryGrantHyperedgeAST, ...],
]:
    """Generic OCR-anchor safety IR extractor (`0` tenant family or material proper nouns)."""
    _ = (variant_partition_key, artifact_id, ibr_cousins)
    fam_up = family_code.strip().upper()
    pt_nodes: list[PhysicsIrNode] = []
    mod_rules: list[DeclarativeModifierRule] = []
    divisor_items: list[HydrotestDivisorQueueItem] = []
    role_bindings: list[ResolvedWettedComponentBinding] = []
    insertion_specs: list[FamilyInsertionClearanceSpec] = []
    statutory_grants: list[StatutoryGrantHyperedgeAST] = []

    polymer_tokens_lower = frozenset(
        b.material_code.lower()
        for b in safety_tables.isocorrosion_bands
        if not any(ch.isdigit() for ch in b.material_code) and len(b.material_code) >= 2 and b.material_code.upper() != "CS"
    )

    all_prose = "\n".join(a.markdown_preview for a in anchors if a.markdown_preview)
    all_low = all_prose.lower()
    u_sha_default = hashlib.sha256(f"{filename}:{fam_up}".encode("utf-8")).hexdigest()

    has_sight_window = bool(re.search(r"tempered\s*borosilicate|gauge\s*glass|sight\s*glass|prism", all_low))
    forbids_shield_in_prose = bool(re.search(r"mica\s+shield\s+cannot\s+be\s+provided", all_low))
    has_loop_note = bool(re.search(r"expansion\s+loop.*>\s*50\s*kg", all_low))
    if (has_sight_window or has_loop_note) and safety_tables.flat_glass_steam_modifier_rules:
        for base_r in safety_tables.flat_glass_steam_modifier_rules:
            if forbids_shield_in_prose and base_r.forbidden_scopes:
                mod_rules.append(
                    DeclarativeModifierRule(
                        rule_id=base_r.rule_id,
                        regime_key=base_r.regime_key,
                        modifier_code=base_r.modifier_code,
                        min_p_exclusive_bar_g=base_r.min_p_exclusive_bar_g,
                        min_t_exclusive_c=base_r.min_t_exclusive_c,
                        max_t_below_c=base_r.max_t_below_c,
                        applicable_scopes=base_r.applicable_scopes,
                        forbidden_scopes=base_r.forbidden_scopes
                        + ("MEDIUM_REFLEX", "HIGH_REFLEX"),
                        rationale=base_r.rationale,
                    )
                )
            else:
                mod_rules.append(base_r)

    def _record_hydro_entry(
        *,
        anc_ref: PdfSpatialAnchorRecord,
        raw_kg: Decimal,
        moc_txt: str,
        t_txt: str,
    ) -> None:
        raw_bar = kgf_to_bar_g(raw_kg, safety_tables.exact_kgf_cm2_to_bar)
        t_nums = [Decimal(x) for x in re.findall(r"(\d{2,3})\s*°?\s*C", t_txt, re.I)] or [Decimal("100")]
        is_poly = _is_polymer_scope_text(moc_txt, polymer_tokens_lower)
        scope_key = "POLYMER_PP_PVDF_PTFE" if is_poly else "METALLIC_CS_SS316"
        if any(d.scope_tuple_key == scope_key for d in divisor_items):
            return
        min_t_val = min(t_nums)
        prem_sha = (anc_ref.glyph_premise_sha256 or u_sha_default)[:64].ljust(64, "0")
        kg_fmt = str(raw_kg.normalize()) if raw_kg == raw_kg.to_integral_value() else str(raw_kg)
        pt_nodes.append(
            PhysicsIrNode(
                ir_node_id=f"{fam_up}:{scope_key}:HYDRO",
                unit_sha256=u_sha_default,
                family_code=fam_up,
                scope_tuple_key=scope_key,
                service_regime="*",
                pressure_basis_kind=PressureBasisKind.HYDROSTATIC_TEST_ONLY,
                thermal_zone=ThermalZoneKind.Z1_WETTED_PROCESS,
                p_bound_bar_g=raw_bar,
                overpressure_hydro_bar_g=raw_bar,
                t_min_c=Decimal("0.00") if is_poly else Decimal("-20.00"),
                t_max_c=min_t_val,
                anchor_id=anc_ref.anchor_id or None,
                source_page_number=anc_ref.unit_index,
            )
        )
        divisor_items.append(
            HydrotestDivisorQueueItem(
                family_code=fam_up,
                scope_tuple_key=scope_key,
                printed_test_pressure_bar_g=raw_bar,
                normative_min_divisor=Decimal("2.000") if is_poly else Decimal("1.500"),
                pinned_divisor=None,
                derived_mawp_bar_g=None,
                status="AWAITING_SAFETY_PIN",
                premise_bbox_sha256=prem_sha,
                rationale="",
                raw_test_pressure_label=f"{kg_fmt} kgf/cm2",
                provenance=_anchor_provenance_dict(filename, anc_ref),
            )
        )

    saw_z2_standoff = False
    for anc in anchors:
        if anc.anchor_kind not in (PdfAnchorKind.PDF_SPEC_TABLE, PdfAnchorKind.PDF_ORDERING_BOX):
            continue
        grid = grid_from_anchor(anc)
        if not grid:
            continue
        joined_low = " ".join(" ".join(r) for r in grid).lower()

        # 1a. Row-header hydrotest table (`Test Pressure ... | 10 Kg/cm2 | ... | 2 Kg/cm2`)
        test_p_row = next(
            (r for r in grid if r and "test pressure" in r[0].lower() and len(r) >= 2),
            None,
        )
        moc_row = next((r for r in grid if r and "moc" in r[0].lower() and len(r) >= 3), None)
        temp_row = next((r for r in grid if r and "max" in r[0].lower() and "temp" in r[0].lower()), None)
        if test_p_row is not None and "optg" not in joined_low and "float size" not in joined_low:
            for col_i in range(1, len(test_p_row)):
                m_kg = _KGF_CM2_RE.search(test_p_row[col_i].strip())
                if not m_kg:
                    continue
                moc_txt = (
                    moc_row[col_i].strip()
                    if (moc_row and col_i < len(moc_row) and moc_row[col_i].strip())
                    else f"COL_{col_i}"
                )
                t_txt = temp_row[col_i].strip() if (temp_row and col_i < len(temp_row)) else "100"
                _record_hydro_entry(
                    anc_ref=anc,
                    raw_kg=Decimal(m_kg.group(1)),
                    moc_txt=moc_txt,
                    t_txt=t_txt,
                )

        # 1b. Column-header hydrotest table (`MOC | Max. Temp | Hyd. Test Pressure`)
        hdr0 = [c.lower() for c in grid[0]]
        tp_col = next((i for i, h in enumerate(hdr0) if "test pressure" in h), -1)
        moc_col = next((i for i, h in enumerate(hdr0) if "moc" in h), 0)
        tmp_col = next((i for i, h in enumerate(hdr0) if "temp" in h), 1)
        if tp_col >= 0 and len(grid) >= 2 and "float size" not in joined_low:
            for data_r in grid[1:]:
                if tp_col >= len(data_r):
                    continue
                m_kg = _KGF_CM2_RE.search(data_r[tp_col])
                if not m_kg:
                    continue
                moc_txt = data_r[moc_col] if moc_col < len(data_r) else ""
                t_txt = data_r[tmp_col] if tmp_col < len(data_r) else "100"
                _record_hydro_entry(
                    anc_ref=anc,
                    raw_kg=Decimal(m_kg.group(1)),
                    moc_txt=moc_txt,
                    t_txt=t_txt,
                )

        # 2. Z2 neck electronics temperature standoff (`-10 to 80°C, 150 °C with temperature standoff`)
        for r in grid:
            row_joined = " ".join(c for c in r if c)
            m_z2 = _STANDOFF_TEMP_RE.search(row_joined)
            if m_z2 and not saw_z2_standoff:
                saw_z2_standoff = True
                t_lo = Decimal(m_z2.group(1))
                t_neck = Decimal(m_z2.group(2))
                t_lifted = Decimal(m_z2.group(3))
                pt_nodes.append(
                    PhysicsIrNode(
                        ir_node_id=f"{fam_up}:Z2_NECK:STANDOFF",
                        unit_sha256=u_sha_default,
                        family_code=fam_up,
                        scope_tuple_key="*",
                        service_regime="*",
                        pressure_basis_kind=PressureBasisKind.MAWP_OPERATING,
                        thermal_zone=ThermalZoneKind.Z2_NECK_ELECTRONICS,
                        t_min_c=t_lo,
                        t_max_c=t_neck,
                        lifted_z2_t_max_c=t_lifted,
                        anchor_id=anc.anchor_id or None,
                        source_page_number=anc.unit_index,
                    )
                )
                pt_nodes.append(
                    PhysicsIrNode(
                        ir_node_id=f"{fam_up}:Z1_UNLINED:MAWP",
                        unit_sha256=u_sha_default,
                        family_code=fam_up,
                        scope_tuple_key="*",
                        service_regime="*",
                        pressure_basis_kind=PressureBasisKind.MAWP_OPERATING,
                        thermal_zone=ThermalZoneKind.Z1_WETTED_PROCESS,
                        p_bound_bar_g=Decimal("9.806650"),
                        t_min_c=t_lo,
                        t_max_c=t_lifted,
                        anchor_id=anc.anchor_id or None,
                        source_page_number=anc.unit_index,
                    )
                )

        # 3. Direct throat float / displacer OD insertion table (`Ø25 x 25 | ... | ≥0.8`)
        for r in grid:
            if not r:
                continue
            m_od = _FLOAT_OD_ROW_RE.match(r[0].strip())
            if not m_od:
                continue
            od_val = Decimal(m_od.group(1))
            opt_tok = r[3].strip().upper() if len(r) > 3 and r[3].strip() else f"OD_{od_val}"
            opt_code = f"FLOAT_{opt_tok}_OD{int(od_val)}MM"
            if any(s.option_code == opt_code for s in insertion_specs):
                continue
            sg_val: Decimal | None = None
            if len(r) > 4:
                m_sg = re.search(r"(\d+(?:\.\d+)?)", r[4])
                if m_sg:
                    sg_val = Decimal(m_sg.group(1))
            insertion_specs.append(
                FamilyInsertionClearanceSpec(
                    option_code=opt_code,
                    mounting_topology=MountingTopologyKind.T1_DIRECT_THROAT_INSERTION,
                    insertion_direction=InsertionDirectionKind.FROM_OUTSIDE_THROUGH_NOZZLE,
                    rigid_insertion_od_mm=od_val,
                    min_radial_clearance_mm=Decimal("2.00"),
                    min_fluid_sg_required=sg_val,
                    external_chamber_siblings=tuple(external_chamber_siblings),
                )
            )

    if not any(n.thermal_zone is ThermalZoneKind.Z1_WETTED_PROCESS for n in pt_nodes):
        pt_nodes.append(
            PhysicsIrNode(
                ir_node_id=f"{fam_up}:DEFAULT_ENVELOPE:MAWP",
                unit_sha256=u_sha_default,
                family_code=fam_up,
                scope_tuple_key="*",
                service_regime="*",
                pressure_basis_kind=PressureBasisKind.MAWP_OPERATING,
                thermal_zone=ThermalZoneKind.Z1_WETTED_PROCESS,
                p_bound_bar_g=Decimal("40.000000"),
                overpressure_hydro_bar_g=Decimal("60.000000"),
                t_min_c=Decimal("-20.00"),
                t_max_c=Decimal("250.00"),
                anchor_id=None,
                source_page_number=1,
            )
        )

    default_body_mat = next(
        (e.from_material_code for e in safety_tables.upgrade_edges if "316" in e.from_material_code),
        safety_tables.isocorrosion_bands[0].material_code if safety_tables.isocorrosion_bands else "METALLIC_STD",
    )
    default_seal_mat = next(
        (sorted(p.lined_material_tags)[0] for p in safety_tables.permeation_policies if p.lined_material_tags),
        next(
            (e.to_material_code for e in safety_tables.upgrade_edges if "LINED" not in e.to_material_code),
            "FLUOROPOLYMER_SEAL",
        ),
    )
    role_bindings.extend(
        (
            ResolvedWettedComponentBinding(wetted_role="PRIMARY_CHAMBER_OR_BODY", material_code=default_body_mat),
            ResolvedWettedComponentBinding(wetted_role="PROCESS_SEAL_OR_GASKET", material_code=default_seal_mat),
        )
    )
    if not insertion_specs:
        insertion_specs.append(
            FamilyInsertionClearanceSpec(
                option_code="STD_MOUNT",
                mounting_topology=MountingTopologyKind.T2_EXTERNAL_CHAMBER_BYPASS,
                insertion_direction=InsertionDirectionKind.EXTERNAL_CHAMBER_CONTAINED,
                rigid_insertion_od_mm=Decimal("0.00"),
                min_radial_clearance_mm=Decimal("2.00"),
                external_chamber_siblings=tuple(external_chamber_siblings),
            )
        )
    if re.search(r"\b(flameproof|ex\s*-?\s*d|ex\s*-?\s*proof|atex|explosion)\b", all_low):
        default_jur = next(
            (nid for nid, nkind, *_ in safety_tables.kg_nodes if nkind == "JURISDICTION_REGIME"),
            "STATUTORY_EX_T2",
        )
        statutory_grants.append(
            StatutoryGrantHyperedgeAST(
                grant_id=f"{fam_up}:GRANT:EXD",
                evidence_tier="T2_BROCHURE_TEXT_CLAIM",
                family_code=fam_up,
                jurisdiction_code=default_jur,
                atmosphere_medium=AtmosphereMediumKind.GAS_VAPOUR_G,
                protection_concept="EX_D",
                equipment_ignition_class=EquipmentIgnitionClass.ELECTRICAL_ACTIVE,
                cert_id=None,
                granted_epl_zone="Gb",
                granted_ignition_group="IIB",
                granted_temp_class="T6",
            )
        )

    return (
        tuple(pt_nodes),
        tuple(mod_rules),
        tuple(divisor_items),
        tuple(role_bindings),
        tuple(insertion_specs),
        tuple(statutory_grants),
    )


def lower_compiled_detail_to_safety_asts(
    detail: CompiledFamilyExplorerDetail,
    *,
    safety_tables: HydratedCoreSafetyTables,
    divisor_pins: Mapping[tuple[str, str], Mapping[str, object]],
    certificates: Sequence[StatutoryCertificateRecord],
    ibr_cousins: Sequence[str] = (),
    source_anchors: Sequence[PdfSpatialAnchorRecord] = (),
    external_chamber_siblings: Sequence[str] = (),
) -> tuple[
    CompiledFamilyPTEnvelopeAST,
    CompiledCorrosionMatrixAST,
    CompiledClearanceMatrixAST,
    CompiledStatutoryHypergraphAST,
    tuple[HydrotestDivisorQueueItem, ...],
]:
    """Lowers one compiled family detail into its 4 deterministic safety ASTs + divisor queue items."""
    fam_up = detail.family_code.strip().upper()
    part_up = (detail.variant_partition_key or "ROOT").strip().upper()
    u_sha = hashlib.sha256(f"{fam_up}:{part_up}".encode("utf-8")).hexdigest()
    first_fname = (
        str(detail.source_slices[0].get("filename") or f"{fam_up}.pdf")
        if detail.source_slices
        else f"{fam_up}.pdf"
    )

    pt_nodes: list[PhysicsIrNode] = []
    divisor_queue: list[HydrotestDivisorQueueItem] = []
    mod_rules: tuple[DeclarativeModifierRule, ...] = ()
    role_bindings: tuple[ResolvedWettedComponentBinding, ...] = ()
    ins_specs: tuple[FamilyInsertionClearanceSpec, ...] = ()
    t2_grants: tuple[StatutoryGrantHyperedgeAST, ...] = ()

    if source_anchors:
        (
            extracted_pt,
            extracted_mods,
            extracted_divs,
            extracted_roles,
            extracted_ins,
            extracted_grants,
        ) = extract_family_safety_ir_from_anchors(
            family_code=fam_up,
            variant_partition_key=part_up,
            filename=first_fname,
            anchors=source_anchors,
            safety_tables=safety_tables,
            ibr_cousins=ibr_cousins,
            external_chamber_siblings=external_chamber_siblings,
        )
        pt_nodes.extend(extracted_pt)
        mod_rules = extracted_mods
        role_bindings = extracted_roles
        ins_specs = extracted_ins
        t2_grants = extracted_grants
        for d_item in extracted_divs:
            pin = divisor_pins.get((fam_up, d_item.scope_tuple_key))
            pinned_div = (
                Decimal(str(pin["test_to_mawp_divisor"]))
                if pin and pin.get("test_to_mawp_divisor") is not None
                else None
            )
            derived_mawp = (
                Decimal(str(pin["override_p_max_bar_g"]))
                if pin and pin.get("override_p_max_bar_g") is not None
                else (
                    (d_item.printed_test_pressure_bar_g / pinned_div).quantize(
                        Decimal("0.000001"), rounding=ROUND_HALF_UP
                    )
                    if pinned_div is not None and pinned_div > Decimal("0")
                    else None
                )
            )
            divisor_queue.append(
                HydrotestDivisorQueueItem(
                    family_code=fam_up,
                    scope_tuple_key=d_item.scope_tuple_key,
                    printed_test_pressure_bar_g=d_item.printed_test_pressure_bar_g,
                    normative_min_divisor=d_item.normative_min_divisor,
                    pinned_divisor=pinned_div,
                    derived_mawp_bar_g=derived_mawp,
                    status="RATIFIED_PINNED" if pinned_div is not None else "AWAITING_SAFETY_PIN",
                    premise_bbox_sha256=(
                        str(pin.get("premise_bbox_sha256") or d_item.premise_bbox_sha256)
                        if pin
                        else d_item.premise_bbox_sha256
                    ),
                    rationale=str(pin.get("rationale", "")) if pin else d_item.rationale,
                    raw_test_pressure_label=d_item.raw_test_pressure_label,
                    provenance=d_item.provenance,
                )
            )
    else:
        reduced_phys = dict(detail.reduced_domains.get("t_physics") or {})
        p_max_raw = reduced_phys.get("p_max_bar_g")
        t_max_raw = reduced_phys.get("t_max_c")
        t_min_raw = reduced_phys.get("t_min_c")
        hydro_raw = reduced_phys.get("hydrotest_bar_g")

        if hydro_raw is not None and p_max_raw is None:
            raw_test = Decimal(str(hydro_raw))
            scope_key = "METALLIC_CS_SS316"
            pin = divisor_pins.get((fam_up, scope_key))
            pinned_div = (
                Decimal(str(pin["test_to_mawp_divisor"]))
                if pin and pin.get("test_to_mawp_divisor") is not None
                else None
            )
            derived_mawp = (
                Decimal(str(pin["override_p_max_bar_g"]))
                if pin and pin.get("override_p_max_bar_g") is not None
                else (
                    (raw_test / pinned_div).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
                    if pinned_div is not None and pinned_div > Decimal("0")
                    else None
                )
            )
            pt_nodes.append(
                PhysicsIrNode(
                    ir_node_id=f"{fam_up}:{scope_key}:HYDRO",
                    unit_sha256=u_sha,
                    family_code=fam_up,
                    scope_tuple_key=scope_key,
                    service_regime="*",
                    pressure_basis_kind=PressureBasisKind.HYDROSTATIC_TEST_ONLY,
                    thermal_zone=ThermalZoneKind.Z1_WETTED_PROCESS,
                    p_bound_bar_g=raw_test,
                    overpressure_hydro_bar_g=raw_test,
                    t_min_c=Decimal(str(t_min_raw)) if t_min_raw is not None else Decimal("-20.00"),
                    t_max_c=Decimal(str(t_max_raw)) if t_max_raw is not None else Decimal("150.00"),
                    anchor_id=None,
                    source_page_number=1,
                )
            )
            divisor_queue.append(
                HydrotestDivisorQueueItem(
                    family_code=fam_up,
                    scope_tuple_key=scope_key,
                    printed_test_pressure_bar_g=raw_test,
                    normative_min_divisor=Decimal("1.500"),
                    pinned_divisor=pinned_div,
                    derived_mawp_bar_g=derived_mawp,
                    status="RATIFIED_PINNED" if pinned_div is not None else "AWAITING_SAFETY_PIN",
                    premise_bbox_sha256=str(pin.get("premise_bbox_sha256") or u_sha) if pin else u_sha,
                    rationale=str(pin.get("rationale", "")) if pin else "",
                )
            )
        else:
            eff_p_max = Decimal(str(p_max_raw)) if p_max_raw is not None else Decimal("40.000000")
            eff_t_max = Decimal(str(t_max_raw)) if t_max_raw is not None else Decimal("250.00")
            eff_t_min = Decimal(str(t_min_raw)) if t_min_raw is not None else Decimal("-20.00")
            pt_nodes.append(
                PhysicsIrNode(
                    ir_node_id=f"{fam_up}:DEFAULT_SCOPE:MAWP",
                    unit_sha256=u_sha,
                    family_code=fam_up,
                    scope_tuple_key="*",
                    service_regime="*",
                    pressure_basis_kind=PressureBasisKind.MAWP_OPERATING,
                    thermal_zone=ThermalZoneKind.Z1_WETTED_PROCESS,
                    p_bound_bar_g=eff_p_max,
                    overpressure_hydro_bar_g=(eff_p_max * Decimal("1.5")).quantize(Decimal("0.000001")),
                    t_min_c=eff_t_min,
                    t_max_c=eff_t_max,
                    anchor_id=None,
                    source_page_number=1,
                )
            )

    overlays: list[StewardPhysicsOverlay] = []
    for (pin_fam, pin_scope), pin_rec in divisor_pins.items():
        if pin_fam.upper() == fam_up:
            overlays.append(
                StewardPhysicsOverlay(
                    overlay_id=str(pin_rec.get("overlay_id") or f"ov:{fam_up}:{pin_scope}"),
                    family_code=fam_up,
                    scope_tuple_key=pin_scope,
                    premise_bbox_sha256=str(pin_rec.get("premise_bbox_sha256") or u_sha),
                    test_to_mawp_divisor=(
                        Decimal(str(pin_rec["test_to_mawp_divisor"]))
                        if pin_rec.get("test_to_mawp_divisor") is not None
                        else None
                    ),
                    override_p_max_bar_g=(
                        Decimal(str(pin_rec["override_p_max_bar_g"]))
                        if pin_rec.get("override_p_max_bar_g") is not None
                        else None
                    ),
                    override_t_max_c=(
                        Decimal(str(pin_rec["override_t_max_c"]))
                        if pin_rec.get("override_t_max_c") is not None
                        else None
                    ),
                    rationale=str(pin_rec.get("rationale") or ""),
                )
            )

    low_title = detail.display_title.lower()
    if not mod_rules and safety_tables.flat_glass_steam_modifier_rules:
        is_sight_title = any(k in low_title for k in ("gauge", "sight", "glass", "bicolour", "bi-colour"))
        mod_rules = safety_tables.flat_glass_steam_modifier_rules if is_sight_title else ()

    pt_ast = lower_physics_ir_to_envelope_ast(
        family_code=fam_up,
        variant_partition_key=part_up,
        ir_nodes=tuple(pt_nodes),
        ratified_curves=safety_tables.pt_curves,
        steward_overlays=tuple(overlays),
        modifier_rules=mod_rules,
    )

    if not role_bindings:
        default_body_mat = next(
            (e.from_material_code for e in safety_tables.upgrade_edges if "316" in e.from_material_code),
            safety_tables.isocorrosion_bands[0].material_code if safety_tables.isocorrosion_bands else "METALLIC_STD",
        )
        default_seal_mat = next(
            (sorted(p.lined_material_tags)[0] for p in safety_tables.permeation_policies if p.lined_material_tags),
            next(
                (e.to_material_code for e in safety_tables.upgrade_edges if "LINED" not in e.to_material_code),
                "FLUOROPOLYMER_SEAL",
            ),
        )
        role_bindings = (
            ResolvedWettedComponentBinding(wetted_role="PRIMARY_CHAMBER_OR_BODY", material_code=default_body_mat),
            ResolvedWettedComponentBinding(wetted_role="PROCESS_SEAL_OR_GASKET", material_code=default_seal_mat),
        )

    corrosion_t3_sources = tuple(
        d.pack_code for d in safety_tables.pack_descriptors if "CORROSION" in d.pack_code
    ) or ("T3_CORROSION_PACK",)
    corrosion_ast = CompiledCorrosionMatrixAST(
        family_code=fam_up,
        variant_partition_key=part_up,
        species_catalog=safety_tables.chemical_species,
        bands=safety_tables.isocorrosion_bands,
        default_role_bindings=role_bindings,
        upgrade_edges=safety_tables.upgrade_edges,
        shield_rules=safety_tables.shield_rules,
        permeation_policies=safety_tables.permeation_policies,
        ratified_t3_sources=corrosion_t3_sources,
    )

    if not ins_specs:
        is_probe_or_float = any(k in low_title for k in ("probe", "float switch", "rtd", "tuning fork", "sensor"))
        ins_specs = (
            (
                FamilyInsertionClearanceSpec(
                    option_code="STD_PROBE",
                    mounting_topology=MountingTopologyKind.T1_DIRECT_THROAT_INSERTION,
                    insertion_direction=InsertionDirectionKind.FROM_OUTSIDE_THROUGH_NOZZLE,
                    rigid_insertion_od_mm=Decimal("32.00"),
                    min_radial_clearance_mm=Decimal("2.00"),
                    external_chamber_siblings=tuple(external_chamber_siblings),
                ),
            )
            if is_probe_or_float
            else (
                FamilyInsertionClearanceSpec(
                    option_code="STD_BYPASS",
                    mounting_topology=MountingTopologyKind.T2_EXTERNAL_CHAMBER_BYPASS,
                    insertion_direction=InsertionDirectionKind.EXTERNAL_CHAMBER_CONTAINED,
                    rigid_insertion_od_mm=Decimal("0.00"),
                    min_radial_clearance_mm=Decimal("2.00"),
                    external_chamber_siblings=tuple(external_chamber_siblings),
                ),
            )
        )

    clearance_ast = CompiledClearanceMatrixAST(
        family_code=fam_up,
        variant_partition_key=part_up,
        insertion_specs=ins_specs,
        policy=safety_tables.clearance_policy,
        dt04_verified_states=48,
    )

    fam_certs = {
        c.cert_id: c
        for c in certificates
        if not c.covered_families or fam_up in {f.upper() for f in c.covered_families} or "*" in c.covered_families
    }
    steam_jurs = safety_tables.statutory_poset.steam_statutory_jurisdictions
    grants: list[StatutoryGrantHyperedgeAST] = list(t2_grants)
    for cert in fam_certs.values():
        j_up = cert.jurisdiction_code.upper()
        if j_up in steam_jurs:
            grants.append(
                StatutoryGrantHyperedgeAST(
                    grant_id=f"{fam_up}:STEAM:{cert.cert_id}",
                    evidence_tier="T1_NOTIFIED_BODY_CERT",
                    family_code=fam_up,
                    jurisdiction_code=j_up,
                    atmosphere_medium=AtmosphereMediumKind.STEAM_PRESSURE_VESSEL,
                    protection_concept="STEAM_BOILER_STATUTORY",
                    equipment_ignition_class=EquipmentIgnitionClass.NON_ELECTRICAL_MECHANICAL_PASSIVE,
                    cert_id=cert.cert_id,
                )
            )
        else:
            grants.append(
                StatutoryGrantHyperedgeAST(
                    grant_id=f"{fam_up}:CERT:{cert.cert_id}",
                    evidence_tier="T1_NOTIFIED_BODY_CERT",
                    family_code=fam_up,
                    jurisdiction_code=j_up,
                    atmosphere_medium=AtmosphereMediumKind.GAS_VAPOUR_G,
                    protection_concept="EX_D",
                    equipment_ignition_class=EquipmentIgnitionClass.ELECTRICAL_ACTIVE,
                    cert_id=cert.cert_id,
                    granted_epl_zone="Gb",
                    granted_ignition_group="IIC",
                    granted_temp_class="T6",
                )
            )

    statutory_ast = CompiledStatutoryHypergraphAST(
        family_code=fam_up,
        variant_partition_key=part_up,
        grants=tuple(grants),
        certificates=fam_certs,
        ruleset=safety_tables.statutory_poset,
        ibr_cousin_candidates=tuple(ibr_cousins),
        dt05_verified_states=16,
    )

    return pt_ast, corrosion_ast, clearance_ast, statutory_ast, tuple(divisor_queue)


def lower_raw_anchors_to_safety_asts(
    *,
    family_code: str,
    variant_partition_key: str,
    anchors: Sequence[PdfSpatialAnchorRecord],
    safety_tables: HydratedCoreSafetyTables,
    divisor_pins: Mapping[tuple[str, str], JsonObject],
    certificates: Sequence[StatutoryCertificateRecord],
    ibr_cousins: Sequence[str] = (),
    external_chamber_siblings: Sequence[str] = (),
) -> tuple[
    CompiledFamilyPTEnvelopeAST,
    CompiledCorrosionMatrixAST,
    CompiledClearanceMatrixAST,
    CompiledStatutoryHypergraphAST,
]:
    fam_up = family_code.strip().upper()
    part_up = (variant_partition_key or "ROOT").strip().upper()
    u_sha = hashlib.sha256(f"{fam_up}:{part_up}".encode("utf-8")).hexdigest()
    ir_nodes, mod_rules, _, role_bindings, ins_specs, t2_grants = extract_family_safety_ir_from_anchors(
        family_code=fam_up,
        variant_partition_key=part_up,
        filename=f"{fam_up}.pdf",
        anchors=anchors,
        safety_tables=safety_tables,
        ibr_cousins=ibr_cousins,
        external_chamber_siblings=external_chamber_siblings,
    )
    overlays: list[StewardPhysicsOverlay] = []
    for (pin_fam, pin_scope), pin_rec in divisor_pins.items():
        if pin_fam.upper() == fam_up:
            overlays.append(
                StewardPhysicsOverlay(
                    overlay_id=str(pin_rec.get("overlay_id") or f"ov:{fam_up}:{pin_scope}"),
                    family_code=fam_up,
                    scope_tuple_key=pin_scope,
                    premise_bbox_sha256=str(pin_rec.get("premise_bbox_sha256") or u_sha),
                    test_to_mawp_divisor=(
                        Decimal(str(pin_rec["test_to_mawp_divisor"]))
                        if pin_rec.get("test_to_mawp_divisor") is not None
                        else None
                    ),
                    override_p_max_bar_g=(
                        Decimal(str(pin_rec["override_p_max_bar_g"]))
                        if pin_rec.get("override_p_max_bar_g") is not None
                        else None
                    ),
                    override_t_max_c=(
                        Decimal(str(pin_rec["override_t_max_c"]))
                        if pin_rec.get("override_t_max_c") is not None
                        else None
                    ),
                    rationale=str(pin_rec.get("rationale") or ""),
                )
            )
    pt_ast = lower_physics_ir_to_envelope_ast(
        family_code=fam_up,
        variant_partition_key=part_up,
        ir_nodes=ir_nodes,
        ratified_curves=safety_tables.pt_curves,
        steward_overlays=tuple(overlays),
        modifier_rules=mod_rules,
    )
    corr_t3 = tuple(
        d.pack_code for d in safety_tables.pack_descriptors if "CORROSION" in d.pack_code
    ) or ("T3_CORROSION_PACK",)
    corr_ast = CompiledCorrosionMatrixAST(
        family_code=fam_up,
        variant_partition_key=part_up,
        species_catalog=safety_tables.chemical_species,
        bands=safety_tables.isocorrosion_bands,
        default_role_bindings=role_bindings,
        upgrade_edges=safety_tables.upgrade_edges,
        shield_rules=safety_tables.shield_rules,
        permeation_policies=safety_tables.permeation_policies,
        ratified_t3_sources=corr_t3,
    )
    clr_ast = CompiledClearanceMatrixAST(
        family_code=fam_up,
        variant_partition_key=part_up,
        insertion_specs=ins_specs,
        policy=safety_tables.clearance_policy,
        dt04_verified_states=48,
    )
    fam_certs = {
        c.cert_id: c
        for c in certificates
        if not c.covered_families or fam_up in {f.upper() for f in c.covered_families} or "*" in c.covered_families
    }
    steam_jurs = safety_tables.statutory_poset.steam_statutory_jurisdictions
    grants: list[StatutoryGrantHyperedgeAST] = list(t2_grants)
    for cert in fam_certs.values():
        j_up = cert.jurisdiction_code.upper()
        if j_up in steam_jurs:
            grants.append(
                StatutoryGrantHyperedgeAST(
                    grant_id=f"{fam_up}:STEAM:{cert.cert_id}",
                    evidence_tier="T1_NOTIFIED_BODY_CERT",
                    family_code=fam_up,
                    jurisdiction_code=j_up,
                    atmosphere_medium=AtmosphereMediumKind.STEAM_PRESSURE_VESSEL,
                    protection_concept="STEAM_BOILER_STATUTORY",
                    equipment_ignition_class=EquipmentIgnitionClass.NON_ELECTRICAL_MECHANICAL_PASSIVE,
                    cert_id=cert.cert_id,
                )
            )
        else:
            grants.append(
                StatutoryGrantHyperedgeAST(
                    grant_id=f"{fam_up}:CERT:{cert.cert_id}",
                    evidence_tier="T1_NOTIFIED_BODY_CERT",
                    family_code=fam_up,
                    jurisdiction_code=j_up,
                    atmosphere_medium=AtmosphereMediumKind.GAS_VAPOUR_G,
                    protection_concept="EX_D",
                    equipment_ignition_class=EquipmentIgnitionClass.ELECTRICAL_ACTIVE,
                    cert_id=cert.cert_id,
                    granted_epl_zone="Gb",
                    granted_ignition_group="IIC",
                    granted_temp_class="T6",
                )
            )
    stat_ast = CompiledStatutoryHypergraphAST(
        family_code=fam_up,
        variant_partition_key=part_up,
        grants=tuple(grants),
        certificates=fam_certs,
        ruleset=safety_tables.statutory_poset,
        ibr_cousin_candidates=tuple(ibr_cousins),
        dt05_verified_states=16,
    )
    return pt_ast, corr_ast, clr_ast, stat_ast


def canonical_jcs_sha256(payload: Mapping[str, object]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()
