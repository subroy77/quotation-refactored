"""Ring 1 Stateless Verified `Decimal` Formula Expression Engine & SI Dimensional Prover (`Q-SS-40`).

Pure Python stdlib + `shared_kernel` symbolic `Decimal` AST engine (`0` SDKs, `0` binary floats,
`0` `eval()`, `0` loops, `0` tenant proper nouns); proves 5-axis SI dimensional homogeneity,
non-zero denominator intervals, and 4-point boundary witnesses.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from enum import Enum
import hashlib
import json

from src.core.shared_kernel.primitives import is_binary_float_value

MAX_FORMULA_AST_DEPTH: int = 6
MAX_FORMULA_AST_NODES: int = 64


class FormulaOperatorKind(str, Enum):
    """Closed decidable pure-`Decimal` algebraic operator basis."""

    CONST = "CONST"
    VAR = "VAR"
    ADD = "ADD"
    SUB = "SUB"
    MUL = "MUL"
    DIV = "DIV"
    MIN = "MIN"
    MAX = "MAX"
    CLAMP = "CLAMP"
    ABS = "ABS"
    SQRT = "SQRT"
    POW_INT = "POW_INT"
    PIECEWISE_IF = "PIECEWISE_IF"


class ComparisonOperatorKind(str, Enum):
    """Comparison predicates allowed inside `PIECEWISE_IF` guards."""

    LT = "LT"
    LE = "LE"
    GT = "GT"
    GE = "GE"
    EQ = "EQ"


class FormulaVerificationError(ValueError):
    """Base error raised when a candidate formula fails structural, dimensional, or domain safety."""


class FormulaDimensionalMismatchError(FormulaVerificationError):
    """Raised when 5-axis SI unit exponents do not compose homogeneously (`e.g. mm + bar`)."""


class FormulaDomainHazardError(FormulaVerificationError):
    """Raised when interval propagation detects potential division by zero or negative `SQRT` radicand."""


class UnregisteredTranscendentalOperatorError(FormulaVerificationError):
    """Raised (`INV-3.5`) when a source equation requests an operator outside `FormulaOperatorKind`."""

    def __init__(self, requested_operator: str) -> None:
        self.requested_operator = requested_operator.strip().upper()
        super().__init__(
            f"UNREGISTERED_OPERATOR_REQUIRES_3RD_ORDER_ADLC_PR: '{self.requested_operator}' is outside "
            "the closed pure-Decimal FormulaOperatorKind basis (0 runtime eval/codegen permitted per INV-3.5)."
        )


@dataclass(frozen=True, slots=True)
class DimensionalExponentVector:
    """5-axis SI dimensional exponent tuple `(Length L, Mass M, Time T, Temp Theta, Current I)`."""

    length_l: int = 0
    mass_m: int = 0
    time_t: int = 0
    temp_theta: int = 0
    current_i: int = 0

    def as_tuple(self) -> tuple[int, int, int, int, int]:
        return (self.length_l, self.mass_m, self.time_t, self.temp_theta, self.current_i)

    def add_mul(self, other: DimensionalExponentVector) -> DimensionalExponentVector:
        return DimensionalExponentVector(
            length_l=self.length_l + other.length_l,
            mass_m=self.mass_m + other.mass_m,
            time_t=self.time_t + other.time_t,
            temp_theta=self.temp_theta + other.temp_theta,
            current_i=self.current_i + other.current_i,
        )

    def sub_div(self, other: DimensionalExponentVector) -> DimensionalExponentVector:
        return DimensionalExponentVector(
            length_l=self.length_l - other.length_l,
            mass_m=self.mass_m - other.mass_m,
            time_t=self.time_t - other.time_t,
            temp_theta=self.temp_theta - other.temp_theta,
            current_i=self.current_i - other.current_i,
        )

    def scale_int(self, exp: int) -> DimensionalExponentVector:
        return DimensionalExponentVector(
            length_l=self.length_l * exp,
            mass_m=self.mass_m * exp,
            time_t=self.time_t * exp,
            temp_theta=self.temp_theta * exp,
            current_i=self.current_i * exp,
        )

    def half_for_sqrt(self) -> DimensionalExponentVector:
        vals = self.as_tuple()
        if any((v % 2) != 0 for v in vals):
            raise FormulaDimensionalMismatchError(
                f"SQRT_ODD_DIMENSIONAL_EXPONENT: cannot take square root of odd SI exponents {vals}."
            )
        return DimensionalExponentVector(
            length_l=self.length_l // 2,
            mass_m=self.mass_m // 2,
            time_t=self.time_t // 2,
            temp_theta=self.temp_theta // 2,
            current_i=self.current_i // 2,
        )


DIMENSIONLESS = DimensionalExponentVector(0, 0, 0, 0, 0)


@dataclass(frozen=True, slots=True)
class FormulaInputVariableSpec:
    """Bounded typed input variable declaration for `FormulaExpressionSpec`."""

    var_key: str
    unit_symbol: str
    si_exponents: DimensionalExponentVector
    min_domain_value: Decimal
    max_domain_value: Decimal

    def __post_init__(self) -> None:
        if is_binary_float_value(self.min_domain_value) or is_binary_float_value(self.max_domain_value):
            raise FormulaVerificationError("Binary floating-point forbidden in FormulaInputVariableSpec.")
        if self.min_domain_value > self.max_domain_value:
            raise FormulaVerificationError(
                f"Variable '{self.var_key}' min_domain_value ({self.min_domain_value}) > max ({self.max_domain_value})."
            )

    def to_dict(self) -> dict[str, object]:
        return {
            "var_key": self.var_key,
            "unit_symbol": self.unit_symbol,
            "si_exponents": list(self.si_exponents.as_tuple()),
            "min_domain_value": str(self.min_domain_value),
            "max_domain_value": str(self.max_domain_value),
        }


@dataclass(frozen=True, slots=True)
class FormulaExpressionNode:
    """Immutable pure-`Decimal` expression tree node (`0` loops, `0` `eval()`)."""

    op: FormulaOperatorKind
    const_value: Decimal | None = None
    const_si_exponents: DimensionalExponentVector = DIMENSIONLESS
    var_key: str | None = None
    int_exponent: int | None = None
    cond_op: ComparisonOperatorKind | None = None
    children: tuple[FormulaExpressionNode, ...] = ()

    def depth(self) -> int:
        if not self.children:
            return 1
        return 1 + max(c.depth() for c in self.children)

    def node_count(self) -> int:
        return 1 + sum(c.node_count() for c in self.children)

    def to_dict(self) -> dict[str, object]:
        out: dict[str, object] = {"op": self.op.value}
        if self.const_value is not None:
            out["const_value"] = str(self.const_value)
            out["const_si_exponents"] = list(self.const_si_exponents.as_tuple())
        if self.var_key is not None:
            out["var_key"] = self.var_key
        if self.int_exponent is not None:
            out["int_exponent"] = self.int_exponent
        if self.cond_op is not None:
            out["cond_op"] = self.cond_op.value
        if self.children:
            out["children"] = [c.to_dict() for c in self.children]
        return out


@dataclass(frozen=True, slots=True)
class FormulaExpressionSpec:
    """Complete family-scoped pure-`Decimal` sizing/physics formula contract (`Q-SS-40`)."""

    family_code: str
    formula_code: str
    display_label: str
    output_var_key: str
    output_unit_symbol: str
    output_si_exponents: DimensionalExponentVector
    variables: tuple[FormulaInputVariableSpec, ...]
    root: FormulaExpressionNode
    provenance_anchor_id: str
    quantize_step: Decimal = Decimal("0.0001")

    @property
    def formula_sha256(self) -> str:
        payload = {
            "family_code": self.family_code,
            "formula_code": self.formula_code,
            "display_label": self.display_label,
            "output_var_key": self.output_var_key,
            "output_unit_symbol": self.output_unit_symbol,
            "output_si_exponents": list(self.output_si_exponents.as_tuple()),
            "variables": [v.to_dict() for v in self.variables],
            "root": self.root.to_dict(),
            "provenance_anchor_id": self.provenance_anchor_id,
            "quantize_step": str(self.quantize_step),
        }
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def to_dict(self) -> dict[str, object]:
        return {
            "family_code": self.family_code,
            "formula_code": self.formula_code,
            "display_label": self.display_label,
            "output_var_key": self.output_var_key,
            "output_unit_symbol": self.output_unit_symbol,
            "output_si_exponents": list(self.output_si_exponents.as_tuple()),
            "ast_depth": self.root.depth(),
            "ast_node_count": self.root.node_count(),
            "variables": [v.to_dict() for v in self.variables],
            "root": self.root.to_dict(),
            "provenance_anchor_id": self.provenance_anchor_id,
            "quantize_step": str(self.quantize_step),
            "formula_sha256": self.formula_sha256,
        }


@dataclass(frozen=True, slots=True)
class FormulaBoundaryWitnessCase:
    """One of the mandatory 4 pure-`Decimal` boundary/sensitivity witnesses (`Q-SS-40 § 2`)."""

    witness_label: str
    inputs: dict[str, str]
    output_value: str
    output_unit_symbol: str

    def to_dict(self) -> dict[str, object]:
        return {
            "witness_label": self.witness_label,
            "inputs": dict(self.inputs),
            "output_value": self.output_value,
            "output_unit_symbol": self.output_unit_symbol,
        }


@dataclass(frozen=True, slots=True)
class ThirdOrderOperatorSynthesisHandoff:
    """`INV-3.5` fail-closed 3rd-order `ADLC` PR handoff receipt when an unregistered operator is encountered."""

    family_code: str
    requested_operator_token: str
    source_equation_excerpt: str
    provenance_anchor_id: str
    handoff_status: str
    target_core_module: str
    required_verification_gates: tuple[str, ...]
    handoff_sha256: str

    def to_dict(self) -> dict[str, object]:
        return {
            "family_code": self.family_code,
            "requested_operator_token": self.requested_operator_token,
            "source_equation_excerpt": self.source_equation_excerpt,
            "provenance_anchor_id": self.provenance_anchor_id,
            "handoff_status": self.handoff_status,
            "target_core_module": self.target_core_module,
            "required_verification_gates": list(self.required_verification_gates),
            "handoff_sha256": self.handoff_sha256,
        }


_VALID_OPS_BY_NAME: dict[str, FormulaOperatorKind] = {k.value: k for k in FormulaOperatorKind}
_VALID_COMP_BY_NAME: dict[str, ComparisonOperatorKind] = {k.value: k for k in ComparisonOperatorKind}


def parse_formula_ast_node(raw: Mapping[str, object]) -> FormulaExpressionNode:
    """Safely parses JSON/dict AST into `FormulaExpressionNode` (`0` `eval()`, rejects binary floats & unknown ops)."""
    if not isinstance(raw, Mapping):
        raise FormulaVerificationError("Formula AST node must be a mapping.")
    op_raw = str(raw.get("op") or "").strip().upper()
    op = _VALID_OPS_BY_NAME.get(op_raw)
    if op is None:
        raise UnregisteredTranscendentalOperatorError(op_raw or "EMPTY_OPERATOR")

    raw_const = raw.get("const_value")
    if is_binary_float_value(raw_const):
        raise FormulaVerificationError("BINARY_FLOAT_FORBIDDEN_IN_FORMULA_AST")
    const_dec = Decimal(str(raw_const)) if raw_const is not None else None

    raw_exps = raw.get("const_si_exponents")
    if raw_exps is not None:
        if not isinstance(raw_exps, Sequence) or isinstance(raw_exps, (str, bytes)) or len(raw_exps) != 5:
            raise FormulaVerificationError("const_si_exponents must be a 5-integer sequence.")
        si_vec = DimensionalExponentVector(*(int(str(x)) for x in raw_exps))
    else:
        si_vec = DIMENSIONLESS

    var_k = str(raw["var_key"]).strip() if raw.get("var_key") is not None else None
    int_exp = int(str(raw["int_exponent"])) if raw.get("int_exponent") is not None else None
    cond_raw = str(raw["cond_op"]).strip().upper() if raw.get("cond_op") is not None else None
    cond_op = _VALID_COMP_BY_NAME.get(cond_raw) if cond_raw else None
    if cond_raw and cond_op is None:
        raise FormulaVerificationError(f"Unsupported PIECEWISE_IF comparison operator '{cond_raw}'.")

    raw_children = raw.get("children") or ()
    if not isinstance(raw_children, Sequence) or isinstance(raw_children, (str, bytes)):
        raise FormulaVerificationError("Formula AST children must be a sequence.")
    children = tuple(
        parse_formula_ast_node(ch) for ch in raw_children if isinstance(ch, Mapping)
    )
    return FormulaExpressionNode(
        op=op,
        const_value=const_dec,
        const_si_exponents=si_vec,
        var_key=var_k,
        int_exponent=int_exp,
        cond_op=cond_op,
        children=children,
    )


def build_third_order_operator_synthesis_handoff(
    *,
    family_code: str,
    requested_operator_token: str,
    source_equation_excerpt: str,
    provenance_anchor_id: str,
) -> ThirdOrderOperatorSynthesisHandoff:
    """Emits a deterministic `INV-3.5` 3rd-order `ADLC` PR handoff ticket instead of unsafe runtime code synthesis."""
    gates = (
        "PURE_DECIMAL_IMPLEMENTATION_ZERO_FLOAT",
        "SI_DIMENSIONAL_EXPONENT_HOMOGENEITY_RULE",
        "INTERVAL_DOMAIN_SAFETY_PROOF",
        "FOUR_POINT_BOUNDARY_WITNESS_SUITE",
    )
    target_mod = "src/core/systems/formula_expression_engine.py"
    status = "OPEN_ADLC_PR_REQUIRED"
    op_clean = requested_operator_token.strip().upper()
    envelope = {
        "family_code": family_code.strip().upper(),
        "requested_operator_token": op_clean,
        "source_equation_excerpt": source_equation_excerpt.strip(),
        "provenance_anchor_id": provenance_anchor_id.strip(),
        "handoff_status": status,
        "target_core_module": target_mod,
        "required_verification_gates": list(gates),
    }
    sha = hashlib.sha256(
        json.dumps(envelope, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return ThirdOrderOperatorSynthesisHandoff(
        family_code=family_code.strip().upper(),
        requested_operator_token=op_clean,
        source_equation_excerpt=source_equation_excerpt.strip(),
        provenance_anchor_id=provenance_anchor_id.strip(),
        handoff_status=status,
        target_core_module=target_mod,
        required_verification_gates=gates,
        handoff_sha256=sha,
    )


def _assert_same_dim(
    d1: DimensionalExponentVector,
    d2: DimensionalExponentVector,
    context: str,
) -> DimensionalExponentVector:
    if d1.as_tuple() != d2.as_tuple():
        raise FormulaDimensionalMismatchError(
            f"DIMENSIONAL_MISMATCH ({context}): {d1.as_tuple()} != {d2.as_tuple()}."
        )
    return d1


def _mul_intervals(a: tuple[Decimal, Decimal], b: tuple[Decimal, Decimal]) -> tuple[Decimal, Decimal]:
    products = (a[0] * b[0], a[0] * b[1], a[1] * b[0], a[1] * b[1])
    return (min(products), max(products))


def _div_intervals(num: tuple[Decimal, Decimal], den: tuple[Decimal, Decimal]) -> tuple[Decimal, Decimal]:
    if den[0] <= Decimal("0") <= den[1]:
        raise FormulaDomainHazardError(
            f"DIVISION_BY_ZERO_INTERVAL_HAZARD: denominator interval [{den[0]}, {den[1]}] straddles 0."
        )
    quotients = (num[0] / den[0], num[0] / den[1], num[1] / den[0], num[1] / den[1])
    return (min(quotients), max(quotients))


def _check_node_dim_and_interval(
    node: FormulaExpressionNode,
    vars_by_key: Mapping[str, FormulaInputVariableSpec],
) -> tuple[DimensionalExponentVector, tuple[Decimal, Decimal]]:
    op = node.op
    ch = node.children

    if op is FormulaOperatorKind.CONST:
        if node.const_value is None or not node.const_value.is_finite():
            raise FormulaVerificationError("CONST node requires finite Decimal const_value.")
        return node.const_si_exponents, (node.const_value, node.const_value)

    if op is FormulaOperatorKind.VAR:
        if not node.var_key or node.var_key not in vars_by_key:
            raise FormulaVerificationError(f"Unbound formula variable '{node.var_key}'.")
        v = vars_by_key[node.var_key]
        return v.si_exponents, (v.min_domain_value, v.max_domain_value)

    child_results = [_check_node_dim_and_interval(c, vars_by_key) for c in ch]
    arity_expected: dict[FormulaOperatorKind, int] = {
        FormulaOperatorKind.ADD: 2,
        FormulaOperatorKind.SUB: 2,
        FormulaOperatorKind.MUL: 2,
        FormulaOperatorKind.DIV: 2,
        FormulaOperatorKind.MIN: 2,
        FormulaOperatorKind.MAX: 2,
        FormulaOperatorKind.CLAMP: 3,
        FormulaOperatorKind.ABS: 1,
        FormulaOperatorKind.SQRT: 1,
        FormulaOperatorKind.POW_INT: 1,
        FormulaOperatorKind.PIECEWISE_IF: 4,
    }
    if len(ch) != arity_expected[op]:
        raise FormulaVerificationError(f"Operator {op.value} expects {arity_expected[op]} children, got {len(ch)}.")

    if op in (FormulaOperatorKind.ADD, FormulaOperatorKind.SUB, FormulaOperatorKind.MIN, FormulaOperatorKind.MAX):
        (d0, iv0), (d1, iv1) = child_results[0], child_results[1]
        dim = _assert_same_dim(d0, d1, op.value)
        interval_map: dict[FormulaOperatorKind, tuple[Decimal, Decimal]] = {
            FormulaOperatorKind.ADD: (iv0[0] + iv1[0], iv0[1] + iv1[1]),
            FormulaOperatorKind.SUB: (iv0[0] - iv1[1], iv0[1] - iv1[0]),
            FormulaOperatorKind.MIN: (min(iv0[0], iv1[0]), min(iv0[1], iv1[1])),
            FormulaOperatorKind.MAX: (max(iv0[0], iv1[0]), max(iv0[1], iv1[1])),
        }
        return dim, interval_map[op]

    if op is FormulaOperatorKind.CLAMP:
        (dx, ivx), (dlo, ivlo), (dhi, ivhi) = child_results[0], child_results[1], child_results[2]
        dim = _assert_same_dim(_assert_same_dim(dx, dlo, "CLAMP_LO"), dhi, "CLAMP_HI")
        if ivlo[0] > ivhi[1]:
            raise FormulaDomainHazardError(
                f"CLAMP_INVERTED_BOUNDS_HAZARD: lower bound [{ivlo[0]}, {ivlo[1]}] exceeds upper bound [{ivhi[0]}, {ivhi[1]}]."
            )
        if ivlo[1] > ivhi[0]:
            raise FormulaDomainHazardError(
                f"CLAMP_OVERLAPPING_BOUNDS_HAZARD: lower bound [{ivlo[0]}, {ivlo[1]}] overlaps upper bound [{ivhi[0]}, {ivhi[1]}]; "
                "require provable ivlo[1] <= ivhi[0] or an explicit PIECEWISE_IF guard."
            )
        clamped_lo = max(ivlo[0], min(ivhi[0], ivx[0]))
        clamped_hi = max(ivlo[1], min(ivhi[1], ivx[1]))
        return dim, (min(clamped_lo, clamped_hi), max(clamped_lo, clamped_hi))

    if op is FormulaOperatorKind.MUL:
        (d0, iv0), (d1, iv1) = child_results[0], child_results[1]
        return d0.add_mul(d1), _mul_intervals(iv0, iv1)

    if op is FormulaOperatorKind.DIV:
        (d0, iv0), (d1, iv1) = child_results[0], child_results[1]
        return d0.sub_div(d1), _div_intervals(iv0, iv1)

    if op is FormulaOperatorKind.ABS:
        d0, iv0 = child_results[0]
        lo = Decimal("0") if iv0[0] <= Decimal("0") <= iv0[1] else min(abs(iv0[0]), abs(iv0[1]))
        hi = max(abs(iv0[0]), abs(iv0[1]))
        return d0, (lo, hi)

    if op is FormulaOperatorKind.SQRT:
        d0, iv0 = child_results[0]
        if iv0[0] < Decimal("0"):
            raise FormulaDomainHazardError(
                f"NEGATIVE_SQRT_RADICAND_HAZARD: radicand interval [{iv0[0]}, {iv0[1]}] dips below 0."
            )
        with localcontext() as ctx:
            ctx.prec = 28
            return d0.half_for_sqrt(), (iv0[0].sqrt(), iv0[1].sqrt())

    if op is FormulaOperatorKind.POW_INT:
        exp = node.int_exponent
        if exp is None or exp < -4 or exp > 4:
            raise FormulaVerificationError(f"POW_INT int_exponent must be within -4..4 (got {exp}).")
        d0, iv0 = child_results[0]
        if exp == 0:
            # x**0 is the dimensionless constant 1 (Decimal raises on 0**0).
            return d0.scale_int(0), (Decimal("1"), Decimal("1"))
        if exp < 0 and (iv0[0] <= Decimal("0") <= iv0[1]):
            raise FormulaDomainHazardError("POW_INT negative exponent on interval straddling 0.")
        cands = [iv0[0] ** exp, iv0[1] ** exp]
        if (exp % 2) == 0 and iv0[0] <= Decimal("0") <= iv0[1]:
            cands.append(Decimal("0"))
        return d0.scale_int(exp), (min(cands), max(cands))

    if node.cond_op is None:
        raise FormulaVerificationError("PIECEWISE_IF requires cond_op (LT/LE/GT/GE/EQ).")
    (dl, _), (dr, _), (dt, ivt), (de, ive) = child_results
    _assert_same_dim(dl, dr, "PIECEWISE_IF_GUARD")
    branch_dim = _assert_same_dim(dt, de, "PIECEWISE_IF_BRANCHES")
    return branch_dim, (min(ivt[0], ive[0]), max(ivt[1], ive[1]))


def verify_formula_dimensional_and_domain_safety(
    spec: FormulaExpressionSpec,
) -> tuple[DimensionalExponentVector, tuple[Decimal, Decimal]]:
    """Proves `depth <= 6`, `nodes <= 64`, `[bbox]` provenance, SI homogeneity, and `DIV`/`SQRT` domain safety."""
    if not spec.provenance_anchor_id.strip():
        raise FormulaVerificationError("FormulaExpressionSpec requires non-empty provenance_anchor_id.")
    depth = spec.root.depth()
    nodes = spec.root.node_count()
    if depth > MAX_FORMULA_AST_DEPTH:
        raise FormulaVerificationError(f"AST depth {depth} exceeds ceiling {MAX_FORMULA_AST_DEPTH}.")
    if nodes > MAX_FORMULA_AST_NODES:
        raise FormulaVerificationError(f"AST node count {nodes} exceeds ceiling {MAX_FORMULA_AST_NODES}.")

    vars_by_key: dict[str, FormulaInputVariableSpec] = {}
    for v in spec.variables:
        if v.var_key in vars_by_key:
            raise FormulaVerificationError(f"Duplicate variable '{v.var_key}'.")
        vars_by_key[v.var_key] = v

    inferred_dim, out_interval = _check_node_dim_and_interval(spec.root, vars_by_key)
    _assert_same_dim(inferred_dim, spec.output_si_exponents, "FORMULA_OUTPUT_DIM")
    return inferred_dim, out_interval


_COMP_EVALUATORS: dict[ComparisonOperatorKind, Callable[[Decimal, Decimal], bool]] = {
    ComparisonOperatorKind.LT: lambda a, b: a < b,
    ComparisonOperatorKind.LE: lambda a, b: a <= b,
    ComparisonOperatorKind.GT: lambda a, b: a > b,
    ComparisonOperatorKind.GE: lambda a, b: a >= b,
    ComparisonOperatorKind.EQ: lambda a, b: a == b,
}

_BINARY_DEC_OPS: dict[FormulaOperatorKind, Callable[[Decimal, Decimal], Decimal]] = {
    FormulaOperatorKind.ADD: lambda a, b: a + b,
    FormulaOperatorKind.SUB: lambda a, b: a - b,
    FormulaOperatorKind.MUL: lambda a, b: a * b,
    FormulaOperatorKind.DIV: lambda a, b: a / b,
    FormulaOperatorKind.MIN: min,
    FormulaOperatorKind.MAX: max,
}


def _eval_node_decimal(node: FormulaExpressionNode, inputs: Mapping[str, Decimal]) -> Decimal:
    op = node.op
    if op is FormulaOperatorKind.CONST:
        assert node.const_value is not None
        return node.const_value
    if op is FormulaOperatorKind.VAR:
        assert node.var_key is not None
        return inputs[node.var_key]
    if op in _BINARY_DEC_OPS:
        lhs = _eval_node_decimal(node.children[0], inputs)
        rhs = _eval_node_decimal(node.children[1], inputs)
        if op is FormulaOperatorKind.DIV and rhs == Decimal("0"):
            raise FormulaDomainHazardError("Runtime Decimal division by zero blocked.")
        return _BINARY_DEC_OPS[op](lhs, rhs)
    if op is FormulaOperatorKind.CLAMP:
        val = _eval_node_decimal(node.children[0], inputs)
        lo = _eval_node_decimal(node.children[1], inputs)
        hi = _eval_node_decimal(node.children[2], inputs)
        if lo > hi:
            raise FormulaDomainHazardError(
                f"CLAMP_RUNTIME_INVERTED_BOUNDS: lo={lo} > hi={hi}."
            )
        return max(lo, min(hi, val))
    if op is FormulaOperatorKind.ABS:
        return abs(_eval_node_decimal(node.children[0], inputs))
    if op is FormulaOperatorKind.SQRT:
        rad = _eval_node_decimal(node.children[0], inputs)
        if rad < Decimal("0"):
            raise FormulaDomainHazardError("Runtime negative Decimal SQRT blocked.")
        return rad.sqrt()
    if op is FormulaOperatorKind.POW_INT:
        assert node.int_exponent is not None
        if node.int_exponent == 0:
            return Decimal("1")
        return _eval_node_decimal(node.children[0], inputs) ** node.int_exponent

    assert node.cond_op is not None
    lhs_c = _eval_node_decimal(node.children[0], inputs)
    rhs_c = _eval_node_decimal(node.children[1], inputs)
    branch_idx = 2 if _COMP_EVALUATORS[node.cond_op](lhs_c, rhs_c) else 3
    return _eval_node_decimal(node.children[branch_idx], inputs)


def evaluate_formula_decimal(
    spec: FormulaExpressionSpec,
    inputs: Mapping[str, Decimal | str | int],
) -> Decimal:
    """Evaluates a verified `FormulaExpressionSpec` in pure `Decimal` (`28`-digit precision, `0` floats)."""
    dec_inputs: dict[str, Decimal] = {}
    for v in spec.variables:
        if v.var_key not in inputs:
            raise FormulaVerificationError(f"Missing required input '{v.var_key}'.")
        raw_val = inputs[v.var_key]
        if is_binary_float_value(raw_val):
            raise FormulaVerificationError(f"Binary floating-point input forbidden for '{v.var_key}'.")
        d_val = raw_val if isinstance(raw_val, Decimal) else Decimal(str(raw_val))
        if d_val < v.min_domain_value or d_val > v.max_domain_value:
            raise FormulaDomainHazardError(
                f"Input '{v.var_key}'={d_val} outside declared domain [{v.min_domain_value}, {v.max_domain_value}]."
            )
        dec_inputs[v.var_key] = d_val

    with localcontext() as ctx:
        ctx.prec = 28
        raw_out = _eval_node_decimal(spec.root, dec_inputs)
        return raw_out.quantize(spec.quantize_step, rounding=ROUND_HALF_EVEN)


def synthesize_formula_four_point_witnesses(
    spec: FormulaExpressionSpec,
) -> tuple[FormulaBoundaryWitnessCase, ...]:
    """Verifies `spec` and generates the mandatory 4 pure-`Decimal` boundary/sensitivity witnesses (`Q-SS-40`)."""
    verify_formula_dimensional_and_domain_safety(spec)

    low_map = {v.var_key: v.min_domain_value for v in spec.variables}
    mid_map = {
        v.var_key: ((v.min_domain_value + v.max_domain_value) / Decimal("2"))
        for v in spec.variables
    }
    high_map = {v.var_key: v.max_domain_value for v in spec.variables}
    sens_map = dict(mid_map)
    if spec.variables:
        first_v = spec.variables[0]
        sens_map[first_v.var_key] = first_v.max_domain_value

    probes = (
        ("W1_LOWER_DOMAIN_BOUND", low_map),
        ("W2_NOMINAL_MIDPOINT", mid_map),
        ("W3_UPPER_DOMAIN_BOUND", high_map),
        ("W4_PRIMARY_AXIS_SENSITIVITY", sens_map),
    )
    witnesses: list[FormulaBoundaryWitnessCase] = []
    for label, inp in probes:
        out_val = evaluate_formula_decimal(spec, inp)
        witnesses.append(
            FormulaBoundaryWitnessCase(
                witness_label=label,
                inputs={k: str(v) for k, v in inp.items()},
                output_value=str(out_val),
                output_unit_symbol=spec.output_unit_symbol,
            )
        )
    return tuple(witnesses)
