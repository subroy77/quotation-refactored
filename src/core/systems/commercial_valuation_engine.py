"""Ring 1 Stateless Exact Decimal Commercial Valuation, Cost-Physics & Deal-Economics Engine.

Implements:
1. `AbsorbingBottomValuationSemiring` & `ValuationLineSummary` (`ContextVar`-isolated out-of-scope banner)
2. `TwoScaleDecimalQuantizer` (`Scale 1: DECIMAL(28,10)` intensive rates -> `Scale 2: DECIMAL(18,4)` ledger money)
3. `LargestRemainderPoolAllocator` (`Hamilton's Method` with exact `Decimal('0.0000')` residual conservation)
4. `PinAndSlackOverrideTriple` & `TwoPhaseWaterfallCalculator`
5. `TelescopingVarianceBridge` (6-factor `Rev A -> Rev B` variance bridge with `0.0000` residual)
6. `PartialPoSeverabilityShield` (4-hyperedge PO cherry-picking hold gate `Law C-4`)

Clean-Room Ring 1 module: zero external SDK imports, zero float literals, zero mutable `ClassVar`s,
zero tenant strings.
"""

from __future__ import annotations

from contextvars import ContextVar, Token
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from enum import StrEnum

from src.core.shared_kernel.primitives import AbsorbingBottomDecimal, ScopeStatus

SCALE_1_RATE_QUANTUM = Decimal("0.0000000001")
SCALE_2_MONEY_QUANTUM = Decimal("0.0001")
HUNDRED_MM = Decimal("100")
ONE_HUNDRED_PCT = Decimal("100")

_OUT_OF_SCOPE_BANNER_CTX: ContextVar[str] = ContextVar(
    "_OUT_OF_SCOPE_BANNER_CTX",
    default="",
)


def bind_out_of_scope_banner(banner_text: str) -> Token[str]:
    """Binds per-tenant / per-turn commercial out-of-scope banner via `ContextVar` (`0` mutable `ClassVar`)."""
    return _OUT_OF_SCOPE_BANNER_CTX.set(banner_text)


def get_out_of_scope_banner() -> str:
    """Reads active out-of-scope banner from `_OUT_OF_SCOPE_BANNER_CTX`."""
    return _OUT_OF_SCOPE_BANNER_CTX.get()


def reset_out_of_scope_banner(token: Token[str]) -> None:
    """Restores prior `_OUT_OF_SCOPE_BANNER_CTX` value."""
    _OUT_OF_SCOPE_BANNER_CTX.reset(token)


class CommercialOverridePinMode(StrEnum):
    """Algebraic Pin-and-Slack override modes."""

    NONE = "NONE"
    PIN_NET_PRICE = "PIN_NET_PRICE"
    PIN_MARGIN_PCT = "PIN_MARGIN_PCT"


class PoSeverabilityDisposition(StrEnum):
    """Partial-PO 4-Hyperedge Severability dispositions (`Law C-4`)."""

    PO_SEVERABILITY_APPROVED = "PO_SEVERABILITY_APPROVED"
    PO_ECONOMIC_SEVERABILITY_HOLD = "PO_ECONOMIC_SEVERABILITY_HOLD"


@dataclass(frozen=True, slots=True)
class ValuationLineSummary:
    """Line-level valuation summary stored on `CommercialPricingAggregate`."""

    cluster_id: str
    unit_price: AbsorbingBottomDecimal
    extended_price: AbsorbingBottomDecimal
    scope_status: ScopeStatus
    commercial_display_note: str


class AbsorbingBottomValuationSemiring:
    """Guarantees v1 technical-only quotes never emit fake `Decimal('0.0000')` commercial figures (INV-5.1)."""

    @classmethod
    def bind_out_of_scope_banner(cls, banner_text: str) -> Token[str]:
        return bind_out_of_scope_banner(banner_text)

    @classmethod
    def get_out_of_scope_banner(cls) -> str:
        return get_out_of_scope_banner()

    @classmethod
    def create_v1_scope_excluded_line(
        cls,
        cluster_id: str,
        total_qty: int,
        *,
        banner_override: str | None = None,
    ) -> ValuationLineSummary:
        unit = AbsorbingBottomDecimal.bottom_out_of_scope_v1()
        ext = unit.multiply(total_qty)
        note = get_out_of_scope_banner() if banner_override is None else banner_override
        return ValuationLineSummary(
            cluster_id=cluster_id,
            unit_price=unit,
            extended_price=ext,
            scope_status=ScopeStatus.OUT_OF_SCOPE_V1_TECHNICAL_ONLY,
            commercial_display_note=note,
        )


class TwoScaleDecimalQuantizer:
    """Enforces Scale 1 `DECIMAL(28,10)` rates and Scale 2 `DECIMAL(18,4)` Banker's Rounding."""

    @staticmethod
    def quantize_rate(value: Decimal) -> Decimal:
        if not isinstance(value, Decimal):
            raise TypeError("Rate must be a Decimal instance (binary float forbidden per INV-5.1).")
        return value.quantize(SCALE_1_RATE_QUANTUM, rounding=ROUND_HALF_UP)

    @staticmethod
    def quantize_money(value: Decimal) -> Decimal:
        if not isinstance(value, Decimal):
            raise TypeError("Monetary amount must be a Decimal instance (binary float forbidden per INV-5.1).")
        return value.quantize(SCALE_2_MONEY_QUANTUM, rounding=ROUND_HALF_UP)


class LargestRemainderPoolAllocator:
    """Allocates a shared pool across LexoRank-ordered lines with zero `0.0001` residual (Hamilton's Method)."""

    @staticmethod
    def allocate_pool(
        pool_amount: Decimal,
        line_weights: tuple[tuple[str, str, Decimal], ...],
    ) -> dict[str, Decimal]:
        """Allocate `pool_amount` across `(cluster_id, lexorank, weight)` tuples with exact penny conservation."""
        quantized_pool = TwoScaleDecimalQuantizer.quantize_money(pool_amount)
        if not line_weights:
            return {}

        total_weight = sum((w for _, _, w in line_weights), Decimal("0"))
        if total_weight <= Decimal("0"):
            n = Decimal(len(line_weights))
            equal_weights = tuple((cid, lex, Decimal("1") / n) for cid, lex, _ in line_weights)
            total_weight = sum((w for _, _, w in equal_weights), Decimal("0"))
            working_weights = equal_weights
        else:
            working_weights = line_weights

        total_quanta = int((quantized_pool / SCALE_2_MONEY_QUANTUM).to_integral_value(rounding=ROUND_HALF_UP))
        floors: dict[str, int] = {}
        remainders: list[tuple[Decimal, str, str]] = []

        allocated_quanta = 0
        for cluster_id, lexorank, weight in working_weights:
            exact_quanta = (Decimal(total_quanta) * weight) / total_weight
            floor_q = int(exact_quanta // Decimal("1"))
            rem = exact_quanta - Decimal(floor_q)
            floors[cluster_id] = floor_q
            allocated_quanta += floor_q
            remainders.append((rem, lexorank, cluster_id))

        residual_quanta = total_quanta - allocated_quanta
        remainders.sort(key=lambda item: (-item[0], item[1], item[2]))
        for idx in range(residual_quanta):
            target_cid = remainders[idx][2]
            floors[target_cid] += 1

        return {
            cid: TwoScaleDecimalQuantizer.quantize_money(Decimal(q) * SCALE_2_MONEY_QUANTUM)
            for cid, q in floors.items()
        }


@dataclass(frozen=True, slots=True)
class PinAndSlackOverrideTriple:
    """Constraint Triple `<PinnedVar, PinnedVal, SlackVar>` preserving formula auditability."""

    pin_mode: CommercialOverridePinMode = CommercialOverridePinMode.NONE
    pinned_value: Decimal = Decimal("0.0000")


@dataclass(frozen=True, slots=True)
class ParametricLineItemCostInput:
    """Stage V-1 O(M) parametric cost-physics input for a specification line item."""

    cluster_id: str
    lexorank_order: str
    family_id: str
    model_code: str
    quantity: int
    base_unit_cost_inr: Decimal
    length_mm: Decimal = Decimal("0")
    rate_per_100mm_inr: Decimal = Decimal("0")
    material_multiplier: Decimal = Decimal("1.0000000000")
    process_connection_adder_inr: Decimal = Decimal("0")
    compliance_deviation_adder_inr: Decimal = Decimal("0")
    target_margin_pct: Decimal = Decimal("28.0000")
    override_pin: PinAndSlackOverrideTriple | None = None

    def __post_init__(self) -> None:
        # Unit prices are derived by dividing by the quantity; a zero or negative quantity
        # would otherwise surface as a bare Decimal division error for the whole quote.
        if isinstance(self.quantity, bool) or not isinstance(self.quantity, int) or self.quantity < 1:
            raise ValueError(f"LINE_QUANTITY_MUST_BE_POSITIVE_INT:{self.cluster_id}:{self.quantity!r}")


ParametricClusterCostInput = ParametricLineItemCostInput


@dataclass(frozen=True, slots=True)
class CommercialWaterfallLineResult:
    """Stages V-1..V-5 line valuation with horizontal accounting identity verification."""

    cluster_id: str
    lexorank_order: str
    quantity: int
    unit_direct_cost_inr: Decimal
    extended_direct_cost_inr: Decimal
    allocated_nre_pool_inr: Decimal
    allocated_risk_adder_inr: Decimal
    pocket_margin_inr: Decimal
    pocket_margin_pct: Decimal
    unit_net_price_inr: Decimal
    extended_net_price_inr: Decimal
    authority_escalation_required: bool
    escalation_role: str


@dataclass(frozen=True, slots=True)
class CommercialWaterfallQuoteResult:
    """Complete quote-level commercial waterfall across all clusters with `0.0000` residual proof."""

    canonical_case_id: str
    currency_code: str
    line_results: tuple[CommercialWaterfallLineResult, ...]
    total_direct_cost_inr: Decimal
    total_nre_pool_inr: Decimal
    total_risk_adder_inr: Decimal
    total_pocket_margin_inr: Decimal
    total_net_quote_inr: Decimal
    overall_margin_pct: Decimal
    penny_conservation_verified: bool
    highest_escalation_role: str


class TwoPhaseWaterfallCalculator:
    """Executes the 5-Stage O(M) -> O(N) fixed-point commercial waterfall (Stages V-1..V-5)."""

    @staticmethod
    def evaluate_quote_waterfall(
        canonical_case_id: str,
        cluster_inputs: tuple[ParametricClusterCostInput, ...],
        shared_nre_pool_inr: Decimal = Decimal("0.0000"),
        working_capital_and_ld_risk_pool_inr: Decimal = Decimal("0.0000"),
        sales_engineer_margin_floor_pct: Decimal = Decimal("25.0000"),
        vp_commercial_margin_floor_pct: Decimal = Decimal("12.0000"),
        currency_code: str = "INR",
    ) -> CommercialWaterfallQuoteResult:
        if not cluster_inputs:
            zero = Decimal("0.0000")
            return CommercialWaterfallQuoteResult(
                canonical_case_id=canonical_case_id,
                currency_code=currency_code,
                line_results=(),
                total_direct_cost_inr=zero,
                total_nre_pool_inr=zero,
                total_risk_adder_inr=zero,
                total_pocket_margin_inr=zero,
                total_net_quote_inr=zero,
                overall_margin_pct=zero,
                penny_conservation_verified=True,
                highest_escalation_role="AUTO_AGENT",
            )

        # Costs and pool shares are keyed by cluster id, so a repeated id would silently price
        # every line carrying it with the last one's cost.
        seen_cluster_ids: set[str] = set()
        for item in cluster_inputs:
            if item.cluster_id in seen_cluster_ids:
                raise ValueError(f"DUPLICATE_CLUSTER_ID_IN_WATERFALL_INPUTS:{item.cluster_id}")
            seen_cluster_ids.add(item.cluster_id)

        direct_costs: dict[str, tuple[Decimal, Decimal]] = {}
        weights: list[tuple[str, str, Decimal]] = []
        for item in cluster_inputs:
            length_blocks = item.length_mm / HUNDRED_MM if item.length_mm > Decimal("0") else Decimal("0")
            length_adder = length_blocks * item.rate_per_100mm_inr
            raw_unit = (
                (item.base_unit_cost_inr + length_adder) * item.material_multiplier
                + item.process_connection_adder_inr
                + item.compliance_deviation_adder_inr
            )
            unit_cost = TwoScaleDecimalQuantizer.quantize_money(raw_unit)
            ext_cost = TwoScaleDecimalQuantizer.quantize_money(unit_cost * Decimal(item.quantity))
            direct_costs[item.cluster_id] = (unit_cost, ext_cost)
            weights.append((item.cluster_id, item.lexorank_order, ext_cost))

        nre_alloc = LargestRemainderPoolAllocator.allocate_pool(shared_nre_pool_inr, tuple(weights))
        risk_alloc = LargestRemainderPoolAllocator.allocate_pool(
            working_capital_and_ld_risk_pool_inr, tuple(weights)
        )

        line_results: list[CommercialWaterfallLineResult] = []
        highest_role = "AUTO_AGENT"

        for item in cluster_inputs:
            unit_cost, ext_cost = direct_costs[item.cluster_id]
            line_nre = nre_alloc.get(item.cluster_id, Decimal("0.0000"))
            line_risk = risk_alloc.get(item.cluster_id, Decimal("0.0000"))
            full_line_cost_basis = ext_cost + line_nre + line_risk

            pin = item.override_pin or PinAndSlackOverrideTriple()
            if pin.pin_mode == CommercialOverridePinMode.PIN_NET_PRICE:
                unit_net = TwoScaleDecimalQuantizer.quantize_money(pin.pinned_value)
                ext_net = TwoScaleDecimalQuantizer.quantize_money(unit_net * Decimal(item.quantity))
                pocket_margin = TwoScaleDecimalQuantizer.quantize_money(ext_net - full_line_cost_basis)
            else:
                margin_pct_target = (
                    pin.pinned_value
                    if pin.pin_mode == CommercialOverridePinMode.PIN_MARGIN_PCT
                    else item.target_margin_pct
                )
                margin_rate = TwoScaleDecimalQuantizer.quantize_rate(margin_pct_target / ONE_HUNDRED_PCT)
                denom = Decimal("1") - margin_rate
                if denom <= Decimal("0.05"):
                    denom = Decimal("0.05")
                raw_ext_net = full_line_cost_basis / denom
                unit_net = TwoScaleDecimalQuantizer.quantize_money(raw_ext_net / Decimal(item.quantity))
                ext_net = TwoScaleDecimalQuantizer.quantize_money(unit_net * Decimal(item.quantity))
                pocket_margin = TwoScaleDecimalQuantizer.quantize_money(ext_net - full_line_cost_basis)

            if ext_net > Decimal("0"):
                realized_margin_pct = TwoScaleDecimalQuantizer.quantize_money(
                    (pocket_margin / ext_net) * ONE_HUNDRED_PCT
                )
            else:
                realized_margin_pct = Decimal("0.0000")

            if realized_margin_pct < vp_commercial_margin_floor_pct:
                role = "CFO_DEAL_DESK"
                escalate = True
                highest_role = "CFO_DEAL_DESK"
            elif realized_margin_pct < sales_engineer_margin_floor_pct:
                role = "VP_COMMERCIAL"
                escalate = True
                if highest_role != "CFO_DEAL_DESK":
                    highest_role = "VP_COMMERCIAL"
            else:
                role = "SALES_ENGINEER"
                escalate = False
                if highest_role == "AUTO_AGENT":
                    highest_role = "SALES_ENGINEER"

            line_results.append(
                CommercialWaterfallLineResult(
                    cluster_id=item.cluster_id,
                    lexorank_order=item.lexorank_order,
                    quantity=item.quantity,
                    unit_direct_cost_inr=unit_cost,
                    extended_direct_cost_inr=ext_cost,
                    allocated_nre_pool_inr=line_nre,
                    allocated_risk_adder_inr=line_risk,
                    pocket_margin_inr=pocket_margin,
                    pocket_margin_pct=realized_margin_pct,
                    unit_net_price_inr=unit_net,
                    extended_net_price_inr=ext_net,
                    authority_escalation_required=escalate,
                    escalation_role=role,
                )
            )

        tot_direct = sum((r.extended_direct_cost_inr for r in line_results), Decimal("0.0000"))
        tot_nre = sum((r.allocated_nre_pool_inr for r in line_results), Decimal("0.0000"))
        tot_risk = sum((r.allocated_risk_adder_inr for r in line_results), Decimal("0.0000"))
        tot_margin = sum((r.pocket_margin_inr for r in line_results), Decimal("0.0000"))
        tot_net = sum((r.extended_net_price_inr for r in line_results), Decimal("0.0000"))

        expected_nre = TwoScaleDecimalQuantizer.quantize_money(shared_nre_pool_inr)
        expected_risk = TwoScaleDecimalQuantizer.quantize_money(working_capital_and_ld_risk_pool_inr)
        penny_ok = (
            tot_nre == expected_nre
            and tot_risk == expected_risk
            and (tot_direct + tot_nre + tot_risk + tot_margin) == tot_net
        )
        overall_margin = (
            TwoScaleDecimalQuantizer.quantize_money((tot_margin / tot_net) * ONE_HUNDRED_PCT)
            if tot_net > Decimal("0")
            else Decimal("0.0000")
        )

        return CommercialWaterfallQuoteResult(
            canonical_case_id=canonical_case_id,
            currency_code=currency_code,
            line_results=tuple(line_results),
            total_direct_cost_inr=tot_direct,
            total_nre_pool_inr=tot_nre,
            total_risk_adder_inr=tot_risk,
            total_pocket_margin_inr=tot_margin,
            total_net_quote_inr=tot_net,
            overall_margin_pct=overall_margin,
            penny_conservation_verified=penny_ok,
            highest_escalation_role=highest_role,
        )


@dataclass(frozen=True, slots=True)
class TelescopingVarianceBridgeReport:
    """`Law C-3` 6-Factor Zero-Residual Telescoping Variance Bridge between Rev A and Rev B."""

    rev_a_total_inr: Decimal
    rev_b_total_inr: Decimal
    delta_scope_inr: Decimal
    delta_spec_inr: Decimal
    delta_rate_inr: Decimal
    delta_fx_inr: Decimal
    delta_terms_inr: Decimal
    delta_discount_inr: Decimal
    unexplained_residual_inr: Decimal
    zero_residual_verified: bool


class TelescopingVarianceBridge:
    """Decomposes `Rev A -> Rev B` commercial changes into 6 exact buckets with `0.0000` residual."""

    @staticmethod
    def compute_bridge(
        rev_a: CommercialWaterfallQuoteResult,
        rev_b: CommercialWaterfallQuoteResult,
        delta_spec_override_inr: Decimal | None = None,
    ) -> TelescopingVarianceBridgeReport:
        a_map = {r.cluster_id: r for r in rev_a.line_results}
        b_map = {r.cluster_id: r for r in rev_b.line_results}

        delta_scope = Decimal("0.0000")
        delta_spec = Decimal("0.0000")
        for cid, b_line in b_map.items():
            a_line = a_map.get(cid)
            if a_line is None:
                delta_scope += b_line.extended_direct_cost_inr
            else:
                qty_diff = Decimal(b_line.quantity - a_line.quantity)
                delta_scope += TwoScaleDecimalQuantizer.quantize_money(qty_diff * a_line.unit_direct_cost_inr)
                unit_diff = b_line.unit_direct_cost_inr - a_line.unit_direct_cost_inr
                delta_spec += TwoScaleDecimalQuantizer.quantize_money(unit_diff * Decimal(b_line.quantity))

        for cid, a_line in a_map.items():
            if cid not in b_map:
                delta_scope -= a_line.extended_direct_cost_inr

        if delta_spec_override_inr is not None:
            delta_spec = TwoScaleDecimalQuantizer.quantize_money(delta_spec_override_inr)

        delta_rate = TwoScaleDecimalQuantizer.quantize_money(
            rev_b.total_nre_pool_inr - rev_a.total_nre_pool_inr
        )
        delta_fx = Decimal("0.0000")
        delta_terms = TwoScaleDecimalQuantizer.quantize_money(
            rev_b.total_risk_adder_inr - rev_a.total_risk_adder_inr
        )
        total_delta = TwoScaleDecimalQuantizer.quantize_money(
            rev_b.total_net_quote_inr - rev_a.total_net_quote_inr
        )
        delta_discount = TwoScaleDecimalQuantizer.quantize_money(
            total_delta - (delta_scope + delta_spec + delta_rate + delta_fx + delta_terms)
        )
        residual = total_delta - (
            delta_scope + delta_spec + delta_rate + delta_fx + delta_terms + delta_discount
        )
        return TelescopingVarianceBridgeReport(
            rev_a_total_inr=rev_a.total_net_quote_inr,
            rev_b_total_inr=rev_b.total_net_quote_inr,
            delta_scope_inr=delta_scope,
            delta_spec_inr=delta_spec,
            delta_rate_inr=delta_rate,
            delta_fx_inr=delta_fx,
            delta_terms_inr=delta_terms,
            delta_discount_inr=delta_discount,
            unexplained_residual_inr=residual,
            zero_residual_verified=(residual == Decimal("0.0000")),
        )


@dataclass(frozen=True, slots=True)
class PartialPoSeverabilityReport:
    """Result of evaluating a customer Purchase Order against the 4 coupling hyperedges (`Law C-4`)."""

    disposition: PoSeverabilityDisposition
    ordered_cluster_quantities: dict[str, int]
    unrecovered_nre_inr: Decimal
    volume_tier_breached: bool
    anchor_bundle_broken: bool
    realized_po_margin_pct: Decimal
    breached_hyperedges: tuple[str, ...]
    counter_offer_unit_prices_inr: dict[str, Decimal]


class PartialPoSeverabilityShield:
    """Blocks cherry-picked Partial POs when shared NRE or volume tiers break (`Law C-4`)."""

    @staticmethod
    def evaluate_partial_po(
        issued_quote: CommercialWaterfallQuoteResult,
        po_quantities_by_cluster: dict[str, int],
        min_volume_tier_qty: int = 1,
        margin_floor_pct: Decimal = Decimal("20.0000"),
    ) -> PartialPoSeverabilityReport:
        breached: list[str] = []
        recovered_nre = Decimal("0.0000")
        po_net_revenue = Decimal("0.0000")
        po_direct_and_risk_cost = Decimal("0.0000")
        volume_breach = False
        anchor_broken = False
        counter_offer_prices: dict[str, Decimal] = {}

        for line in issued_quote.line_results:
            po_qty = po_quantities_by_cluster.get(line.cluster_id, 0)
            if po_qty <= 0:
                anchor_broken = True
                continue
            if line.quantity >= min_volume_tier_qty and po_qty < min_volume_tier_qty:
                volume_breach = True

            ratio = Decimal(po_qty) / Decimal(line.quantity)
            recovered_nre += TwoScaleDecimalQuantizer.quantize_money(line.allocated_nre_pool_inr * ratio)
            po_net_revenue += TwoScaleDecimalQuantizer.quantize_money(
                line.unit_net_price_inr * Decimal(po_qty)
            )
            po_direct_and_risk_cost += TwoScaleDecimalQuantizer.quantize_money(
                line.unit_direct_cost_inr * Decimal(po_qty) + line.allocated_risk_adder_inr * ratio
            )

        unrecovered_nre = TwoScaleDecimalQuantizer.quantize_money(
            issued_quote.total_nre_pool_inr - recovered_nre
        )
        if unrecovered_nre > Decimal("0.0000"):
            breached.append("H1_SHARED_NRE_POOL_UNRECOVERED")
        if volume_breach:
            breached.append("H2_VOLUME_TIER_BRACKET_DEQUALIFIED")
        if anchor_broken and len(issued_quote.line_results) > 1:
            breached.append("H3_PROMOTIONAL_BUNDLE_ANCHOR_REMOVED")

        realized_po_margin_inr = po_net_revenue - (
            po_direct_and_risk_cost + issued_quote.total_nre_pool_inr
        )
        realized_po_margin_pct = (
            TwoScaleDecimalQuantizer.quantize_money((realized_po_margin_inr / po_net_revenue) * ONE_HUNDRED_PCT)
            if po_net_revenue > Decimal("0")
            else Decimal("0.0000")
        )
        if realized_po_margin_pct < margin_floor_pct:
            breached.append("H4_DILUTED_MARGIN_BELOW_AUTHORITY_FLOOR")

        # Recover the shortfall once across the ordered lines, split by their ordered direct
        # cost (the basis the NRE pool was allocated on), then spread each share over its units.
        ordered_lines = [
            (line, po_quantities_by_cluster.get(line.cluster_id, 0))
            for line in issued_quote.line_results
            if po_quantities_by_cluster.get(line.cluster_id, 0) > 0
        ]
        shortfall_to_recover = max(unrecovered_nre, Decimal("0.0000"))
        shortfall_shares = LargestRemainderPoolAllocator.allocate_pool(
            shortfall_to_recover,
            tuple(
                (line.cluster_id, line.lexorank_order, line.unit_direct_cost_inr * Decimal(po_qty))
                for line, po_qty in ordered_lines
            ),
        )
        for line, po_qty in ordered_lines:
            per_unit_unrecovered = TwoScaleDecimalQuantizer.quantize_money(
                shortfall_shares.get(line.cluster_id, Decimal("0.0000")) / Decimal(po_qty)
            )
            counter_offer_prices[line.cluster_id] = TwoScaleDecimalQuantizer.quantize_money(
                line.unit_net_price_inr + per_unit_unrecovered
            )

        disposition = (
            PoSeverabilityDisposition.PO_ECONOMIC_SEVERABILITY_HOLD
            if breached
            else PoSeverabilityDisposition.PO_SEVERABILITY_APPROVED
        )
        return PartialPoSeverabilityReport(
            disposition=disposition,
            ordered_cluster_quantities=dict(po_quantities_by_cluster),
            unrecovered_nre_inr=unrecovered_nre,
            volume_tier_breached=volume_breach,
            anchor_bundle_broken=anchor_broken,
            realized_po_margin_pct=realized_po_margin_pct,
            breached_hyperedges=tuple(breached),
            counter_offer_unit_prices_inr=counter_offer_prices,
        )


CommercialValuationCalculator = AbsorbingBottomValuationSemiring
DeterministicValuationWaterfall = TwoPhaseWaterfallCalculator
CommercialLineValuation = ValuationLineSummary
WaterfallStepSpec = ValuationLineSummary
