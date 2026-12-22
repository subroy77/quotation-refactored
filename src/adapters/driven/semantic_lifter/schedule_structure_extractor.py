"""Post-Gate-0 Schedule Structure, Dual-Grammar Tag, Multi-Length & Lineage Extractor (`Q-DS-08`, `D-08 § 2.4`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1: Deterministic Cartridge-Driven Extractor]
- Is It a Sidecar?: NO (`0` sidecars, `0` hardcoded tenant literals, `0` DB write handles).

Hardened Invariants:
1. Strict 3-Set `P-15` Buyer-Demand allowlist (`ADMIT_TECHNICAL_EVIDENCE`, `CHIRAL_TURNAROUND_SCHEDULE` [redacted URI only!],
   `ADMIT_BUYER_ANNOTATED_REVISION` + `NOT_REQUIRED`/`VERIFIED_ADMITTED`) raising `Wall1QuarantineBypassError` BEFORE blob read.
2. Uncapped dense `LexoRank` line emission (`0` `max_tags=12` or `max_qty=50` truncation!).
3. Dual-grammar ISA + KKS tag extraction with declarative non-tag standard exclusions (`SS 316L`, `PN 16`, `RS485`, etc.).
4. Multi-length line expansion (`150/200/300 mm x 2 ea`), multiplicative tank counts (`5 tanks x 2 = 10`),
   mutually exclusive `Option A vs B` (`MUTUALLY_EXCLUSIVE_XOR`), cross-enquiry lineage (`CrossEnquiryLineageRef`),
   and verbal sales assertion receipts (`UNVERIFIED_VERBAL_AMBER`, `requires_offer_disclosure=True`).
"""

from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import re
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

from src.adapters.driven.cartridge_store.catalog_cartridge_adapter import (
    discover_active_cartridge_dir,
)
from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    PostOcrVerificationState,
)
from src.core.ports.driven.deontic_compliance_ports import (
    ALLOWED_COMPLIANCE_AIRLOCK_DISPOSITIONS,
    ALLOWED_POST_OCR_STATES,
)
from src.core.ports.driven.pdf_sandbox_ports import SandboxedMediaParserPort
from src.core.ports.driven.platform_vault_finops_worm_ports import CatalogBlobVaultPort
from src.core.ports.driven.schedule_quotient_ports import ScheduleStructureExtractorPort
from src.core.shared_kernel.constitutional_walls import Wall1QuarantineBypassError
from src.core.shared_kernel.primitives import LexoRank, TenantId
from src.core.shared_kernel.schedule_quotient_models import (
    CrossEnquiryLineageRef,
    CrossEnquiryRelationshipKind,
    NormalizedRequirementLine,
    QuantityUnitKind,
    VerbalAssertionStatus,
    VerbalSalesAssertionReceipt,
)
from src.core.shared_kernel.scope_routing_models import (
    LineScopeDisposition,
    OptionSelectionMode,
)

DEFAULT_SANITIZED_CONTAINER: str = "demand-rfq-sanitized"

# Generic engineering grammar defaults (overridden declaratively by Cartridge runtime_policies.json!)
_DEFAULT_ISA_TAG_REGEX: str = (
    r"\b(?:\d{1,3}-)?(?:LT|LG|LI|LIT|LS|LSL|LSH|LSLL|LSHH|LIC|SG|FS|FSL|FSH|TW|PT|PG|PI|TT|TG|FT|FE)-[A-Z0-9-]{2,14}\b"
)
_DEFAULT_KKS_TAG_REGEX: str = (
    r"\b\d{1,2}[A-Z]{2,3}\d{2}[A-Z]{2}\d{3}(?:[A-Z]\d?)?\b"
)
_DEFAULT_NON_TAG_EXCLUSION_REGEX: str = (
    r"^(?:SS[\s\-]?316L?|SS[\s\-]?304L?|CS[\s\-]?A105|PN[\s\-]?\d+|DN[\s\-]?\d+|RS[\s\-]?485|RS[\s\-]?232|"
    r"ISO[\s\-]?\d+|DIN[\s\-]?\d+|ASTM[\s\-]?[A-Z]?\d+|ASME[\s\-]?[A-Z]?\d+|ANSI[\s\-]?\d+|API[\s\-]?\d+|"
    r"IP[\s\-]?\d{2}|IS[\s\-]?\d+|BS[\s\-]?\d+|EN[\s\-]?\d+)$"
)
_DEFAULT_MULTI_LENGTH_RE: str = (
    r"(?i)\b(\d{2,5}(?:\s*/\s*\d{2,5}){1,12})\s*(mm|cm|m)\b"
)
_DEFAULT_TANK_MULTIPLIER_RE: str = (
    r"(?i)\b(\d{1,3})\s*(?:tanks?|vessels?|silos?|boilers?|drums?|chambers?)\s*"
    r"(?:x|×|with|,|\s+having\s+)\s*(\d{1,3})\s*(?:nos?\.?|ea(?:ch)?|units?|switches?|gauges?|transmitters?)?"
    r"(?:\s*(?:/|per)\s*(?:tank|vessel|silo|boiler|drum|chamber)|\s+each)?"
)
_DEFAULT_QTY_RE: str = (
    r"(?i)(?:\b(?:qty|quantity|nos?\.?|ea(?:ch)?|units?)\s*[:=\-]?\s*(\d{1,5})\b|"
    r"\b(\d{1,5})\s*(?:nos?\.?|ea(?:ch)?|units?|pcs)\b|\bx\s*(\d{1,5})\s*(?:ea(?:ch)?|nos?\.?)?\b)"
)
_DEFAULT_OPTION_XOR_RE: str = (
    r"(?i)\b(?:option\s*([A-Z0-9]+)|alt(?:ernative)?\s*([A-Z0-9]+)|either\s+.+?\s+or\s+)\b"
)
_DEFAULT_LINEAGE_RE: str = (
    r"(?i)\b(supersedes|replaces|repeat\s+order|prior\s+quote|ref(?:erence)?\s+prior)\b"
    r"[^\n.;]{0,40}?\b([A-Z]{2,6}[-/][A-Z0-9/_-]{3,24}|\b(?:ENQ|QTN|PO|WO)[-_/\s]?[0-9A-Z]{3,16})\b"
    r"(?:[^\n.;]{0,16}\b(R\d+)\b)?"
)
_DEFAULT_VERBAL_RE: str = (
    r"(?i)\b(as\s+discussed\s+(?:over\s+)?(?:phone|call|telecon)|verbally\s+confirmed|telecon\s+with|phone\s+confirmation)\b"
)


def _split_sanitized_uri(uri: str, *, default_container: str) -> tuple[str, str]:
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


def _load_schedule_extraction_policies(cartridge_dir: Path | None = None) -> dict[str, Any]:
    c_dir = cartridge_dir or discover_active_cartridge_dir()
    pol_path = c_dir / "runtime_policies.json"
    if not pol_path.is_file():
        return {}
    return dict(json.loads(pol_path.read_text(encoding="utf-8")))


class ScheduleStructureExtractorAdapter(ScheduleStructureExtractorPort):
    """Single-mode production `ScheduleStructureExtractorPort` driven by active Cartridge policies (`Q-DS-08`)."""

    def __init__(
        self,
        *,
        blob_vault: CatalogBlobVaultPort,
        sandbox_parser: SandboxedMediaParserPort,
        cartridge_dir: Path | None = None,
        runtime_policies: dict[str, Any] | None = None,
        default_container: str = DEFAULT_SANITIZED_CONTAINER,
    ) -> None:
        if blob_vault is None:
            raise ValueError("SCHEDULE_BLOB_VAULT_REQUIRED: bound CatalogBlobVaultPort is required.")
        if sandbox_parser is None:
            raise ValueError("SCHEDULE_SANDBOX_PARSER_REQUIRED: bound SandboxedMediaParserPort is required.")
        self._blob_vault = blob_vault
        self._sandbox_parser = sandbox_parser
        self._default_container = default_container

        pol_root = runtime_policies if runtime_policies is not None else _load_schedule_extraction_policies(cartridge_dir)
        rrf = dict(pol_root.get("retrieval_rrf_policy") or {})
        tag_pol = dict(rrf.get("tag_extraction_policy") or {})
        sched_limits = dict(pol_root.get("schedule_limits_policy") or {})

        self._isa_re = re.compile(
            str(tag_pol.get("isa_tag_regex") or rrf.get("tag_number_regex") or _DEFAULT_ISA_TAG_REGEX)
        )
        self._kks_re = re.compile(str(tag_pol.get("kks_tag_regex") or _DEFAULT_KKS_TAG_REGEX))
        self._excl_re = re.compile(
            str(tag_pol.get("non_tag_standard_exclusion_regex") or _DEFAULT_NON_TAG_EXCLUSION_REGEX),
            re.IGNORECASE,
        )
        self._multi_len_re = re.compile(str(rrf.get("multi_length_split_regex") or _DEFAULT_MULTI_LENGTH_RE))
        self._tank_mult_re = re.compile(str(rrf.get("tank_multiplier_regex") or _DEFAULT_TANK_MULTIPLIER_RE))
        self._qty_re = re.compile(str(rrf.get("schedule_quantity_regex") or _DEFAULT_QTY_RE))
        self._option_xor_re = re.compile(str(rrf.get("option_xor_cue_regex") or _DEFAULT_OPTION_XOR_RE))
        self._lineage_re = re.compile(str(rrf.get("cross_enquiry_ref_regex") or _DEFAULT_LINEAGE_RE))
        self._verbal_re = re.compile(str(rrf.get("verbal_assertion_cue_regex") or _DEFAULT_VERBAL_RE))
        self._max_line_qty = max(1, int(sched_limits.get("max_line_item_qty") or 10_000))

    def _extract_tags_from_line(self, line_text: str) -> list[str]:
        upper = line_text.upper()
        found: list[str] = []
        seen: set[str] = set()
        for pat in (self._isa_re, self._kks_re):
            for m in pat.finditer(upper):
                tok = m.group(0).strip()
                if not tok or tok in seen:
                    continue
                if self._excl_re.fullmatch(tok):
                    continue
                seen.add(tok)
                found.append(tok)
        return found

    def _extract_line_quantity(self, line_text: str) -> tuple[Decimal, str | None]:
        # 1. Multiplicative tank/vessel count (e.g., "5 tanks x 2 switches per tank" -> 10)
        tm = self._tank_mult_re.search(line_text)
        if tm:
            a = int(tm.group(1))
            b = int(tm.group(2))
            prod = a * b
            if 1 <= prod <= self._max_line_qty:
                return (Decimal(prod), f"{a} * {b} = {prod}")

        # 2. Explicit discrete quantity
        qm = self._qty_re.search(line_text)
        if qm:
            raw_digits = next((g for g in qm.groups() if g and g.isdigit()), None)
            if raw_digits is not None:
                q_int = int(raw_digits)
                if 1 <= q_int <= self._max_line_qty:
                    return (Decimal(q_int), None)

        return (Decimal("1"), None)

    def extract_from_text_rows(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        rows: tuple[tuple[str, str], ...],
    ) -> tuple[
        tuple[NormalizedRequirementLine, ...],
        tuple[CrossEnquiryLineageRef, ...],
        tuple[VerbalSalesAssertionReceipt, ...],
    ]:
        """Pure deterministic schedule extraction over `(source_locator, normalized_text)` rows."""
        req_lines: list[NormalizedRequirementLine] = []
        lineage_refs: list[CrossEnquiryLineageRef] = []
        verbal_receipts: list[VerbalSalesAssertionReceipt] = []
        seen_lineage_keys: set[tuple[str, str | None]] = set()
        lexo_counter = 0

        for row_idx, (locator, text) in enumerate(rows, start=1):
            stripped = text.strip()
            if not stripped:
                continue

            # 1. Cross-enquiry lineage extraction
            for lm in self._lineage_re.finditer(stripped):
                cue_low = lm.group(1).lower()
                prior_ref = lm.group(2).strip().upper()
                prior_rev = lm.group(3).upper() if lm.group(3) else None
                key = (prior_ref, prior_rev)
                if key in seen_lineage_keys:
                    continue
                seen_lineage_keys.add(key)
                if "repeat" in cue_low:
                    rel_kind = CrossEnquiryRelationshipKind.REPEAT_ORDER_REF
                elif "supersede" in cue_low or "replace" in cue_low:
                    rel_kind = CrossEnquiryRelationshipKind.SUPERSEDES_PRIOR_ENQUIRY
                else:
                    rel_kind = CrossEnquiryRelationshipKind.DERIVED_FROM_PRIOR_QUOTE
                lineage_refs.append(
                    CrossEnquiryLineageRef(
                        tenant_id=tenant_id,
                        partner_profile_id=None,
                        prior_enquiry_ref=prior_ref,
                        prior_revision_tag=prior_rev,
                        relationship_kind=rel_kind,
                        source_citation_id=locator,
                    )
                )

            # 2. Verbal sales assertion extraction (NEVER silent truth -> UNVERIFIED_VERBAL_AMBER!)
            vm = self._verbal_re.search(stripped)
            if vm:
                assertion_uuid = uuid5(
                    NAMESPACE_URL,
                    f"verbal:{tenant_id.value}:{quote_case_uuid}:{revision_label}:{locator}:{stripped[:120]}",
                )
                verbal_receipts.append(
                    VerbalSalesAssertionReceipt(
                        assertion_id=assertion_uuid,
                        asserted_field="BUYER_TECHNICAL_REQUIREMENT",
                        asserted_value=stripped[:240],
                        speaker_or_email_ref=locator,
                        status=VerbalAssertionStatus.UNVERIFIED_VERBAL_AMBER,
                        promoted_authority_tier=None,
                        verified_by_principal_oid=None,
                        requires_offer_disclosure=True,
                    )
                )

            # 3. Option XOR mode detection
            opt_match = self._option_xor_re.search(stripped)
            if opt_match:
                opt_mode = OptionSelectionMode.MUTUALLY_EXCLUSIVE_XOR
                opt_group_id: str | None = f"OPT-GRP-{quote_case_uuid.hex[:8]}"
            else:
                opt_mode = OptionSelectionMode.MANDATORY
                opt_group_id = None

            tags = self._extract_tags_from_line(stripped)
            qty_dec, qty_expr = self._extract_line_quantity(stripped)
            ml_match = self._multi_len_re.search(stripped)

            # 4. Multi-length expansion (e.g., "150/200/300 mm x 2 ea" -> 3 distinct child lines)
            if ml_match:
                lengths = [part.strip() for part in ml_match.group(1).split("/") if part.strip()]
                unit_lbl = ml_match.group(2).lower()
                parent_tag = tags[0] if tags else f"ITEM-{row_idx:03d}"
                parent_uuid = uuid5(
                    NAMESPACE_URL,
                    f"parent:{tenant_id.value}:{quote_case_uuid}:{revision_label}:{row_idx}:{parent_tag}",
                )
                for l_idx, length_val in enumerate(lengths, start=1):
                    lexo_counter += 1
                    child_tag = f"{parent_tag}-{length_val}{unit_lbl}"
                    child_uuid = uuid5(
                        NAMESPACE_URL,
                        f"child:{parent_uuid}:{l_idx}:{length_val}{unit_lbl}",
                    )
                    req_lines.append(
                        NormalizedRequirementLine(
                            line_uuid=child_uuid,
                            lexo_rank=LexoRank(f"{lexo_counter:06d}.{l_idx:02d}"),
                            raw_tag_label=child_tag,
                            expanded_from_parent_line_uuid=parent_uuid,
                            quantity=qty_dec,
                            quantity_unit_kind=QuantityUnitKind.DISCRETE_INTEGER_COUNT,
                            unit_of_measure="EA",
                            quantity_derivation_expr=(
                                f"multi_length_split:{length_val}{unit_lbl}"
                                + (f"; {qty_expr}" if qty_expr else "")
                            ),
                            option_group_id=opt_group_id,
                            option_selection_mode=opt_mode,
                            functional_group_id=f"FG-{row_idx:03d}",
                            scope_disposition=LineScopeDisposition.IN_HOUSE_CATALOG,
                            source_span_ids=(locator,),
                        )
                    )
                continue

            # 5. Standard tag-bearing lines (uncapped!) or quantity/option-bearing untagged line
            if tags:
                for t_idx, tag_lbl in enumerate(tags, start=1):
                    lexo_counter += 1
                    # If multiple tags share one row without tank multiplier, each tag gets qty=1 unless explicit per-tag qty
                    eff_qty = qty_dec if (len(tags) == 1 or qty_expr is not None) else Decimal("1")
                    line_uuid = uuid5(
                        NAMESPACE_URL,
                        f"line:{tenant_id.value}:{quote_case_uuid}:{revision_label}:{row_idx}:{t_idx}:{tag_lbl}",
                    )
                    req_lines.append(
                        NormalizedRequirementLine(
                            line_uuid=line_uuid,
                            lexo_rank=LexoRank(f"{lexo_counter:06d}"),
                            raw_tag_label=tag_lbl,
                            expanded_from_parent_line_uuid=None,
                            quantity=eff_qty,
                            quantity_unit_kind=QuantityUnitKind.DISCRETE_INTEGER_COUNT,
                            unit_of_measure="EA",
                            quantity_derivation_expr=qty_expr,
                            option_group_id=opt_group_id,
                            option_selection_mode=opt_mode,
                            functional_group_id=f"FG-{row_idx:03d}",
                            scope_disposition=LineScopeDisposition.IN_HOUSE_CATALOG,
                            source_span_ids=(locator,),
                        )
                    )
            elif qty_expr is not None or opt_group_id is not None:
                lexo_counter += 1
                line_uuid = uuid5(
                    NAMESPACE_URL,
                    f"line:{tenant_id.value}:{quote_case_uuid}:{revision_label}:{row_idx}:UNTAGGED",
                )
                req_lines.append(
                    NormalizedRequirementLine(
                        line_uuid=line_uuid,
                        lexo_rank=LexoRank(f"{lexo_counter:06d}"),
                        raw_tag_label=f"LINE-{row_idx:03d}",
                        expanded_from_parent_line_uuid=None,
                        quantity=qty_dec,
                        quantity_unit_kind=QuantityUnitKind.DISCRETE_INTEGER_COUNT,
                        unit_of_measure="EA",
                        quantity_derivation_expr=qty_expr,
                        option_group_id=opt_group_id,
                        option_selection_mode=opt_mode,
                        functional_group_id=f"FG-{row_idx:03d}",
                        scope_disposition=LineScopeDisposition.IN_HOUSE_CATALOG,
                        source_span_ids=(locator,),
                    )
                )

        return (tuple(req_lines), tuple(lineage_refs), tuple(verbal_receipts))

    async def extract_schedule_structures_async(
        self,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        revision_label: str,
        airlock_disposition: AirlockDisposition,
        post_ocr_state: PostOcrVerificationState,
        sanitized_blob_uri: str,
        pinned_epoch_sha256: str,
    ) -> tuple[
        tuple[NormalizedRequirementLine, ...],
        tuple[CrossEnquiryLineageRef, ...],
        tuple[VerbalSalesAssertionReceipt, ...],
    ]:
        del pinned_epoch_sha256
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_SCHEDULE_EXTRACTION")

        # Strict 3-Set P-15 Buyer-Demand Allowlist BEFORE any blob read or sandbox call!
        if (
            airlock_disposition not in ALLOWED_COMPLIANCE_AIRLOCK_DISPOSITIONS
            or post_ocr_state not in ALLOWED_POST_OCR_STATES
        ):
            raise Wall1QuarantineBypassError(
                f"WALL1_P15_SCHEDULE_BLOCKED: disposition={airlock_disposition.value!r} "
                f"post_ocr_state={post_ocr_state.value!r} not in 3-set buyer-demand allowlist."
            )
        if (
            airlock_disposition is AirlockDisposition.CHIRAL_TURNAROUND_SCHEDULE
            and "/chiral_redacted/" not in sanitized_blob_uri
        ):
            raise Wall1QuarantineBypassError(
                "WALL1_P15_CHIRAL_UNREDACTED_SCHEDULE_URI_BLOCKED: must read from redacted_projection_blob_uri."
            )

        c_name, b_name = _split_sanitized_uri(
            sanitized_blob_uri,
            default_container=self._default_container,
        )
        raw_bytes = await self._blob_vault.get_claim_check_bytes(
            container_name=c_name,
            blob_name=b_name,
            tenant_id=tenant_id.value,
        )

        filename_hint = Path(b_name).name or "schedule.txt"
        rows: list[tuple[str, str]] = []
        if raw_bytes.startswith(b"%PDF") or filename_hint.lower().endswith(".pdf"):
            env_out = await self._sandbox_parser.inspect_or_unlock_pdf_isolated(pdf_bytes=raw_bytes)
            if not env_out.ok or env_out.envelope is None:
                raise RuntimeError(f"SCHEDULE_PDF_ENVELOPE_FAILED:{env_out.diagnostic_code}")
            eff_pdf = env_out.unlocked_pdf_bytes if env_out.unlocked_pdf_bytes is not None else raw_bytes
            n_pages = max(1, env_out.envelope.page_count)
            for start_p in range(1, n_pages + 1, 5):
                batch_idx = tuple(range(start_p, min(n_pages, start_p + 4) + 1))
                r_out = await self._sandbox_parser.render_pdf_units_isolated(
                    pdf_bytes=eff_pdf,
                    unit_indices=batch_idx,
                )
                if not r_out.ok:
                    raise RuntimeError(f"SCHEDULE_PDF_RENDER_FAILED:{r_out.diagnostic_code}")
                for u in r_out.rendered_units:
                    for ln_i, ln in enumerate(u.shielded_native_text.splitlines(), start=1):
                        if ln.strip():
                            rows.append((f"pdf:p{u.unit_index}:l{ln_i}", ln.strip()))
        else:
            parsed = await self._sandbox_parser.parse_structured_document_isolated(
                raw_bytes=raw_bytes,
                filename_hint=filename_hint,
            )
            if not parsed.ok:
                raise RuntimeError(f"SCHEDULE_STRUCTURED_PARSE_FAILED:{parsed.diagnostic_code}")
            for frag in parsed.fragments:
                rows.append((frag.source_locator, frag.normalized_text))

        return self.extract_from_text_rows(
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            rows=tuple(rows),
        )


__all__ = [
    "DEFAULT_SANITIZED_CONTAINER",
    "ScheduleStructureExtractorAdapter",
]
