"""Ring 1 Cartridge-Driven 5-Way Portfolio Scope Router & 100% Input-Tag Conservation Engine (`Q-DS-05`).

Pure Python stdlib + `shared_kernel` symbolic engine (`0` I/O, `0` floats, `0` `math`, `0` `Any`,
`0` tenant/OEM/ISA hardcodes, `0` upward imports into `contexts` or `ports`). Enforces the
conjunctive Post-Gate-0 Wall-1 buyer-demand allowlist (`Wall1QuarantineBypassError`), deterministic
Cartridge-priority routing with calibrated abstention (`requires_engineer_confirmation=True`),
and algebraic `100%` surjective leaf-tag and branch-aware exact `Decimal` quantity conservation.
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
import re
from uuid import UUID

from src.core.shared_kernel.constitutional_walls import Wall1QuarantineBypassError
from src.core.shared_kernel.primitives import TenantId
from src.core.shared_kernel.scope_routing_models import (
    DecomposedTagUnit,
    InputTagIdentity,
    LineScopeDisposition,
    OptionSelectionMode,
    PartnerOemScopeSummary,
    PortfolioScopePolicy,
    PortfolioScopeRule,
    ScopeRoutingDecision,
    SubLineRole,
    TagConservationReport,
    TagConservationStatus,
    TagConservationViolation,
)

ADMITTED_BUYER_DISPOSITIONS: frozenset[str] = frozenset(
    {
        "ADMIT_TECHNICAL_EVIDENCE",
        "CHIRAL_TURNAROUND_SCHEDULE",
        "ADMIT_BUYER_ANNOTATED_REVISION",
    }
)

ADMITTED_POST_OCR_STATES: frozenset[str] = frozenset(
    {
        "NOT_REQUIRED",
        "VERIFIED_ADMITTED",
    }
)

_LEADING_ISA_PREFIX_RE = re.compile(r"\A\s*([A-Za-z]{1,6})(?:[\s\-/_]|\d|\Z)", re.ASCII)
_COMPACT_ALNUM_RE = re.compile(r"[^A-Z0-9]+", re.ASCII)


def _normalize_enum_token(raw: str | None) -> str:
    if raw is None or not isinstance(raw, str):
        return ""
    return raw.strip().upper()


def _extract_isa_prefix(raw_tag_label: str) -> str:
    m = _LEADING_ISA_PREFIX_RE.match(raw_tag_label.strip())
    if m is None:
        return ""
    return m.group(1).upper()


def _matches_phrase_or_word(haystack_upper: str, needle: str) -> bool:
    clean = needle.strip().upper()
    if not clean:
        return False
    if " " in clean or "-" in clean or "/" in clean:
        return clean in haystack_upper
    pattern = re.compile(r"(?<![A-Z0-9])" + re.escape(clean) + r"(?![A-Z0-9])", re.ASCII)
    return pattern.search(haystack_upper) is not None


def _safe_format_rationale(template: str, *, raw_tag_label: str, rule_id: str) -> str:
    clean_tpl = template.strip()
    if not clean_tpl:
        return f"Matched portfolio scope rule {rule_id} for tag {raw_tag_label}."
    rendered = clean_tpl.replace("{tag}", raw_tag_label)
    rendered = rendered.replace("{raw_tag_label}", raw_tag_label)
    rendered = rendered.replace("{rule_id}", rule_id)
    return rendered


def _match_rule_score_bps(
    rule: PortfolioScopeRule,
    *,
    tag_prefix: str,
    raw_tag_upper: str,
    combined_upper: str,
) -> int:
    excluded = {p.strip().upper() for p in rule.excluded_isa_prefixes if p.strip()}
    if tag_prefix and tag_prefix in excluded:
        return 0

    isa_targets = tuple(p.strip().upper() for p in rule.isa_prefixes if p.strip())
    isa_matched = False
    for pfx in isa_targets:
        if tag_prefix == pfx or _matches_phrase_or_word(raw_tag_upper, pfx):
            isa_matched = True
            break

    keyword_hits = 0
    for kw in rule.keywords:
        if _matches_phrase_or_word(combined_upper, kw):
            keyword_hits += 1

    if isa_matched and keyword_hits > 0:
        return 9800
    if isa_matched:
        return 9500 if not rule.keywords else 9200
    if keyword_hits >= 2:
        return 9400
    if keyword_hits == 1:
        return 9000
    return 0


def _match_partner_oem(
    summaries: tuple[PartnerOemScopeSummary, ...],
    *,
    raw_tag_upper: str,
    combined_upper: str,
) -> PartnerOemScopeSummary | None:
    compact_combined = _COMPACT_ALNUM_RE.sub("", combined_upper)
    compact_tag = _COMPACT_ALNUM_RE.sub("", raw_tag_upper)
    for summary in summaries:
        brand_u = summary.oem_brand_name.strip().upper()
        if brand_u and _matches_phrase_or_word(combined_upper, brand_u):
            return summary
        for pfx in summary.oem_model_prefixes:
            pfx_u = pfx.strip().upper()
            if not pfx_u:
                continue
            pfx_compact = _COMPACT_ALNUM_RE.sub("", pfx_u)
            if _matches_phrase_or_word(combined_upper, pfx_u) or (
                len(pfx_compact) >= 3
                and (compact_tag.startswith(pfx_compact) or pfx_compact in compact_combined)
            ):
                return summary
    return None


def _abstained_placeholder_disposition(sub_line_role: SubLineRole) -> LineScopeDisposition:
    if sub_line_role is SubLineRole.AFTERMARKET_SPARE_COMPONENT:
        return LineScopeDisposition.AFTERMARKET_SPARES
    if sub_line_role is SubLineRole.RMA_REPAIR_UNIT:
        return LineScopeDisposition.FOREIGN_RMA_REPAIR
    return LineScopeDisposition.OUT_OF_SCOPE_REGRET


class PortfolioScopeRouter:
    """Stateless Cartridge-driven 5-way portfolio scope router with Wall-1 Post-Gate-0 guard."""

    @staticmethod
    def assert_buyer_demand_admitted(
        *,
        airlock_disposition: str | None,
        post_ocr_state: str | None,
    ) -> None:
        """Fail-closed conjunctive P-15 buyer-demand allowlist guard."""
        disp_norm = _normalize_enum_token(airlock_disposition)
        ocr_norm = _normalize_enum_token(post_ocr_state)
        if disp_norm not in ADMITTED_BUYER_DISPOSITIONS:
            raise Wall1QuarantineBypassError(
                f"PORTFOLIO_SCOPE_ROUTER_UNADMITTED_DISPOSITION:{airlock_disposition!r}"
            )
        if ocr_norm not in ADMITTED_POST_OCR_STATES:
            raise Wall1QuarantineBypassError(
                f"PORTFOLIO_SCOPE_ROUTER_UNADMITTED_POST_OCR_STATE:{post_ocr_state!r}"
            )

    @classmethod
    def route_line(
        cls,
        *,
        tenant_id: TenantId,
        quote_case_uuid: UUID,
        pinned_epoch_sha256: str,
        tag_unit: DecomposedTagUnit,
        raw_tag_label: str,
        description_text: str,
        policy: PortfolioScopePolicy,
        citation_span_ids: tuple[str, ...],
        airlock_disposition: str | None = "ADMIT_TECHNICAL_EVIDENCE",
        post_ocr_state: str | None = "NOT_REQUIRED",
    ) -> ScopeRoutingDecision:
        """Deterministically routes one decomposed buyer tag unit across the 5 canonical dispositions."""
        cls.assert_buyer_demand_admitted(
            airlock_disposition=airlock_disposition,
            post_ocr_state=post_ocr_state,
        )
        if (
            isinstance(policy.abstention_floor_bps, bool)
            or not isinstance(policy.abstention_floor_bps, int)
            or not (0 <= policy.abstention_floor_bps <= 10_000)
        ):
            raise ValueError(
                f"INVALID_PORTFOLIO_ABSTENTION_FLOOR_BPS:{policy.abstention_floor_bps!r}"
            )

        raw_tag_clean = raw_tag_label.strip()
        raw_tag_upper = raw_tag_clean.upper()
        tag_prefix = _extract_isa_prefix(raw_tag_clean)
        combined_upper = f"{raw_tag_clean} {description_text}".upper()

        ordered_rules = sorted(
            policy.rules,
            key=lambda r: (r.priority_rank, r.rule_id),
        )
        for rule in ordered_rules:
            score_bps = _match_rule_score_bps(
                rule,
                tag_prefix=tag_prefix,
                raw_tag_upper=raw_tag_upper,
                combined_upper=combined_upper,
            )
            if score_bps > 0:
                needs_confirm = score_bps < policy.abstention_floor_bps
                rationale = _safe_format_rationale(
                    rule.rationale_template,
                    raw_tag_label=raw_tag_clean,
                    rule_id=rule.rule_id,
                )
                return ScopeRoutingDecision(
                    tenant_id=tenant_id,
                    quote_case_uuid=quote_case_uuid,
                    pinned_epoch_sha256=pinned_epoch_sha256,
                    source_tag_uuid=tag_unit.source_tag_uuid,
                    sub_line_role=tag_unit.sub_line_role,
                    disposition=rule.disposition,
                    confidence_bps=score_bps,
                    matched_cartridge_rule_id=rule.rule_id,
                    regret_or_route_rationale=rationale,
                    citation_span_ids=citation_span_ids,
                    requires_engineer_confirmation=needs_confirm,
                )

        matched_oem = _match_partner_oem(
            policy.partner_oem_summaries,
            raw_tag_upper=raw_tag_upper,
            combined_upper=combined_upper,
        )
        if matched_oem is not None:
            oem_conf_bps = 9200
            return ScopeRoutingDecision(
                tenant_id=tenant_id,
                quote_case_uuid=quote_case_uuid,
                pinned_epoch_sha256=pinned_epoch_sha256,
                source_tag_uuid=tag_unit.source_tag_uuid,
                sub_line_role=tag_unit.sub_line_role,
                disposition=LineScopeDisposition.BOUGHT_OUT_VENDOR_RFQ,
                confidence_bps=oem_conf_bps,
                matched_cartridge_rule_id=f"PARTNER_OEM:{matched_oem.family_code}",
                regret_or_route_rationale=(
                    f"Matched partner OEM summary '{matched_oem.oem_brand_name}' "
                    f"({matched_oem.family_code}, origin={matched_oem.country_of_origin})."
                ),
                citation_span_ids=citation_span_ids,
                requires_engineer_confirmation=(oem_conf_bps < policy.abstention_floor_bps),
            )

        return ScopeRoutingDecision(
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            pinned_epoch_sha256=pinned_epoch_sha256,
            source_tag_uuid=tag_unit.source_tag_uuid,
            sub_line_role=tag_unit.sub_line_role,
            disposition=_abstained_placeholder_disposition(tag_unit.sub_line_role),
            confidence_bps=0,
            matched_cartridge_rule_id=None,
            regret_or_route_rationale=(
                f"ABSTAINED_PORTFOLIO_SCOPE_CONFIRMATION_REQUIRED: No declarative rule "
                f"matched tag '{raw_tag_clean}' at or above {policy.abstention_floor_bps} bps."
            ),
            citation_span_ids=citation_span_ids,
            requires_engineer_confirmation=True,
        )


class TagConservationVerifier:
    """Stateless algebraic verifier for 100% surjective tag coverage, 5-way partition & XOR-safe quantity conservation."""

    @classmethod
    def verify_conservation(
        cls,
        input_tags: tuple[InputTagIdentity, ...],
        leaves: tuple[DecomposedTagUnit, ...],
        decisions: tuple[ScopeRoutingDecision, ...],
        deferred_rfi_tag_uuids: frozenset[UUID] = frozenset(),
    ) -> TagConservationReport:
        """Verifies surjective coverage, disjoint partition, and branch-aware exact Decimal quantity conservation."""
        violations: list[TagConservationViolation] = []
        has_missing = False
        has_duplicate = False
        has_qty_mismatch = False

        input_by_uuid: dict[UUID, InputTagIdentity] = {}
        for tag in input_tags:
            if tag.tag_uuid in input_by_uuid:
                has_duplicate = True
                violations.append(
                    TagConservationViolation(
                        violation_code="TAG_CONSERVATION_DUPLICATE_INPUT_TAG",
                        affected_tag_uuids=(tag.tag_uuid,),
                        expected_quantity=tag.expanded_quantity,
                        actual_quantity=None,
                        option_group_id=tag.option_group_id,
                        detail=f"Duplicate input tag_uuid {tag.tag_uuid}.",
                    )
                )
            else:
                input_by_uuid[tag.tag_uuid] = tag

        leaves_by_tag: dict[UUID, list[DecomposedTagUnit]] = defaultdict(list)
        seen_leaf_keys: set[tuple[UUID, SubLineRole, str | None]] = set()
        for leaf in leaves:
            if leaf.source_tag_uuid not in input_by_uuid:
                has_duplicate = True
                violations.append(
                    TagConservationViolation(
                        violation_code="TAG_CONSERVATION_ORPHAN_LEAF_UNIT",
                        affected_tag_uuids=(leaf.source_tag_uuid,),
                        expected_quantity=None,
                        actual_quantity=leaf.leaf_quantity,
                        option_group_id=leaf.option_group_id,
                        detail=f"Leaf unit references unknown input tag_uuid {leaf.source_tag_uuid}.",
                    )
                )
            leaf_key = (leaf.source_tag_uuid, leaf.sub_line_role, leaf.option_group_id)
            if leaf_key in seen_leaf_keys:
                has_duplicate = True
                violations.append(
                    TagConservationViolation(
                        violation_code="TAG_CONSERVATION_DUPLICATE_LEAF_UNIT",
                        affected_tag_uuids=(leaf.source_tag_uuid,),
                        expected_quantity=None,
                        actual_quantity=leaf.leaf_quantity,
                        option_group_id=leaf.option_group_id,
                        detail=(
                            f"Duplicate decomposed leaf key for tag {leaf.source_tag_uuid} "
                            f"role={leaf.sub_line_role.value} option_group={leaf.option_group_id!r}."
                        ),
                    )
                )
            seen_leaf_keys.add(leaf_key)
            leaves_by_tag[leaf.source_tag_uuid].append(leaf)

        decision_counts_by_key: dict[tuple[UUID, SubLineRole], int] = defaultdict(int)
        partition_counter: dict[LineScopeDisposition, int] = {
            disp: 0 for disp in LineScopeDisposition
        }
        for dec in decisions:
            dkey = (dec.source_tag_uuid, dec.sub_line_role)
            decision_counts_by_key[dkey] += 1
            partition_counter[dec.disposition] += 1
            if dec.source_tag_uuid not in input_by_uuid:
                has_duplicate = True
                violations.append(
                    TagConservationViolation(
                        violation_code="TAG_CONSERVATION_ORPHAN_DECISION",
                        affected_tag_uuids=(dec.source_tag_uuid,),
                        expected_quantity=None,
                        actual_quantity=None,
                        option_group_id=None,
                        detail=f"ScopeRoutingDecision references unknown tag_uuid {dec.source_tag_uuid}.",
                    )
                )
            if decision_counts_by_key[dkey] > 1:
                has_duplicate = True
                violations.append(
                    TagConservationViolation(
                        violation_code="TAG_CONSERVATION_DUPLICATE_DECISION_PARTITION",
                        affected_tag_uuids=(dec.source_tag_uuid,),
                        expected_quantity=None,
                        actual_quantity=None,
                        option_group_id=None,
                        detail=(
                            f"Multiple scope routing decisions emitted for tag {dec.source_tag_uuid} "
                            f"role={dec.sub_line_role.value}."
                        ),
                    )
                )

        for tag in input_tags:
            tag_leaves = leaves_by_tag.get(tag.tag_uuid, [])
            if not tag_leaves:
                if tag.tag_uuid not in deferred_rfi_tag_uuids:
                    has_missing = True
                    violations.append(
                        TagConservationViolation(
                            violation_code="TAG_CONSERVATION_MISSING_INPUT_TAG",
                            affected_tag_uuids=(tag.tag_uuid,),
                            expected_quantity=tag.expanded_quantity,
                            actual_quantity=Decimal("0"),
                            option_group_id=tag.option_group_id,
                            detail=f"Input tag '{tag.raw_tag_label}' ({tag.tag_uuid}) missing from leaf partition.",
                        )
                    )
                continue

            for leaf in tag_leaves:
                if leaf.leaf_quantity <= Decimal("0"):
                    has_qty_mismatch = True
                    violations.append(
                        TagConservationViolation(
                            violation_code="TAG_CONSERVATION_NON_POSITIVE_LEAF_QTY",
                            affected_tag_uuids=(tag.tag_uuid,),
                            expected_quantity=tag.expanded_quantity,
                            actual_quantity=leaf.leaf_quantity,
                            option_group_id=leaf.option_group_id,
                            detail=f"Leaf quantity must be strictly positive for tag {tag.tag_uuid}.",
                        )
                    )
                dkey = (leaf.source_tag_uuid, leaf.sub_line_role)
                if decision_counts_by_key.get(dkey, 0) == 0 and tag.tag_uuid not in deferred_rfi_tag_uuids:
                    has_missing = True
                    violations.append(
                        TagConservationViolation(
                            violation_code="TAG_CONSERVATION_UNROUTED_LEAF_UNIT",
                            affected_tag_uuids=(tag.tag_uuid,),
                            expected_quantity=tag.expanded_quantity,
                            actual_quantity=leaf.leaf_quantity,
                            option_group_id=leaf.option_group_id,
                            detail=(
                                f"Leaf unit for tag '{tag.raw_tag_label}' role={leaf.sub_line_role.value} "
                                f"has no routing decision and is not deferred to RFI."
                            ),
                        )
                    )

            primary_leaves = [
                u for u in tag_leaves if u.sub_line_role is SubLineRole.PRIMARY_INSTRUMENT
            ]
            conserved_leaves = primary_leaves if primary_leaves else tag_leaves

            if tag.option_selection_mode is OptionSelectionMode.MUTUALLY_EXCLUSIVE_XOR:
                by_branch: dict[str | None, list[DecomposedTagUnit]] = defaultdict(list)
                for leaf in conserved_leaves:
                    by_branch[leaf.option_group_id].append(leaf)
                for branch_id, branch_leaves in sorted(by_branch.items(), key=lambda kv: kv[0] or ""):
                    branch_sum = sum((u.leaf_quantity for u in branch_leaves), Decimal("0"))
                    if branch_sum != tag.expanded_quantity:
                        has_qty_mismatch = True
                        violations.append(
                            TagConservationViolation(
                                violation_code="TAG_CONSERVATION_XOR_BRANCH_QTY_MISMATCH",
                                affected_tag_uuids=(tag.tag_uuid,),
                                expected_quantity=tag.expanded_quantity,
                                actual_quantity=branch_sum,
                                option_group_id=branch_id,
                                detail=(
                                    f"XOR branch {branch_id!r} for tag '{tag.raw_tag_label}' conserved "
                                    f"{branch_sum} != expected {tag.expanded_quantity}."
                                ),
                            )
                        )
            else:
                actual_qty = sum((u.leaf_quantity for u in conserved_leaves), Decimal("0"))
                if actual_qty != tag.expanded_quantity:
                    has_qty_mismatch = True
                    violations.append(
                        TagConservationViolation(
                            violation_code="TAG_CONSERVATION_QUANTITY_MISMATCH",
                            affected_tag_uuids=(tag.tag_uuid,),
                            expected_quantity=tag.expanded_quantity,
                            actual_quantity=actual_qty,
                            option_group_id=tag.option_group_id,
                            detail=(
                                f"Tag '{tag.raw_tag_label}' conserved primary quantity "
                                f"{actual_qty} != expected {tag.expanded_quantity}."
                            ),
                        )
                    )

        if has_duplicate:
            status = TagConservationStatus.VIOLATED_DUPLICATE_PARTITION
        elif has_missing:
            status = TagConservationStatus.VIOLATED_MISSING_TAGS
        elif has_qty_mismatch:
            status = TagConservationStatus.VIOLATED_QUANTITY_MISMATCH
        else:
            status = TagConservationStatus.CONSERVED

        ordered_counts = tuple(
            (disp, partition_counter[disp]) for disp in LineScopeDisposition
        )
        return TagConservationReport(
            status=status,
            input_tag_count=len(input_tags),
            leaf_unit_count=len(leaves),
            partition_counts=ordered_counts,
            violations=tuple(violations),
        )


__all__: tuple[str, ...] = (
    "ADMITTED_BUYER_DISPOSITIONS",
    "ADMITTED_POST_OCR_STATES",
    "PortfolioScopeRouter",
    "TagConservationVerifier",
)
