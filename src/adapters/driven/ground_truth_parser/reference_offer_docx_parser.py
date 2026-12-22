"""Driven Adapter: AirlockedGroundTruthDocxAstAdapter & HoldoutVaultGuard (`INV-5.6` / `C-21`).

Implements `GroundTruthOfferParserPort` so `MultiWarrantUATOracle` can grade paired ground-truth
cases (`DEV_55` + `BLIND_HOLDOUT_30`) and revision chains (`R0 -> Rn`) while enforcing
`HoldoutVaultGuard` anti-leakage protection during development tuning (`0` `src/ -> tools/` imports).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
import json
from pathlib import Path
import re
from uuid import UUID
import xml.etree.ElementTree as ET
import zipfile

from src.adapters.driven.cartridge_store.catalog_cartridge_adapter import (
    discover_active_cartridge_dir,
)
from src.core.contexts.catalog_stewardship.epoch_release.precedent_mining_airlock import (
    HoldoutPartitionAccessDeniedError,
    assert_archive_path_allowed_for_dev_mining,
    extract_all_case_stems,
)
from src.core.ports.driven.platform_vault_finops_worm_ports import CatalogBlobVaultPort
from src.core.ports.driven.quotation_driven_ports import GroundTruthOfferParserPort
from src.core.shared_kernel.primitives import EvalSplitPartition, JsonObject, JsonValue
from src.core.shared_kernel.runtime_environment import CLOUD_ENV_MARKERS, NON_CLOUD_APP_ENVS
from src.core.systems.quotation_evaluation_oracle import (
    CaseUATScorecard,
    GroundTruthItemAST,
    GroundTruthOfferAST,
    MultiWarrantUATOracle,
)

# Q-DS-39 / LM-36: Fail-closed default (`None` unless explicitly injected by caller).
# Zero os.environ / local corpus defaults in `src/`.
DEFAULT_ENQUIRIES_DIR: Path | None = None
_GENERIC_CASE_REV_RE = re.compile(r"^0*([A-Z0-9]+?)(?:[\s_-]*(R\d+))?$")
_FORBIDDEN_DEV_PATH_SEGMENTS: tuple[str, ...] = (".adlc/holdouts", "_local_workspace_data")
_WORD_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
_GAUGE_DIMENSIONAL_FAMILIES: frozenset[str] = frozenset(
    {
        "TTG",
        "TTGB",
        "MTTG",
        "MLG",
        "MLGB",
        "RFG",
        "RFGB",
        "TFG",
        "TFGB",
        "TBLG",
        "BTFG",
        "FTG",
        "WFG",
        "OLG",
    }
)


def _assert_path_not_holdout_or_local_corpus(path_obj: Path, evaluation_mode: str) -> None:
    mode_up = (evaluation_mode or "").strip().upper()
    if mode_up in {"DEV_TUNING", "DEV_MINING"}:
        posix_l = path_obj.as_posix().lower()
        for forbidden_seg in _FORBIDDEN_DEV_PATH_SEGMENTS:
            if forbidden_seg in posix_l:
                raise HoldoutVaultAccessError(
                    f"WALL5_AIRLOCK_FORBIDDEN_PATH: Mode '{mode_up}' may not access '{forbidden_seg}'."
                )


def _infer_exact_gt_family_id(
    raw_model_code: str,
    heading_text: str,
    known_family_ids: set[str],
) -> str:
    """Infers GT family_id without collapsing distinct product families."""
    cleaned = re.sub(r"[\u2010-\u2015\u2212]", "-", raw_model_code.strip())
    host_code = re.split(r"\s+[Xx]\s+", cleaned, maxsplit=1)[0]
    tokens = [t.upper() for t in re.split(r"[\s\-_/]+", host_code) if t]
    umbrella_ignore = {"SPA", "SPARE", "SPARES", "MODEL", "NO"}
    direct_aliases = {
        "FTSR": "FTS",
        "TRD": "INTROL",
        "TUS": "ULTRANXT",
        "STMU": "MLG",
        "GTROL": "G-TROL",
    }
    for tok in tokens[:4]:
        if tok in umbrella_ignore:
            continue
        if tok in known_family_ids:
            return tok
        if tok in direct_aliases and direct_aliases[tok] in known_family_ids:
            return direct_aliases[tok]

    h_up = heading_text.upper()
    heading_map = (
        (("IBR", "MAGNETIC"), "MLGB"),
        (("MAGNETIC LIQUID LEVEL GAUGE", "MAGNETIC LEVEL GAUGE"), "MLG"),
        (("TUBULAR LEVEL GAUGE",), "TTG"),
        (("COLOUR PORT", "COLOR PORT", "BI-COLOUR", "BICOLOUR"), "TBLG"),
        (("TILT",), "FTS"),
        (("CONDUCTIVITY", "CONDUCTIVE"), "CNS"),
        (("GUIDED WAVE", "G-TROL", "GTROL"), "G-TROL"),
        (("GUIDED LEVEL SWITCH",), "FGSO"),
        (("PIVOTED LEVEL SWITCH",), "FPS"),
        (("MINI LEVEL SWITCH",), "MFGS"),
        (("FLOAT & DIAL", "FLOAT AND DIAL"), "FDG"),
        (("FLOAT & TAPE", "FLOAT AND TAPE"), "FGT"),
        (("FLOAT & BOARD", "FLOAT AND BOARD"), "FBG"),
        (("REFLEX",), "RFG"),
        (("TRANSPARENT FLAT",), "TFG"),
        (("DISPLACER",), "DS"),
        (("ULTRASONIC",), "ULTRANXT"),
        (("ROTARY PADDLE", "PADDLE LEVEL"), "RPLS"),
        (("RADAR", "INTROL"), "INTROL"),
        (("HYDROSTATIC",), "HLT"),
        (("PT-100", "RTD", "TEMPERATURE"), "RTD"),
        (("COMPACT VIBRATING FORK", "MINI VIBRATING FORK"), "MVFSL"),
        (("SOLIDS", "VFSS"), "VFSS"),
        (("VIBRATING FORK",), "VFSL"),
        (("RF ADMITTANCE",), "RFA"),
        (("CAPACITANCE TRANSMITTER",), "CPT"),
        (("CAPACITANCE",), "CPS"),
        (("LEVEL CONTROLLER",), "TLC"),
        (("SIGHT FLOW",), "TSI"),
    )
    for phrases, cand_fam in heading_map:
        matched = (
            all(p in h_up for p in phrases)
            if len(phrases) == 2 and phrases[0] == "IBR"
            else any(p in h_up for p in phrases)
        )
        if matched and cand_fam in known_family_ids:
            return cand_fam
    return "UNCLASSIFIED_OFFER_ITEM"


def _canonicalize_gt_spec_key(raw_key: str) -> str:
    k = raw_key.strip().lower()
    if any(w in k for w in ("chamber moc", "end block moc", "wetted", "float moc", "probe moc", "body moc", "moc")):
        return "wetted_material"
    if any(w in k for w in ("process conn", "connection", "flange", "mounting")):
        return "process_connection"
    if any(w in k for w in ("enclosure", "protection", "housing", "head", "weather")):
        return "enclosure_rating"
    if any(w in k for w in ("series", "construction", "float type", "switch type", "type")):
        return "construction_series"
    if any(w in k for w in ("c to c", "c-c", "center to center", "measuring range", "range", "insertion", "sheath length")):
        return "center_to_center_mm"
    return re.sub(r"[^a-z0-9]+", "_", k).strip("_") or "spec_attr"


def parse_docx_to_ground_truth_ast(
    docx_path: Path,
    canonical_case_id: str,
    known_family_ids: set[str] | None = None,
    gauge_family_ids: set[str] | None = None,
    revision_label: str = "R0",
    *,
    cartridge_dir: Path | None = None,
) -> GroundTruthOfferAST:
    """Pure `.docx` XML AST parser (`word/document.xml`) with zero `src/ -> tools/` upward imports (`CLASH-S7-04`)."""
    eff_known = set(known_family_ids) if known_family_ids is not None else set()
    if not eff_known and cartridge_dir is not None:
        ont_file = Path(cartridge_dir) / "families_ontology.json"
        if ont_file.is_file():
            ont_raw = json.loads(ont_file.read_text(encoding="utf-8"))
            eff_known = {str(f["family_id"]).upper() for f in (ont_raw.get("families") or ())}
        else:
            triage_file = Path(cartridge_dir) / "triage_lexicon_policy.json"
            if triage_file.is_file():
                triage_raw = json.loads(triage_file.read_text(encoding="utf-8"))
                eff_known = {str(x).upper() for x in (triage_raw.get("known_family_codes") or ())}

    eff_gauge = set(gauge_family_ids) if gauge_family_ids is not None else set(_GAUGE_DIMENSIONAL_FAMILIES)

    with zipfile.ZipFile(docx_path, "r") as zf:
        xml_bytes = zf.read("word/document.xml")
    root = ET.fromstring(xml_bytes)
    body = root.find("w:body", _WORD_NS)
    root_iter = list(body) if body is not None else list(root)

    heading_kws = ("level", "gauge", "switch", "transmitter", "indicator", "controller", "spares", "sensor", "paddle", "radar")
    heading_ignore = ("remark", "note", "terms", "we have", "for ")
    model_key_re = re.compile(r"^(?:model\s*no\.?|model|cat\.?\s*no\.?)$", re.IGNORECASE)
    coupled_ctrl_re = re.compile(r"^(?:level\s*(?:controller|indicator)|controller\s*model|indicator\s*model)$", re.IGNORECASE)
    coupled_none_re = re.compile(r"^(?:-+|nil|none|na|n/a|not\s+(?:applicable|required|provided)|without.*)$", re.IGNORECASE)
    specify_subs = ("SPECIFY", "TO BE CONFIRMED", "TBD", "TBC")
    open_val_re = re.compile(r"\bOTHERS?\b", re.IGNORECASE)

    ref_code = f"REF/0{canonical_case_id}"
    # The offer's own reference is the first one printed. Later slash-separated tokens (a
    # standard such as "IS/IEC-60079", a drawing number in a table cell) must not replace it.
    ref_code_found = False
    current_label = "A"
    current_heading = ""
    items: list[GroundTruthItemAST] = []

    for elem in root_iter:
        tag = elem.tag.split("}")[-1]
        if tag == "p":
            txt = "".join(t.text for t in elem.findall(".//w:t", _WORD_NS) if t.text).strip()
            if not txt:
                continue
            ref_hits = re.findall(r"[A-Z]{2,8}/[A-Za-z0-9/\-]+", txt)
            if ref_hits and not ref_code_found:
                ref_code = ref_hits[0]
                ref_code_found = True
            m_lbl = re.match(r"^([A-Z]\d?)\s*[\)\.]\s*(.+)$", txt)
            if m_lbl:
                current_label = m_lbl.group(1).upper()
                current_heading = m_lbl.group(2).strip()
            elif any(w in txt.lower() for w in heading_kws) and not txt.lower().startswith(heading_ignore):
                current_heading = txt
        elif tag == "tbl":
            rows: list[list[str]] = []
            for tr in elem.findall(".//w:tr", _WORD_NS):
                cells: list[str] = []
                for tc in tr.findall(".//w:tc", _WORD_NS):
                    c_txt = " ".join(
                        "".join(t.text for t in p.findall(".//w:t", _WORD_NS) if t.text).strip()
                        for p in tc.findall(".//w:p", _WORD_NS)
                    ).strip()
                    cells.append(c_txt)
                    ref_hits = re.findall(r"[A-Z]{2,8}/[A-Za-z0-9/\-]+", c_txt)
                    if ref_hits and not ref_code_found:
                        ref_code = ref_hits[0]
                        ref_code_found = True
                if any(cells):
                    rows.append(cells)

            if not rows:
                continue

            model_code: str | None = None
            kv_pairs: list[tuple[str, str]] = []
            schedule_tag_count = 0
            derived_dims: dict[str, int] = {}

            for r in rows:
                non_empty = [c.strip() for c in r if c.strip() and c.strip() != ":"]
                if not non_empty:
                    continue
                k0 = non_empty[0]
                if model_key_re.match(k0) and len(non_empty) >= 2:
                    if model_code is None:
                        model_code = non_empty[1]
                    else:
                        kv_pairs.append((k0, non_empty[1]))
                elif coupled_ctrl_re.match(k0) and len(non_empty) >= 2:
                    ctrl_val = non_empty[1].strip()
                    ctrl_tokens = [
                        t.upper()
                        for t in re.split(r"[\s\-–_/]+", re.sub(r"[\u2010-\u2015\u2212]", "-", ctrl_val))
                        if t
                    ]
                    if ctrl_val and not coupled_none_re.match(ctrl_val) and any(
                        t in eff_known for t in ctrl_tokens[:2]
                    ):
                        if model_code is None:
                            model_code = ctrl_val
                        elif " X " not in model_code.upper():
                            model_code = f"{model_code} X {ctrl_val}"
                    else:
                        kv_pairs.append((k0, ctrl_val))
                elif len(non_empty) >= 2:
                    kv_pairs.append((k0, non_empty[1]))
                    k_low = k0.lower()
                    v_str = " ".join(non_empty[1:])
                    m_num = re.search(r"\b(\d{3,5})\s*(?:mm)?\b", v_str, re.I)
                    if m_num:
                        mm_val = int(m_num.group(1))
                        if "visibility" in k_low:
                            derived_dims["visibility_mm"] = mm_val
                        elif "overall" in k_low:
                            derived_dims["overall_length_mm"] = mm_val
                        elif any(p in k_low for p in ("c to c", "c-c", "centre", "center")):
                            derived_dims["center_to_center_mm"] = mm_val
                    if re.match(r"^\d+$", k0) and len(non_empty) >= 3:
                        schedule_tag_count += 1

            if model_code is not None:
                fam_id = _infer_exact_gt_family_id(model_code, current_heading, eff_known)
                norm_code = MultiWarrantUATOracle.normalize_model_code(model_code)
                explicit_slots: dict[str, str] = {}
                specify_slots: list[str] = []
                open_o_slots: list[str] = []

                for raw_k, raw_v in kv_pairs:
                    slot_key = _canonicalize_gt_spec_key(raw_k)
                    v_clean = raw_v.strip()
                    if not v_clean:
                        continue
                    if any(sub in v_clean.upper() for sub in specify_subs):
                        if slot_key not in specify_slots:
                            specify_slots.append(slot_key)
                    else:
                        explicit_slots.setdefault(slot_key, v_clean)
                        if open_val_re.search(v_clean) and slot_key not in open_o_slots:
                            open_o_slots.append(slot_key)

                if (
                    "center_to_center_mm" in derived_dims
                    and "visibility_mm" not in derived_dims
                    and fam_id in eff_gauge
                ):
                    cc_val = derived_dims["center_to_center_mm"]
                    if cc_val > 200:
                        derived_dims["visibility_mm"] = cc_val - 150

                lbl = current_label
                if any(it.item_label == lbl for it in items):
                    lbl = f"{current_label}{len(items) + 1}"

                items.append(
                    GroundTruthItemAST(
                        item_label=lbl,
                        family_id=fam_id,
                        raw_model_code=model_code,
                        normalized_model_code=norm_code,
                        explicit_slot_tokens=explicit_slots,
                        abstained_specify_slots=tuple(specify_slots),
                        open_world_o_slots=tuple(open_o_slots),
                        schedule_tag_count=max(1, schedule_tag_count),
                        derived_dimensions_mm=derived_dims,
                    )
                )

    if not items:
        full_text = " ".join(t.text for t in root.findall(".//w:t", _WORD_NS) if t.text)
        m_prose_mc = re.search(
            r"\bModel(?:\s*No\.?)?\s*[:\-–]\s*([A-Za-z]{2,10}\s*[-–]\s*[A-Za-z0-9\-–\s]{2,30})",
            full_text,
            flags=re.IGNORECASE,
        )
        if m_prose_mc:
            real_mc = m_prose_mc.group(1).strip()
            fam_id = _infer_exact_gt_family_id(real_mc, current_heading or full_text, eff_known)
            items.append(
                GroundTruthItemAST(
                    item_label="A",
                    family_id=fam_id,
                    raw_model_code=real_mc,
                    normalized_model_code=MultiWarrantUATOracle.normalize_model_code(real_mc),
                    explicit_slot_tokens={},
                    abstained_specify_slots=(),
                    open_world_o_slots=(),
                    schedule_tag_count=1,
                    derived_dimensions_mm={},
                )
            )
        else:
            fam_id = _infer_exact_gt_family_id("", current_heading or full_text, eff_known)
            items.append(
                GroundTruthItemAST(
                    item_label="A",
                    family_id=fam_id,
                    raw_model_code="UNSPECIFIED_IN_SPARES_OR_PROSE_OFFER",
                    normalized_model_code="UNSPECIFIED_IN_SPARES_OR_PROSE_OFFER",
                    explicit_slot_tokens={},
                    abstained_specify_slots=("model_code",),
                    open_world_o_slots=(),
                    schedule_tag_count=1,
                    derived_dimensions_mm={},
                )
            )

    return GroundTruthOfferAST(
        canonical_case_id=canonical_case_id,
        revision_label=revision_label,
        source_docx_filename=docx_path.name,
        quote_reference_no=ref_code,
        items=tuple(items),
    )


class HoldoutVaultAccessError(PermissionError):
    """Raised when a caller in DEV_TUNING mode attempts to inspect per-item BLIND_HOLDOUT_30 ground truth."""


class HoldoutVaultGuard:
    """Enforces INV-5.6 / Law C-21 / Wall-5 blind holdout isolation during development waves."""

    def __init__(self, split_manifest_path: Path | None = None) -> None:
        if split_manifest_path is None:
            import os

            if any(os.environ.get(marker, "").strip() for marker in CLOUD_ENV_MARKERS):
                raise FileNotFoundError(
                    "WALL5_SPLIT_MANIFEST_MISSING: Fail-closed in cloud runtime — explicit split_manifest_path is required."
                )
            raw_app_env = os.environ.get("APP_ENV", "").strip().lower()
            if raw_app_env and raw_app_env not in NON_CLOUD_APP_ENVS:
                raise FileNotFoundError(
                    "WALL5_SPLIT_MANIFEST_MISSING: Fail-closed — explicit split_manifest_path is required."
                )
            cartridges_root = Path(__file__).resolve().parents[4] / "cartridges"
            candidates = (
                sorted(cartridges_root.glob("*/evaluation_split_manifest.json"))
                if cartridges_root.is_dir()
                else []
            )
            if len(candidates) != 1:
                raise FileNotFoundError(
                    "WALL5_SPLIT_MANIFEST_MISSING: Fail-closed — explicit split_manifest_path is required."
                )
            manifest_path = candidates[0]
        else:
            manifest_path = Path(split_manifest_path)
            if not manifest_path.is_file():
                raise FileNotFoundError(
                    f"WALL5_SPLIT_MANIFEST_MISSING: Fail-closed — '{manifest_path}' does not exist."
                )
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        self._dev_55: frozenset[str] = frozenset(str(x) for x in data.get("dev_55_case_ids", ()))
        self._holdout_30: frozenset[str] = frozenset(str(x) for x in data.get("blind_holdout_30_case_ids", ()))
        self._unpaired_15: frozenset[str] = frozenset(str(x) for x in data.get("unpaired_archive_15_case_ids", ()))
        self._case_partitions: dict[str, str] = {
            str(k).upper(): str(v) for k, v in (data.get("case_partitions") or {}).items()
        }

    def get_partition(self, canonical_case_id: str) -> EvalSplitPartition:
        norm = re.sub(r"^0+", "", canonical_case_id.strip().upper())
        part = self._case_partitions.get(norm)
        if not part:
            m_base = _GENERIC_CASE_REV_RE.match(norm)
            if m_base:
                part = self._case_partitions.get(m_base.group(1))
        if not part:
            stems = extract_all_case_stems(canonical_case_id)
            if stems & self._holdout_30:
                return EvalSplitPartition.BLIND_HOLDOUT_30
            if stems & self._unpaired_15:
                return EvalSplitPartition.UNPAIRED_ARCHIVE_15
            if len(stems) == 1 and stems.issubset(self._dev_55):
                return EvalSplitPartition.DEV_55
        if part:
            return EvalSplitPartition(part)
        return EvalSplitPartition.LIVE_PRODUCTION

    def assert_archive_mining_allowed(self, archive_path_or_id: str) -> str:
        """Default-deny positive-allowlist fence for DEV_MINING mode (`0` holdout bytes read)."""
        try:
            return assert_archive_path_allowed_for_dev_mining(
                archive_path_or_id,
                dev_55_ids=self._dev_55,
                blind_holdout_30_ids=self._holdout_30,
                unpaired_15_ids=self._unpaired_15,
            )
        except HoldoutPartitionAccessDeniedError as exc:
            raise HoldoutVaultAccessError(str(exc)) from exc

    def assert_item_inspection_allowed(self, canonical_case_id: str, evaluation_mode: str = "RELEASE_GATE") -> None:
        """Blocks per-item answer-key inspection on BLIND_HOLDOUT_30 in DEV_TUNING and non-DEV_55 in DEV_MINING."""
        mode_up = evaluation_mode.strip().upper()
        if mode_up == "DEV_MINING":
            self.assert_archive_mining_allowed(canonical_case_id)
            return
        part = self.get_partition(canonical_case_id)
        if part == EvalSplitPartition.BLIND_HOLDOUT_30 and mode_up == "DEV_TUNING":
            raise HoldoutVaultAccessError(
                f"INV-5.6 HoldoutVaultGuard: Per-item ground-truth inspection of BLIND_HOLDOUT_30 case "
                f"'{canonical_case_id}' is blocked in DEV_TUNING mode."
            )

    def sanitize_scorecard_for_mode(
        self,
        scorecard: CaseUATScorecard,
        evaluation_mode: str = "RELEASE_GATE",
    ) -> CaseUATScorecard:
        """Masks per-item ground_truth_model_code on BLIND_HOLDOUT_30 when mode == 'DEV_TUNING'."""
        if (
            scorecard.eval_partition == EvalSplitPartition.BLIND_HOLDOUT_30.value
            and evaluation_mode.upper() == "DEV_TUNING"
        ):
            masked_items = tuple(
                replace(
                    it,
                    ground_truth_model_code="[MASKED_BLIND_HOLDOUT_30]",
                    diagnostic_notes=("BLIND_HOLDOUT_30 item details masked in DEV_TUNING mode.",),
                )
                for it in scorecard.item_scorecards
            )
            return replace(scorecard, item_scorecards=masked_items)
        return scorecard


class AirlockedGroundTruthDocxAstAdapter(GroundTruthOfferParserPort):
    """Airlocked Ground-Truth `.docx` AST Parser & Pre-Indexed Cartridge Reader."""

    def __init__(
        self,
        cartridge_dir: Path | None = None,
        enquiries_dir: Path | None = None,
        evaluation_mode: str = "RELEASE_GATE",
        raw_gt_override: Mapping[str, JsonValue] | None = None,
        blind_holdout_vault_path: Path | None = None,
    ) -> None:
        self._cartridge_dir = discover_active_cartridge_dir(cartridge_dir)
        resolved_enq = enquiries_dir if enquiries_dir is not None else DEFAULT_ENQUIRIES_DIR
        if resolved_enq is not None:
            _assert_path_not_holdout_or_local_corpus(resolved_enq, evaluation_mode)
        self._enquiries_dir: Path | None = resolved_enq
        self._evaluation_mode = evaluation_mode
        self._holdout_guard = HoldoutVaultGuard(self._cartridge_dir / "evaluation_split_manifest.json")

        if raw_gt_override is not None:
            raw_gt: Mapping[str, JsonValue] = raw_gt_override
        else:
            gt_json_path = self._cartridge_dir / "ground_truth_offers_ast.json"
            merged_gt: dict[str, JsonValue] = (
                json.loads(gt_json_path.read_text(encoding="utf-8")) if gt_json_path.is_file() else {}
            )
            mode_up = (self._evaluation_mode or "").strip().upper()
            if mode_up == "RELEASE_GATE" and blind_holdout_vault_path is not None:
                vault_path = Path(blind_holdout_vault_path)
                if vault_path.is_file():
                    vault_doc = json.loads(vault_path.read_text(encoding="utf-8"))
                    raw_m_offers = merged_gt.get("offers")
                    merged_offers: dict[str, JsonValue] = (
                        dict(raw_m_offers) if isinstance(raw_m_offers, Mapping) else {}
                    )
                    raw_v_offers = vault_doc.get("offers")
                    if isinstance(raw_v_offers, Mapping):
                        merged_offers.update(raw_v_offers)
                    raw_m_paired = merged_gt.get("paired_base_case_ids")
                    raw_v_paired = vault_doc.get("blind_holdout_30_case_ids")
                    merged_paired = sorted(
                        {str(x) for x in (raw_m_paired if isinstance(raw_m_paired, list) else ())}
                        | {str(x) for x in (raw_v_paired if isinstance(raw_v_paired, list) else ())}
                    )
                    merged_gt = {
                        **merged_gt,
                        "paired_base_case_ids": list(merged_paired),
                        "offers": merged_offers,
                    }
            raw_gt = merged_gt

        raw_paired_ids = raw_gt.get("paired_base_case_ids")
        self._paired_base_ids: tuple[str, ...] = tuple(
            str(x) for x in (raw_paired_ids if isinstance(raw_paired_ids, list) else ())
        )

        self._offers_by_id: dict[str, GroundTruthOfferAST] = {}
        raw_offers = raw_gt.get("offers")
        if isinstance(raw_offers, Mapping):
            for cid, entry in raw_offers.items():
                if not isinstance(entry, Mapping):
                    continue
                raw_items = entry.get("items")
                items = tuple(
                    GroundTruthItemAST(
                        item_label=str(it["item_label"]),
                        family_id=str(it["family_id"]),
                        raw_model_code=str(it["raw_model_code"]),
                        normalized_model_code=str(it["normalized_model_code"]),
                        explicit_slot_tokens={
                            str(k): str(v) for k, v in (dict(it.get("explicit_slot_tokens") or {})).items()
                        },
                        abstained_specify_slots=tuple(str(x) for x in (it.get("abstained_specify_slots") or ())),
                        open_world_o_slots=tuple(str(x) for x in (it.get("open_world_o_slots") or ())),
                        schedule_tag_count=int(it.get("schedule_tag_count", 1)),
                        derived_dimensions_mm={
                            str(k): int(v) for k, v in (dict(it.get("derived_dimensions_mm") or {})).items()
                        },
                    )
                    for it in (raw_items if isinstance(raw_items, list) else ())
                    if isinstance(it, Mapping)
                )
                self._offers_by_id[str(cid).upper()] = GroundTruthOfferAST(
                    canonical_case_id=str(entry["canonical_case_id"]),
                    revision_label=str(entry["revision_label"]),
                    source_docx_filename=str(entry["source_docx_filename"]),
                    quote_reference_no=str(entry["quote_reference_no"]),
                    items=items,
                )

    @property
    def holdout_guard(self) -> HoldoutVaultGuard:
        return self._holdout_guard

    def parse_ground_truth_case(self, canonical_case_id: str) -> GroundTruthOfferAST | None:
        norm = re.sub(r"^0+", "", canonical_case_id.strip().upper())
        self._holdout_guard.assert_item_inspection_allowed(norm, self._evaluation_mode)

        if norm in self._offers_by_id:
            return self._offers_by_id[norm]

        if self._enquiries_dir is None:
            return None
        _assert_path_not_holdout_or_local_corpus(self._enquiries_dir, self._evaluation_mode)
        candidate_docx = self._enquiries_dir / f"{norm}.docx"
        if candidate_docx.exists():
            m = _GENERIC_CASE_REV_RE.match(norm)
            rev = m.group(2) if (m and m.group(2)) else "R0"
            return parse_docx_to_ground_truth_ast(
                candidate_docx,
                canonical_case_id=norm,
                revision_label=rev,
                cartridge_dir=self._cartridge_dir,
            )
        return None

    def list_paired_ground_truth_case_ids(self, partition_filter: str | None = None) -> tuple[str, ...]:
        if partition_filter is None:
            return self._paired_base_ids
        p_norm = partition_filter.strip().upper()
        return tuple(
            cid
            for cid in self._paired_base_ids
            if self._holdout_guard.get_partition(cid).value.upper() == p_norm
        )

    def evaluate_case_uat_if_available(self, canonical_case_id: str) -> CaseUATScorecard | None:
        _ = canonical_case_id
        return None


async def load_airlocked_parser_from_blob_or_local(
    blob_vault: CatalogBlobVaultPort | None,
    *,
    cartridge_dir: Path | None = None,
    evaluation_mode: str = "RELEASE_GATE",
    require_blob: bool = False,
    dev55_blob_name: str | None = None,
    holdout30_blob_name: str | None = None,
    tenant_id: UUID | str | None = None,
) -> AirlockedGroundTruthDocxAstAdapter:
    """Loads `DEV_55` (`eval-dev55-vault`) + `BLIND_HOLDOUT_30` (`eval-blind-holdout-vault`) inside `id-canary-holdout`."""
    eff_dir = discover_active_cartridge_dir(cartridge_dir)
    local_gt = eff_dir / "ground_truth_offers_ast.json"
    if not require_blob and local_gt.is_file():
        return AirlockedGroundTruthDocxAstAdapter(cartridge_dir=eff_dir, evaluation_mode=evaluation_mode)

    if blob_vault is None:
        raise FileNotFoundError(
            "AIRLOCKED_HOLDOUT_BLOB_VAULT_MISSING: ground_truth_offers_ast.json is absent (.dockerignore) "
            "and no CatalogBlobVaultPort was provided!"
        )

    prefix = f"{tenant_id}/" if tenant_id is not None else ""

    async def _read_first_json(container_name: str, candidates: tuple[str, ...]) -> dict[str, JsonValue]:
        last_err: Exception | None = None
        for bname in candidates:
            if not bname:
                continue
            try:
                raw_b = await blob_vault.get_claim_check_bytes(container_name=container_name, blob_name=bname)
                return dict(json.loads(raw_b.decode("utf-8")))
            except FileNotFoundError as exc:
                last_err = exc
        raise FileNotFoundError(
            f"Missing ground-truth AST blob in container '{container_name}' (tried {candidates})."
        ) from last_err

    env_dev = (dev55_blob_name or "").strip()
    env_hold = (holdout30_blob_name or "").strip()
    dev_candidates = (
        env_dev,
        f"{prefix}ground_truth_dev55_ast.json" if prefix else "",
        "ground_truth_dev55_ast.json",
        "ground_truth_offers_ast.json",
    )
    hold_candidates = (
        env_hold,
        f"{prefix}ground_truth_blind_holdout30_ast.json" if prefix else "",
        "ground_truth_blind_holdout30_ast.json",
        "ground_truth_offers_ast.json",
    )
    dev_doc = await _read_first_json("eval-dev55-vault", dev_candidates)
    holdout_doc = await _read_first_json("eval-blind-holdout-vault", hold_candidates)
    merged_ids: list[str] = []
    seen_ids: set[str] = set()
    raw_dev_ids = dev_doc.get("paired_base_case_ids")
    raw_hold_ids = holdout_doc.get("paired_base_case_ids")
    combined_ids = tuple(raw_dev_ids if isinstance(raw_dev_ids, list) else ()) + tuple(
        raw_hold_ids if isinstance(raw_hold_ids, list) else ()
    )
    for cid in combined_ids:
        s_cid = str(cid)
        if s_cid not in seen_ids:
            seen_ids.add(s_cid)
            merged_ids.append(s_cid)

    merged_offers: dict[str, JsonValue] = {}
    raw_dev_offers = dev_doc.get("offers")
    if isinstance(raw_dev_offers, Mapping):
        merged_offers.update(raw_dev_offers)
    raw_hold_offers = holdout_doc.get("offers")
    if isinstance(raw_hold_offers, Mapping):
        merged_offers.update(raw_hold_offers)
    override_payload: JsonObject = {
        "paired_base_case_ids": [str(x) for x in merged_ids],
        "offers": merged_offers,
    }
    return AirlockedGroundTruthDocxAstAdapter(
        cartridge_dir=eff_dir,
        evaluation_mode=evaluation_mode,
        raw_gt_override=override_payload,
    )


AirlockedReferenceOfferDocxParser = AirlockedGroundTruthDocxAstAdapter
BlindHoldoutLeakageGuard = HoldoutVaultGuard

__all__ = [
    "AirlockedGroundTruthDocxAstAdapter",
    "AirlockedReferenceOfferDocxParser",
    "BlindHoldoutLeakageGuard",
    "DEFAULT_ENQUIRIES_DIR",
    "HoldoutVaultAccessError",
    "HoldoutVaultGuard",
    "load_airlocked_parser_from_blob_or_local",
    "parse_docx_to_ground_truth_ast",
]
