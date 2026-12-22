"""Single-Owner Ring-0 Contracts & Pure Evaluators for Unified 15-Gate Static Linker (C1..C15).

Layer 0 (`shared_kernel`): stdlib + sibling `shared_kernel` imports only (`0` upward imports,
`0` floats, `0` `math`, `0` `Any`, `0` mutable fields, `0` vertical nouns).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
import hashlib
import json
import re
from uuid import NAMESPACE_URL, UUID, uuid5

from src.core.shared_kernel.spatial import BPS_MAX, BPS_MIN, NormalizedBBoxBps
from src.core.shared_kernel.supply.supply_cover_noise_contracts import (
    AnchorCitedFamilyIdentity,
    CoverNoiseDiagnosticCode,
    LOGO_ONLY_AMBER_CLAMP_BPS,
    TenantCoverNoisePolicy,
    UNIVERSAL_SECTION_HEADING_DENY_PHRASES,
)
from src.core.shared_kernel.supply.supply_genome_contracts import TenantExecutionSubstrateScope
from src.core.shared_kernel.supply.supply_lexicon_contracts import (
    CANONICAL_FAMILY_ID_BPS,
    CanonicalLexiconNamespace,
    FamilyPhraseCoverageDisposition,
    INTERP_KMAX_FLOOR_BPS,
    LexicalAliasProvenance,
    LexiconHygieneErrorCode,
    PrefixAlignmentVerdict,
    WeightedLexiconEntry,
    WeightedLexiconPolicyConfig,
)
from src.core.shared_kernel.supply.supply_variability_contracts import (
    CoPrintedFamilyDiscriminator,
    MorphologyVariabilityErrorCode,
)

MAX_PROPOSED_PAYLOAD_JSON_BYTES: int = 32_768
MIN_HEADLINE_CHARS: int = 8
MAX_HEADLINE_CHARS: int = 240
MIN_TITLE_CHARS: int = 4
MAX_TITLE_CHARS: int = 160
MIN_SUMMARY_CHARS: int = 4
MAX_SUMMARY_CHARS: int = 1_000
MAX_DIAGNOSTICS_PER_GATE: int = 256
MAX_PROPOSALS_PER_REPORT: int = 2_048
MAX_DRG_TABLES_PER_REPORT: int = 256
MIN_EVIDENCE_PAGE: int = 1
MAX_EVIDENCE_PAGE: int = 10_000
MIN_EXPECTED_FAMILY_EPOCH: int = 0
MAX_EXPECTED_FAMILY_EPOCH: int = 1_000_000
MAX_COUNT_METRIC: int = 1_000_000
MAX_REPORT_ENTITY_COUNT: int = 100_000

_UUID_LOWER_RE = re.compile(r"\A[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z", re.ASCII)
_SHA256_HEX_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_DIAGNOSTIC_CODE_RE = re.compile(r"\A[A-Z][A-Z0-9_]{3,95}\Z", re.ASCII)
_FAMILY_CODE_RE = re.compile(r"\A[A-Z0-9][A-Z0-9_:-]{1,63}\Z", re.ASCII)
_OVERLAY_KIND_RE = re.compile(r"\A[A-Z][A-Z0-9_]{2,63}\Z", re.ASCII)
_TABLE_ID_RE = re.compile(r"\A[A-Z0-9][A-Z0-9_:-]{0,63}\Z", re.ASCII)
_NON_ALNUM_WS_RE = re.compile(r"[^a-z0-9]+", re.ASCII)
_MULTI_WS_RE = re.compile(r"\s+", re.ASCII)


class StaticLinkerGateCode(StrEnum):
    """Unified 15-Gate StaticCartridgeLinker preserving immutable C1..C11 + locked C12..C15."""

    C1_MORPHOLOGY_AND_G2 = "C1"
    C2_JOIN_ACYCLICITY = "C2"
    C3_PHYSICS_SATISFIABILITY = "C3"
    C4_CORROSION_COHERENCE = "C4"
    C5_CRUCIBLE_REGRESSION = "C5"
    C6_OPEN_WORLD_ESCAPE = "C6"
    C7_FABRICATION_BOUNDS = "C7"
    C8_ANCHOR_AND_TEMPLATE = "C8"
    C9_LEGACY_AND_SPARES = "C9"
    C10_MARKET_CHANNEL_LENS = "C10"
    C11_SKILL_PLAYBOOKS = "C11"
    C12_IDENTITY_AND_COPRINT = "C12"
    C13_LEXICON_AND_PREFIX = "C13"
    C14_TENANT_VERTICAL_ISOLATION = "C14"
    C15_COMPLETENESS_AND_MERKLE = "C15"


CANONICAL_LINKER_GATE_ORDER: tuple[StaticLinkerGateCode, ...] = tuple(StaticLinkerGateCode)


class DiagnosticProposalStatus(StrEnum):
    OPEN = "OPEN"
    ACCEPTED_TO_OVERLAY = "ACCEPTED_TO_OVERLAY"
    DISMISSED_WITH_REASON = "DISMISSED_WITH_REASON"
    SUPERSEDED = "SUPERSEDED"


class DiagnosticSeverity(StrEnum):
    HARD_BLOCK = "HARD_BLOCK"
    AMBER_WARNING = "AMBER_WARNING"
    INFO_ADVISORY = "INFO_ADVISORY"


class ProposedPatchOpKind(StrEnum):
    FIX_FAMILY_TITLE = "FIX_FAMILY_TITLE"
    SPLIT_COPRINT_DISCRIMINATOR = "SPLIT_COPRINT_DISCRIMINATOR"
    REPAIR_M7_MATRIX_BIJECTION = "REPAIR_M7_MATRIX_BIJECTION"
    PATCH_FAMILY_IDENTITY_AND_LEXICON = "PATCH_FAMILY_IDENTITY_AND_LEXICON"
    ADD_PREFIX_FENCE_GUARD = "ADD_PREFIX_FENCE_GUARD"
    PURGE_TENANT_OR_VERTICAL_BLEED = "PURGE_TENANT_OR_VERTICAL_BLEED"
    RATIFY_STRATUM_BETA_PACK = "RATIFY_STRATUM_BETA_PACK"
    REBIND_TEMPLATE_SAFETY_ANCHOR = "REBIND_TEMPLATE_SAFETY_ANCHOR"
    PIN_CONSUMABLE_SPARE_CLOSURE = "PIN_CONSUMABLE_SPARE_CLOSURE"
    RESOLVE_MARKET_LENS_COLLISION = "RESOLVE_MARKET_LENS_COLLISION"
    RERUN_LIVE_SPECIALIST_STEP = "RERUN_LIVE_SPECIALIST_STEP"
    MANUAL_STEWARD_ACTION = "MANUAL_STEWARD_ACTION"


class LinkerContractViolationCode(StrEnum):
    C14_STRATUM_ALPHA_VERTICAL_NOUN_LEAK = "C14_STRATUM_ALPHA_VERTICAL_NOUN_LEAK"
    C14_PACK_DIGEST_MISMATCH = "C14_PACK_DIGEST_MISMATCH"
    C14_UNBOUND_VERTICAL_PACK = "C14_UNBOUND_VERTICAL_PACK"
    C14_DRG_STATE_COUNT_MISMATCH = "C14_DRG_STATE_COUNT_MISMATCH"
    C14_CROSS_TENANT_STRATUM_GAMMA_LEAK = "C14_CROSS_TENANT_STRATUM_GAMMA_LEAK"
    C14_TENANT_ISOLATION_SCOPE_BREACH = "C14_TENANT_ISOLATION_SCOPE_BREACH"
    C15_STUB_OR_FALLBACK_SPECIALIST_OUTPUT = "C15_STUB_OR_FALLBACK_SPECIALIST_OUTPUT"
    C15_UNVERIFIED_OR_UNGROUNDED_OVERRIDE = "C15_UNVERIFIED_OR_UNGROUNDED_OVERRIDE"
    C15_INVALID_MERKLE_LEAF_DIGEST = "C15_INVALID_MERKLE_LEAF_DIGEST"
    C15_C11_SKILLS_PRE_SEAL_NOT_CLOSED = "C15_C11_SKILLS_PRE_SEAL_NOT_CLOSED"
    C15_UPSTREAM_GATE_BYPASS_OR_FAILURE = "C15_UPSTREAM_GATE_BYPASS_OR_FAILURE"
    LINKER_REPORT_INCOMPLETE_GATE_SET = "LINKER_REPORT_INCOMPLETE_GATE_SET"
    LINKER_REPORT_DUPLICATE_GATE_CODE = "LINKER_REPORT_DUPLICATE_GATE_CODE"
    LINKER_CONTRACT_VALIDATION_FAILED = "LINKER_CONTRACT_VALIDATION_FAILED"


class SupplyPlaybookDomainScope(StrEnum):
    INTAKE_TRIAGE = "INTAKE_TRIAGE"
    REQUIREMENTS_COMPLIANCE = "REQUIREMENTS_COMPLIANCE"
    TECHNICAL_ENGINEERING = "TECHNICAL_ENGINEERING"
    SOURCING_COSTING = "SOURCING_COSTING"
    COMMERCIAL_PRICING = "COMMERCIAL_PRICING"
    COMMERCIAL_TERMS_RISK = "COMMERCIAL_TERMS_RISK"
    PROPOSAL_CLOSURE = "PROPOSAL_CLOSURE"
    CATALOG_STEWARDSHIP = "CATALOG_STEWARDSHIP"


class StaticLinkerContractError(ValueError):
    def __init__(self, code: LinkerContractViolationCode, detail: str) -> None:
        self.code = code
        super().__init__(f"{code.value}: {detail}")


_VAL_ERR = LinkerContractViolationCode.LINKER_CONTRACT_VALIDATION_FAILED


def _fail(code: LinkerContractViolationCode, detail: str) -> StaticLinkerContractError:
    return StaticLinkerContractError(code, detail)


def _req_int(val: object, name: str, lo: int, hi: int) -> int:
    if isinstance(val, bool) or not isinstance(val, int) or not (lo <= val <= hi):
        raise _fail(_VAL_ERR, f"{name}={val!r} must be strict int in [{lo}, {hi}].")
    return val


def _req_bool(val: object, name: str) -> bool:
    if type(val) is not bool:
        raise _fail(_VAL_ERR, f"{name} must be strict bool.")
    return val


def _coerce_uuid(val: object, name: str) -> UUID:
    if isinstance(val, UUID):
        return val
    if type(val) is str and _UUID_LOWER_RE.fullmatch(val) is not None:
        return UUID(val)
    raise _fail(_VAL_ERR, f"{name} must be UUID or canonical lowercase UUID str.")


def _req_sha256(val: object, name: str) -> str:
    if type(val) is not str or _SHA256_HEX_RE.fullmatch(val) is None:
        raise _fail(_VAL_ERR, f"{name} must be 64 lowercase hex chars.")
    return val


def _assert_no_floats(node: object, path: str = "$") -> None:
    if isinstance(node, bool) or node is None or type(node) in (int, str):
        return
    if isinstance(node, dict):
        for k, v in node.items():
            if type(k) is not str:
                raise _fail(_VAL_ERR, f"JSON key at {path} must be str.")
            _assert_no_floats(v, f"{path}.{k}")
        return
    if isinstance(node, (list, tuple)):
        for i, item in enumerate(node):
            _assert_no_floats(item, f"{path}[{i}]")
        return
    raise _fail(_VAL_ERR, f"Non-exact JSON type {type(node).__name__} at {path}.")


def canonicalize_linker_jcs_str(obj: object) -> str:
    """Deterministic RFC-8785 compact JSON serializer (`0` floats)."""
    _assert_no_floats(obj)
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _req_tuple(val: object, name: str) -> tuple[object, ...]:
    if type(val) is not tuple:
        raise _fail(_VAL_ERR, f"{name} must be immutable tuple (mutable {type(val).__name__} forbidden).")
    return val


def _req_nonblank_single_line_str(val: object, name: str, lo: int, hi: int) -> str:
    if type(val) is not str or not (lo <= len(val) <= hi) or not val.strip() or "\n" in val or "\r" in val:
        raise _fail(_VAL_ERR, f"{name} must be non-blank single-line str in [{lo}, {hi}] chars.")
    return val


def _validate_payload_json(raw: object) -> str:
    if type(raw) is not str or "\n" in raw or "\r" in raw or not (2 <= len(raw.encode("utf-8")) <= MAX_PROPOSED_PAYLOAD_JSON_BYTES):
        raise _fail(_VAL_ERR, "proposed_payload_json must be single-line UTF-8 str in 2..32768 bytes.")
    try:
        parsed: object = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise _fail(_VAL_ERR, f"proposed_payload_json invalid JSON: {exc.msg}.") from exc
    if not isinstance(parsed, dict):
        raise _fail(_VAL_ERR, "proposed_payload_json must decode to JSON object.")
    _assert_no_floats(parsed, "proposed_payload_json")
    return raw


def _coerce_bbox(raw: object, *, allow_wire_list: bool = False) -> NormalizedBBoxBps | None:
    if raw is None:
        return None
    if isinstance(raw, NormalizedBBoxBps):
        x0 = _req_int(raw.x0_bps, "x0_bps", BPS_MIN, BPS_MAX)
        y0 = _req_int(raw.y0_bps, "y0_bps", BPS_MIN, BPS_MAX)
        x1 = _req_int(raw.x1_bps, "x1_bps", BPS_MIN, BPS_MAX)
        y1 = _req_int(raw.y1_bps, "y1_bps", BPS_MIN, BPS_MAX)
        if x0 > x1 or y0 > y1:
            raise _fail(_VAL_ERR, "evidence_bbox_bps coordinates must satisfy x0 <= x1 and y0 <= y1.")
        if raw.poly8_bps is not None:
            if type(raw.poly8_bps) is not tuple or len(raw.poly8_bps) != 8:
                raise _fail(_VAL_ERR, "poly8_bps on NormalizedBBoxBps must be immutable 8-int tuple.")
            for i, v in enumerate(raw.poly8_bps):
                _req_int(v, f"poly8_bps[{i}]", BPS_MIN, BPS_MAX)
        return raw
    if not isinstance(raw, Mapping):
        raise _fail(_VAL_ERR, "evidence_bbox_bps invalid type.")
    req = frozenset({"x0_bps", "y0_bps", "x1_bps", "y1_bps"})
    rk = frozenset(raw.keys())
    if not req.issubset(rk) or not rk.issubset(req | {"poly8_bps"}):
        raise _fail(_VAL_ERR, "evidence_bbox_bps keys invalid.")
    x0 = _req_int(raw["x0_bps"], "x0_bps", BPS_MIN, BPS_MAX)
    y0 = _req_int(raw["y0_bps"], "y0_bps", BPS_MIN, BPS_MAX)
    x1 = _req_int(raw["x1_bps"], "x1_bps", BPS_MIN, BPS_MAX)
    y1 = _req_int(raw["y1_bps"], "y1_bps", BPS_MIN, BPS_MAX)
    pr = raw.get("poly8_bps")
    poly8: tuple[int, int, int, int, int, int, int, int] | None = None
    if pr is not None:
        ok_seq = isinstance(pr, (list, tuple)) if allow_wire_list else (type(pr) is tuple)
        if not ok_seq or len(pr) != 8:
            raise _fail(_VAL_ERR, "poly8_bps must have 8 strict integers.")
        p = tuple(_req_int(v, f"poly8_bps[{i}]", BPS_MIN, BPS_MAX) for i, v in enumerate(pr))
        poly8 = (p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7])
    try:
        return NormalizedBBoxBps(x0_bps=x0, y0_bps=y0, x1_bps=x1, y1_bps=y1, poly8_bps=poly8)
    except ValueError as exc:
        raise _fail(_VAL_ERR, str(exc)) from exc


def _norm_text(raw: str) -> str:
    return _MULTI_WS_RE.sub(" ", _NON_ALNUM_WS_RE.sub(" ", raw.casefold())).strip()


def _edit_le_1(a: str, b: str) -> bool:
    if a == b:
        return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        d = [i for i in range(la) if a[i] != b[i]]
        return len(d) == 1 or (len(d) == 2 and d[1] == d[0] + 1 and a[d[0]] == b[d[1]] and a[d[1]] == b[d[0]])
    s, t = (a, b) if la < lb else (b, a)
    i = j = e = 0
    while i < len(s) and j < len(t):
        if s[i] == t[j]:
            i, j = i + 1, j + 1
        else:
            e += 1
            if e > 1:
                return False
            j += 1
    return True


def _matches_brand_phrase(
    nt: str, toks: list[str], bp: str, *, fuzzy_max_ed: int, min_tok_len: int
) -> bool:
    """Exact + bounded fuzzy brand check without vacuous `all([]) == True` false positives (`SP-25`)."""
    if nt == bp:
        return True
    if fuzzy_max_ed < 1:
        return False
    if len(nt) >= min_tok_len and len(bp) >= min_tok_len and _edit_le_1(nt, bp):
        return True
    bp_toks = bp.split()
    if not toks or len(toks) != len(bp_toks):
        return False
    if not any(len(t) >= min_tok_len and len(b) >= min_tok_len for t, b in zip(toks, bp_toks)):
        return False
    return all(
        _edit_le_1(t, b) if (len(t) >= min_tok_len and len(b) >= min_tok_len) else (t == b)
        for t, b in zip(toks, bp_toks)
    )


def _expected_fanout_bps(policy: WeightedLexiconPolicyConfig, k: int) -> int:
    wm = dict(policy.fanout_weight_bps_by_k)
    if k in wm:
        return wm[k]
    if 4 < k <= policy.k_max_family_fanout and 4 in wm:
        k4, fl = wm[4], max(policy.concept_category_weight_bps + 100, INTERP_KMAX_FLOOR_BPS)
        return k4 - ((k4 - fl) * (k - 4)) // (policy.k_max_family_fanout - 4)
    return policy.concept_category_weight_bps


@dataclass(frozen=True, slots=True)
class ConsumableSpareRequirementSpec:
    """Data-driven C9 consumable spare rule injected from signed Stratum-beta packs."""

    spare_kit_category: str
    required_host_capability_tag: str
    mandatory_sizing_params: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if type(self.spare_kit_category) is not str or not _DIAGNOSTIC_CODE_RE.fullmatch(self.spare_kit_category):
            raise _fail(_VAL_ERR, "Invalid spare_kit_category.")
        if type(self.required_host_capability_tag) is not str or not _DIAGNOSTIC_CODE_RE.fullmatch(self.required_host_capability_tag):
            raise _fail(_VAL_ERR, "Invalid required_host_capability_tag.")
        params = _req_tuple(self.mandatory_sizing_params, "mandatory_sizing_params")
        if any(type(p) is not str or not p.strip() for p in params):
            raise _fail(_VAL_ERR, "mandatory_sizing_params entries must be non-blank str.")


def compute_diagnostic_fingerprint(
    *, tenant_id: UUID, build_id: UUID, gate_code: StaticLinkerGateCode,
    family_code: str, diagnostic_code: str, proposed_patch_op: ProposedPatchOpKind, proposed_payload_json: str,
) -> str:
    """Deterministic 64-hex SHA-256 dedupe fingerprint matching PG16 `064` UNIQUE key."""
    tid = _coerce_uuid(tenant_id, "tenant_id")
    bid = _coerce_uuid(build_id, "build_id")
    if not isinstance(gate_code, StaticLinkerGateCode):
        raise _fail(_VAL_ERR, "gate_code must be StaticLinkerGateCode.")
    if type(family_code) is not str or _FAMILY_CODE_RE.fullmatch(family_code) is None:
        raise _fail(_VAL_ERR, "Invalid family_code.")
    if type(diagnostic_code) is not str or _DIAGNOSTIC_CODE_RE.fullmatch(diagnostic_code) is None:
        raise _fail(_VAL_ERR, "Invalid diagnostic_code.")
    if not isinstance(proposed_patch_op, ProposedPatchOpKind):
        raise _fail(_VAL_ERR, "proposed_patch_op must be ProposedPatchOpKind.")
    validated_json = _validate_payload_json(proposed_payload_json)
    env = {
        "build_id": str(bid), "diagnostic_code": diagnostic_code, "family_code": family_code,
        "gate_code": gate_code.value, "proposed_patch_op": proposed_patch_op.value,
        "proposed_payload_jcs": canonicalize_linker_jcs_str(json.loads(validated_json)), "tenant_id": str(tid),
    }
    return hashlib.sha256(canonicalize_linker_jcs_str(env).encode("utf-8")).hexdigest()


def compute_deterministic_proposal_uuid(
    *, tenant_id: UUID, build_id: UUID, gate_code: StaticLinkerGateCode, family_code: str, diagnostic_fingerprint: str,
) -> UUID:
    tid = _coerce_uuid(tenant_id, "tenant_id")
    bid = _coerce_uuid(build_id, "build_id")
    if not isinstance(gate_code, StaticLinkerGateCode):
        raise _fail(_VAL_ERR, "gate_code must be StaticLinkerGateCode.")
    if type(family_code) is not str or _FAMILY_CODE_RE.fullmatch(family_code) is None:
        raise _fail(_VAL_ERR, "Invalid family_code.")
    fp = _req_sha256(diagnostic_fingerprint, "diagnostic_fingerprint")
    return uuid5(NAMESPACE_URL, f"supply-linker-proposal:{tid}:{bid}:{gate_code.value}:{family_code}:{fp}")


@dataclass(frozen=True, slots=True)
class CompilerDiagnosticProposalDto:
    """Immutable structured diagnostic proposal emitted by StaticCartridgeLinker C1..C15."""

    proposal_id: UUID
    tenant_id: UUID
    build_id: UUID
    gate_code: StaticLinkerGateCode
    severity: DiagnosticSeverity
    diagnostic_code: str
    family_code: str
    headline: str
    evidence_page: int | None
    evidence_bbox_bps: NormalizedBBoxBps | None
    proposed_overlay_kind: str
    proposed_patch_op: ProposedPatchOpKind
    proposed_payload_json: str
    diagnostic_fingerprint: str
    expected_family_epoch: int
    status: DiagnosticProposalStatus
    auto_fix_eligible: bool = False
    human_signoff_required: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "proposal_id", _coerce_uuid(self.proposal_id, "proposal_id"))
        object.__setattr__(self, "tenant_id", _coerce_uuid(self.tenant_id, "tenant_id"))
        object.__setattr__(self, "build_id", _coerce_uuid(self.build_id, "build_id"))
        try:
            gate = self.gate_code if isinstance(self.gate_code, StaticLinkerGateCode) else StaticLinkerGateCode(self.gate_code)
            sev = self.severity if isinstance(self.severity, DiagnosticSeverity) else DiagnosticSeverity(self.severity)
            op = self.proposed_patch_op if isinstance(self.proposed_patch_op, ProposedPatchOpKind) else ProposedPatchOpKind(self.proposed_patch_op)
            st = self.status if isinstance(self.status, DiagnosticProposalStatus) else DiagnosticProposalStatus(self.status)
        except ValueError as exc:
            raise _fail(_VAL_ERR, str(exc)) from exc
        object.__setattr__(self, "gate_code", gate)
        object.__setattr__(self, "severity", sev)
        object.__setattr__(self, "proposed_patch_op", op)
        object.__setattr__(self, "status", st)
        if type(self.diagnostic_code) is not str or _DIAGNOSTIC_CODE_RE.fullmatch(self.diagnostic_code) is None:
            raise _fail(_VAL_ERR, "Invalid diagnostic_code.")
        if type(self.family_code) is not str or _FAMILY_CODE_RE.fullmatch(self.family_code) is None:
            raise _fail(_VAL_ERR, "Invalid family_code.")
        _req_nonblank_single_line_str(self.headline, "headline", MIN_HEADLINE_CHARS, MAX_HEADLINE_CHARS)
        if self.evidence_page is not None:
            _req_int(self.evidence_page, "evidence_page", MIN_EVIDENCE_PAGE, MAX_EVIDENCE_PAGE)
        object.__setattr__(self, "evidence_bbox_bps", _coerce_bbox(self.evidence_bbox_bps))
        if type(self.proposed_overlay_kind) is not str or _OVERLAY_KIND_RE.fullmatch(self.proposed_overlay_kind) is None:
            raise _fail(_VAL_ERR, "Invalid proposed_overlay_kind.")
        _validate_payload_json(self.proposed_payload_json)
        _req_sha256(self.diagnostic_fingerprint, "diagnostic_fingerprint")
        _req_int(self.expected_family_epoch, "expected_family_epoch", MIN_EXPECTED_FAMILY_EPOCH, MAX_EXPECTED_FAMILY_EPOCH)
        af = _req_bool(self.auto_fix_eligible, "auto_fix_eligible")
        hs = _req_bool(self.human_signoff_required, "human_signoff_required")
        if sev is DiagnosticSeverity.HARD_BLOCK and (not hs or af):
            raise _fail(_VAL_ERR, "HARD_BLOCK requires human_signoff_required=True and auto_fix_eligible=False.")

    @classmethod
    def from_wire_dict(cls, data: Mapping[str, object]) -> CompilerDiagnosticProposalDto:
        if not isinstance(data, Mapping):
            raise _fail(_VAL_ERR, "CompilerDiagnosticProposalDto wire payload must be object.")
        req_keys = frozenset({
            "proposal_id", "tenant_id", "build_id", "gate_code", "severity", "diagnostic_code",
            "family_code", "headline", "evidence_page", "evidence_bbox_bps", "proposed_overlay_kind",
            "proposed_patch_op", "proposed_payload_json", "diagnostic_fingerprint",
            "expected_family_epoch", "status", "auto_fix_eligible", "human_signoff_required",
        })
        if frozenset(data.keys()) != req_keys:
            raise _fail(_VAL_ERR, "CompilerDiagnosticProposalDto wire keys mismatch.")
        return cls(
            proposal_id=_coerce_uuid(data["proposal_id"], "proposal_id"),
            tenant_id=_coerce_uuid(data["tenant_id"], "tenant_id"),
            build_id=_coerce_uuid(data["build_id"], "build_id"),
            gate_code=data["gate_code"],  # type: ignore[arg-type]
            severity=data["severity"],  # type: ignore[arg-type]
            diagnostic_code=data["diagnostic_code"],  # type: ignore[arg-type]
            family_code=data["family_code"],  # type: ignore[arg-type]
            headline=data["headline"],  # type: ignore[arg-type]
            evidence_page=data["evidence_page"],  # type: ignore[arg-type]
            evidence_bbox_bps=_coerce_bbox(data["evidence_bbox_bps"], allow_wire_list=True),
            proposed_overlay_kind=data["proposed_overlay_kind"],  # type: ignore[arg-type]
            proposed_patch_op=data["proposed_patch_op"],  # type: ignore[arg-type]
            proposed_payload_json=data["proposed_payload_json"],  # type: ignore[arg-type]
            diagnostic_fingerprint=data["diagnostic_fingerprint"],  # type: ignore[arg-type]
            expected_family_epoch=data["expected_family_epoch"],  # type: ignore[arg-type]
            status=data["status"],  # type: ignore[arg-type]
            auto_fix_eligible=data["auto_fix_eligible"],  # type: ignore[arg-type]
            human_signoff_required=data["human_signoff_required"],  # type: ignore[arg-type]
        )

    def to_wire_dict(self) -> dict[str, object]:
        bb: dict[str, object] | None = None
        if self.evidence_bbox_bps is not None:
            bb = {"x0_bps": self.evidence_bbox_bps.x0_bps, "y0_bps": self.evidence_bbox_bps.y0_bps, "x1_bps": self.evidence_bbox_bps.x1_bps, "y1_bps": self.evidence_bbox_bps.y1_bps}
            if self.evidence_bbox_bps.poly8_bps is not None:
                bb["poly8_bps"] = list(self.evidence_bbox_bps.poly8_bps)
        return {
            "proposal_id": str(self.proposal_id), "tenant_id": str(self.tenant_id), "build_id": str(self.build_id),
            "gate_code": self.gate_code.value, "severity": self.severity.value, "diagnostic_code": self.diagnostic_code,
            "family_code": self.family_code, "headline": self.headline, "evidence_page": self.evidence_page,
            "evidence_bbox_bps": bb, "proposed_overlay_kind": self.proposed_overlay_kind,
            "proposed_patch_op": self.proposed_patch_op.value, "proposed_payload_json": self.proposed_payload_json,
            "diagnostic_fingerprint": self.diagnostic_fingerprint, "expected_family_epoch": self.expected_family_epoch,
            "status": self.status.value, "auto_fix_eligible": self.auto_fix_eligible, "human_signoff_required": self.human_signoff_required,
        }


@dataclass(frozen=True, slots=True)
class StaticLinkerGateOutcomeDto:
    gate_code: StaticLinkerGateCode
    title: str
    passed: bool
    severity_if_failed: DiagnosticSeverity
    summary: str
    diagnostic_codes: tuple[str, ...] = ()
    evaluated_item_count: int = 0
    failed_item_count: int = 0

    def __post_init__(self) -> None:
        try:
            gate = self.gate_code if isinstance(self.gate_code, StaticLinkerGateCode) else StaticLinkerGateCode(self.gate_code)
            sev = self.severity_if_failed if isinstance(self.severity_if_failed, DiagnosticSeverity) else DiagnosticSeverity(self.severity_if_failed)
        except ValueError as exc:
            raise _fail(_VAL_ERR, str(exc)) from exc
        object.__setattr__(self, "gate_code", gate)
        object.__setattr__(self, "severity_if_failed", sev)
        _req_nonblank_single_line_str(self.title, "title", MIN_TITLE_CHARS, MAX_TITLE_CHARS)
        pb = _req_bool(self.passed, "passed")
        _req_nonblank_single_line_str(self.summary, "summary", MIN_SUMMARY_CHARS, MAX_SUMMARY_CHARS)
        codes = _req_tuple(self.diagnostic_codes, "diagnostic_codes")
        if len(codes) > MAX_DIAGNOSTICS_PER_GATE or any(type(c) is not str or _DIAGNOSTIC_CODE_RE.fullmatch(c) is None for c in codes):
            raise _fail(_VAL_ERR, "Invalid diagnostic_codes.")
        _req_int(self.evaluated_item_count, "evaluated_item_count", 0, MAX_COUNT_METRIC)
        fc = _req_int(self.failed_item_count, "failed_item_count", 0, MAX_COUNT_METRIC)
        if pb and (fc != 0 or len(codes) != 0):
            raise _fail(_VAL_ERR, f"Passing gate {gate.value} cannot carry failures/codes.")
        if not pb and (len(codes) < 1 or fc < 1):
            raise _fail(_VAL_ERR, f"Failing gate {gate.value} requires >= 1 diagnostic code and failed_item_count >= 1.")

    @classmethod
    def from_wire_dict(cls, data: Mapping[str, object]) -> StaticLinkerGateOutcomeDto:
        if not isinstance(data, Mapping):
            raise _fail(_VAL_ERR, "StaticLinkerGateOutcomeDto wire payload must be object.")
        req_keys = frozenset({
            "gate_code", "title", "passed", "severity_if_failed",
            "summary", "diagnostic_codes", "evaluated_item_count", "failed_item_count",
        })
        if frozenset(data.keys()) != req_keys:
            raise _fail(_VAL_ERR, "StaticLinkerGateOutcomeDto wire keys mismatch.")
        raw_codes = data["diagnostic_codes"]
        if not isinstance(raw_codes, (list, tuple)):
            raise _fail(_VAL_ERR, "diagnostic_codes wire payload must be array.")
        return cls(
            gate_code=data["gate_code"],  # type: ignore[arg-type]
            title=data["title"],  # type: ignore[arg-type]
            passed=data["passed"],  # type: ignore[arg-type]
            severity_if_failed=data["severity_if_failed"],  # type: ignore[arg-type]
            summary=data["summary"],  # type: ignore[arg-type]
            diagnostic_codes=tuple(raw_codes),
            evaluated_item_count=data["evaluated_item_count"],  # type: ignore[arg-type]
            failed_item_count=data["failed_item_count"],  # type: ignore[arg-type]
        )

    def to_wire_dict(self) -> dict[str, object]:
        return {
            "gate_code": self.gate_code.value, "title": self.title, "passed": self.passed,
            "severity_if_failed": self.severity_if_failed.value, "summary": self.summary,
            "diagnostic_codes": list(self.diagnostic_codes), "evaluated_item_count": self.evaluated_item_count,
            "failed_item_count": self.failed_item_count,
        }


@dataclass(frozen=True, slots=True)
class DrgTableStateCountEntry:
    table_id: str
    verified_state_count: int

    def __post_init__(self) -> None:
        if type(self.table_id) is not str or _TABLE_ID_RE.fullmatch(self.table_id) is None:
            raise _fail(_VAL_ERR, "Invalid table_id.")
        _req_int(self.verified_state_count, "verified_state_count", 0, MAX_REPORT_ENTITY_COUNT)

    @classmethod
    def from_wire_dict(cls, data: Mapping[str, object]) -> DrgTableStateCountEntry:
        if not isinstance(data, Mapping) or frozenset(data.keys()) != frozenset({"table_id", "verified_state_count"}):
            raise _fail(_VAL_ERR, "DrgTableStateCountEntry wire keys mismatch.")
        return cls(
            table_id=data["table_id"],  # type: ignore[arg-type]
            verified_state_count=data["verified_state_count"],  # type: ignore[arg-type]
        )

    def to_wire_dict(self) -> dict[str, object]:
        return {"table_id": self.table_id, "verified_state_count": self.verified_state_count}


def compute_linker_report_sha256(
    *, tenant_id: UUID, build_id: UUID, all_gates_c1_to_c15_passed: bool, promoted_family_count: int,
    quarantined_hold_family_count: int, total_drg_verified_states: int, drg_table_counts: tuple[DrgTableStateCountEntry, ...],
    c11_leaf_skills_sha256: str, gate_outcomes: tuple[StaticLinkerGateOutcomeDto, ...], diagnostic_proposals: tuple[CompilerDiagnosticProposalDto, ...],
) -> str:
    tid = _coerce_uuid(tenant_id, "tenant_id")
    bid = _coerce_uuid(build_id, "build_id")
    all_ok = _req_bool(all_gates_c1_to_c15_passed, "all_gates_c1_to_c15_passed")
    pf = _req_int(promoted_family_count, "promoted_family_count", 0, MAX_REPORT_ENTITY_COUNT)
    qf = _req_int(quarantined_hold_family_count, "quarantined_hold_family_count", 0, MAX_REPORT_ENTITY_COUNT)
    tot_drg = _req_int(total_drg_verified_states, "total_drg_verified_states", 0, MAX_REPORT_ENTITY_COUNT)
    c11_sha = _req_sha256(c11_leaf_skills_sha256, "c11_leaf_skills_sha256")
    drgs = _req_tuple(drg_table_counts, "drg_table_counts")
    if any(not isinstance(d, DrgTableStateCountEntry) for d in drgs):
        raise _fail(_VAL_ERR, "drg_table_counts items must be DrgTableStateCountEntry.")
    outs = _req_tuple(gate_outcomes, "gate_outcomes")
    if any(not isinstance(g, StaticLinkerGateOutcomeDto) for g in outs):
        raise _fail(_VAL_ERR, "gate_outcomes items must be StaticLinkerGateOutcomeDto.")
    props = _req_tuple(diagnostic_proposals, "diagnostic_proposals")
    if any(not isinstance(p, CompilerDiagnosticProposalDto) for p in props):
        raise _fail(_VAL_ERR, "diagnostic_proposals items must be CompilerDiagnosticProposalDto.")
    body = {
        "all_gates_c1_to_c15_passed": all_ok, "build_id": str(bid),
        "c11_leaf_skills_sha256": c11_sha, "diagnostic_proposals": [p.to_wire_dict() for p in diagnostic_proposals],
        "drg_table_counts": [d.to_wire_dict() for d in drg_table_counts], "gate_outcomes": [g.to_wire_dict() for g in gate_outcomes],
        "promoted_family_count": pf, "quarantined_hold_family_count": qf,
        "tenant_id": str(tid), "total_drg_verified_states": tot_drg,
    }
    return hashlib.sha256(canonicalize_linker_jcs_str(body).encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class StaticCartridgeLinkerReportDto:
    """Tamper-evident 15-Gate StaticCartridgeLinker receipt pinned into Leaf C5."""

    tenant_id: UUID
    build_id: UUID
    all_gates_c1_to_c15_passed: bool
    promoted_family_count: int
    quarantined_hold_family_count: int
    total_drg_verified_states: int
    drg_table_counts: tuple[DrgTableStateCountEntry, ...]
    c11_leaf_skills_sha256: str
    gate_outcomes: tuple[StaticLinkerGateOutcomeDto, ...]
    diagnostic_proposals: tuple[CompilerDiagnosticProposalDto, ...]
    report_sha256: str

    def __post_init__(self) -> None:
        tid = _coerce_uuid(self.tenant_id, "tenant_id")
        bid = _coerce_uuid(self.build_id, "build_id")
        object.__setattr__(self, "tenant_id", tid)
        object.__setattr__(self, "build_id", bid)
        all_ok = _req_bool(self.all_gates_c1_to_c15_passed, "all_gates_c1_to_c15_passed")
        _req_int(self.promoted_family_count, "promoted_family_count", 0, MAX_REPORT_ENTITY_COUNT)
        _req_int(self.quarantined_hold_family_count, "quarantined_hold_family_count", 0, MAX_REPORT_ENTITY_COUNT)
        tot_drg = _req_int(self.total_drg_verified_states, "total_drg_verified_states", 0, MAX_REPORT_ENTITY_COUNT)
        drgs_raw = _req_tuple(self.drg_table_counts, "drg_table_counts")
        if any(not isinstance(e, DrgTableStateCountEntry) for e in drgs_raw):
            raise _fail(_VAL_ERR, "drg_table_counts items must be DrgTableStateCountEntry.")
        drgs: tuple[DrgTableStateCountEntry, ...] = self.drg_table_counts
        if len(drgs) > MAX_DRG_TABLES_PER_REPORT or len({e.table_id for e in drgs}) != len(drgs) or (drgs and sum(e.verified_state_count for e in drgs) != tot_drg):
            raise _fail(_VAL_ERR, "Invalid drg_table_counts or total_drg_verified_states sum mismatch.")
        _req_sha256(self.c11_leaf_skills_sha256, "c11_leaf_skills_sha256")
        outcomes_raw = _req_tuple(self.gate_outcomes, "gate_outcomes")
        if any(not isinstance(g, StaticLinkerGateOutcomeDto) for g in outcomes_raw):
            raise _fail(_VAL_ERR, "gate_outcomes items must be StaticLinkerGateOutcomeDto.")
        outcomes: tuple[StaticLinkerGateOutcomeDto, ...] = self.gate_outcomes
        seen: set[StaticLinkerGateCode] = set()
        for g in outcomes:
            if g.gate_code in seen:
                raise _fail(LinkerContractViolationCode.LINKER_REPORT_DUPLICATE_GATE_CODE, f"Duplicate {g.gate_code.value}.")
            seen.add(g.gate_code)
        if tuple(g.gate_code for g in outcomes) != CANONICAL_LINKER_GATE_ORDER:
            raise _fail(LinkerContractViolationCode.LINKER_REPORT_INCOMPLETE_GATE_SET, "Exact ordered C1..C15 required.")
        props_raw = _req_tuple(self.diagnostic_proposals, "diagnostic_proposals")
        if any(not isinstance(p, CompilerDiagnosticProposalDto) for p in props_raw):
            raise _fail(_VAL_ERR, "diagnostic_proposals items must be CompilerDiagnosticProposalDto.")
        props: tuple[CompilerDiagnosticProposalDto, ...] = self.diagnostic_proposals
        if len(props) > MAX_PROPOSALS_PER_REPORT:
            raise _fail(_VAL_ERR, "diagnostic_proposals exceeds limit.")
        if any(p.tenant_id != tid or p.build_id != bid for p in props):
            raise _fail(LinkerContractViolationCode.C14_TENANT_ISOLATION_SCOPE_BREACH, "Proposal tenant/build mismatch.")
        if all_ok != (all(g.passed for g in outcomes) and not any(p.severity is DiagnosticSeverity.HARD_BLOCK for p in props)):
            raise _fail(LinkerContractViolationCode.C15_UPSTREAM_GATE_BYPASS_OR_FAILURE, "all_gates_c1_to_c15_passed contradicts outcomes/HARD_BLOCK.")
        _req_sha256(self.report_sha256, "report_sha256")
        exp_sha = compute_linker_report_sha256(
            tenant_id=tid, build_id=bid, all_gates_c1_to_c15_passed=all_ok, promoted_family_count=self.promoted_family_count,
            quarantined_hold_family_count=self.quarantined_hold_family_count, total_drg_verified_states=tot_drg,
            drg_table_counts=drgs, c11_leaf_skills_sha256=self.c11_leaf_skills_sha256, gate_outcomes=outcomes, diagnostic_proposals=props,
        )
        if self.report_sha256 != exp_sha:
            raise _fail(LinkerContractViolationCode.C15_INVALID_MERKLE_LEAF_DIGEST, "report_sha256 mismatch.")

    @classmethod
    def from_wire_dict(cls, data: Mapping[str, object]) -> StaticCartridgeLinkerReportDto:
        if not isinstance(data, Mapping):
            raise _fail(_VAL_ERR, "StaticCartridgeLinkerReportDto wire payload must be object.")
        req_keys = frozenset({
            "tenant_id", "build_id", "all_gates_c1_to_c15_passed", "promoted_family_count",
            "quarantined_hold_family_count", "total_drg_verified_states", "drg_table_counts",
            "c11_leaf_skills_sha256", "gate_outcomes", "diagnostic_proposals", "report_sha256",
        })
        if frozenset(data.keys()) != req_keys:
            raise _fail(_VAL_ERR, "StaticCartridgeLinkerReportDto wire keys mismatch.")
        raw_drg, raw_out, raw_prop = data["drg_table_counts"], data["gate_outcomes"], data["diagnostic_proposals"]
        if not isinstance(raw_drg, (list, tuple)) or not isinstance(raw_out, (list, tuple)) or not isinstance(raw_prop, (list, tuple)):
            raise _fail(_VAL_ERR, "Wire collections must be JSON arrays.")
        return cls(
            tenant_id=_coerce_uuid(data["tenant_id"], "tenant_id"),
            build_id=_coerce_uuid(data["build_id"], "build_id"),
            all_gates_c1_to_c15_passed=data["all_gates_c1_to_c15_passed"],  # type: ignore[arg-type]
            promoted_family_count=data["promoted_family_count"],  # type: ignore[arg-type]
            quarantined_hold_family_count=data["quarantined_hold_family_count"],  # type: ignore[arg-type]
            total_drg_verified_states=data["total_drg_verified_states"],  # type: ignore[arg-type]
            drg_table_counts=tuple(DrgTableStateCountEntry.from_wire_dict(e) for e in raw_drg),
            c11_leaf_skills_sha256=data["c11_leaf_skills_sha256"],  # type: ignore[arg-type]
            gate_outcomes=tuple(StaticLinkerGateOutcomeDto.from_wire_dict(g) for g in raw_out),
            diagnostic_proposals=tuple(CompilerDiagnosticProposalDto.from_wire_dict(p) for p in raw_prop),
            report_sha256=data["report_sha256"],  # type: ignore[arg-type]
        )

    def to_wire_dict(self) -> dict[str, object]:
        return {
            "tenant_id": str(self.tenant_id), "build_id": str(self.build_id), "all_gates_c1_to_c15_passed": self.all_gates_c1_to_c15_passed,
            "promoted_family_count": self.promoted_family_count, "quarantined_hold_family_count": self.quarantined_hold_family_count,
            "total_drg_verified_states": self.total_drg_verified_states, "drg_table_counts": [d.to_wire_dict() for d in self.drg_table_counts],
            "c11_leaf_skills_sha256": self.c11_leaf_skills_sha256, "gate_outcomes": [g.to_wire_dict() for g in self.gate_outcomes],
            "diagnostic_proposals": [p.to_wire_dict() for p in self.diagnostic_proposals], "report_sha256": self.report_sha256,
        }


@dataclass(frozen=True, slots=True)
class CoprintFamilyCheckRecord:
    family_code: str
    source_artifact_sha256: str
    display_title: str
    option_fingerprint_sha256: str
    discriminator: CoPrintedFamilyDiscriminator | None
    expected_family_epoch: int = 0

    def __post_init__(self) -> None:
        if type(self.family_code) is not str or _FAMILY_CODE_RE.fullmatch(self.family_code.strip().upper()) is None:
            raise _fail(_VAL_ERR, "Invalid CoprintFamilyCheckRecord.family_code.")
        _req_sha256(self.source_artifact_sha256, "source_artifact_sha256")
        if type(self.display_title) is not str or not self.display_title.strip():
            raise _fail(_VAL_ERR, "Invalid CoprintFamilyCheckRecord.display_title.")
        _req_sha256(self.option_fingerprint_sha256, "option_fingerprint_sha256")
        if self.discriminator is not None:
            if not isinstance(self.discriminator, CoPrintedFamilyDiscriminator):
                raise _fail(_VAL_ERR, "discriminator must be CoPrintedFamilyDiscriminator or None.")
            _coerce_bbox(self.discriminator.discriminator_bbox_bps)
        _req_int(self.expected_family_epoch, "expected_family_epoch", MIN_EXPECTED_FAMILY_EPOCH, MAX_EXPECTED_FAMILY_EPOCH)


@dataclass(frozen=True, slots=True)
class M7FamilyGateG2CheckSummary:
    family_code: str
    feasible_cells_tested: int
    feasible_cells_passed: int
    passed: bool
    failure_codes: tuple[str, ...] = ()
    expected_family_epoch: int = 0

    def __post_init__(self) -> None:
        if type(self.family_code) is not str or _FAMILY_CODE_RE.fullmatch(self.family_code.strip().upper()) is None:
            raise _fail(_VAL_ERR, "Invalid M7FamilyGateG2CheckSummary.family_code.")
        _req_int(self.feasible_cells_tested, "feasible_cells_tested", 0, MAX_COUNT_METRIC)
        _req_int(self.feasible_cells_passed, "feasible_cells_passed", 0, MAX_COUNT_METRIC)
        _req_bool(self.passed, "passed")
        fcs = _req_tuple(self.failure_codes, "failure_codes")
        if any(type(c) is not str or not c.strip() for c in fcs):
            raise _fail(_VAL_ERR, "failure_codes must be tuple of non-blank str.")
        _req_int(self.expected_family_epoch, "expected_family_epoch", MIN_EXPECTED_FAMILY_EPOCH, MAX_EXPECTED_FAMILY_EPOCH)


@dataclass(frozen=True, slots=True)
class GateC12IdentityAndCoprintInput:
    tenant_id: UUID
    build_id: UUID
    cover_policy: TenantCoverNoisePolicy
    family_identities: tuple[AnchorCitedFamilyIdentity, ...]
    coprint_siblings: tuple[CoprintFamilyCheckRecord, ...] = ()
    m7_gate_g2_summaries: tuple[M7FamilyGateG2CheckSummary, ...] = ()
    logo_only_family_confidence_bps: tuple[tuple[str, int], ...] = ()
    dropped_variant_family_codes: tuple[str, ...] = ()
    family_epochs: tuple[tuple[str, int], ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "tenant_id", _coerce_uuid(self.tenant_id, "tenant_id"))
        object.__setattr__(self, "build_id", _coerce_uuid(self.build_id, "build_id"))
        if not isinstance(self.cover_policy, TenantCoverNoisePolicy):
            raise _fail(_VAL_ERR, "cover_policy must be TenantCoverNoisePolicy.")
        fids = _req_tuple(self.family_identities, "family_identities")
        for ident in fids:
            if not isinstance(ident, AnchorCitedFamilyIdentity):
                raise _fail(_VAL_ERR, "family_identities must contain AnchorCitedFamilyIdentity.")
            _coerce_bbox(ident.title_bbox_bps)
        if any(not isinstance(s, CoprintFamilyCheckRecord) for s in _req_tuple(self.coprint_siblings, "coprint_siblings")):
            raise _fail(_VAL_ERR, "coprint_siblings must contain CoprintFamilyCheckRecord.")
        if any(not isinstance(m, M7FamilyGateG2CheckSummary) for m in _req_tuple(self.m7_gate_g2_summaries, "m7_gate_g2_summaries")):
            raise _fail(_VAL_ERR, "m7_gate_g2_summaries must contain M7FamilyGateG2CheckSummary.")
        for pair in _req_tuple(self.logo_only_family_confidence_bps, "logo_only_family_confidence_bps"):
            if type(pair) is not tuple or len(pair) != 2 or type(pair[0]) is not str or not pair[0].strip():
                raise _fail(_VAL_ERR, "logo_only_family_confidence_bps must be tuple[tuple[str, int], ...].")
            _req_int(pair[1], "logo_only_confidence_bps", BPS_MIN, BPS_MAX)
        if any(type(c) is not str or not c.strip() for c in _req_tuple(self.dropped_variant_family_codes, "dropped_variant_family_codes")):
            raise _fail(_VAL_ERR, "dropped_variant_family_codes must be tuple of non-blank str.")
        for pair in _req_tuple(self.family_epochs, "family_epochs"):
            if type(pair) is not tuple or len(pair) != 2 or type(pair[0]) is not str or not pair[0].strip():
                raise _fail(_VAL_ERR, "family_epochs must be tuple[tuple[str, int], ...].")
            _req_int(pair[1], "family_epoch", MIN_EXPECTED_FAMILY_EPOCH, MAX_EXPECTED_FAMILY_EPOCH)


@dataclass(frozen=True, slots=True)
class FamilyLexiconPrefixCheckInput:
    family_code: str
    coverage_disposition: FamilyPhraseCoverageDisposition
    prefix_verdict: PrefixAlignmentVerdict | None = None
    expected_family_epoch: int = 0

    def __post_init__(self) -> None:
        if type(self.family_code) is not str or _FAMILY_CODE_RE.fullmatch(self.family_code.strip().upper()) is None:
            raise _fail(_VAL_ERR, "Invalid FamilyLexiconPrefixCheckInput.family_code.")
        if not isinstance(self.coverage_disposition, FamilyPhraseCoverageDisposition):
            raise _fail(_VAL_ERR, "coverage_disposition must be FamilyPhraseCoverageDisposition.")
        if self.prefix_verdict is not None and not isinstance(self.prefix_verdict, PrefixAlignmentVerdict):
            raise _fail(_VAL_ERR, "prefix_verdict must be PrefixAlignmentVerdict or None.")
        _req_int(self.expected_family_epoch, "expected_family_epoch", MIN_EXPECTED_FAMILY_EPOCH, MAX_EXPECTED_FAMILY_EPOCH)


@dataclass(frozen=True, slots=True)
class GateC13LexiconAndPrefixInput:
    tenant_id: UUID
    build_id: UUID
    lexicon_policy: WeightedLexiconPolicyConfig
    entries: tuple[WeightedLexiconEntry, ...]
    family_checks: tuple[FamilyLexiconPrefixCheckInput, ...]
    partner_nda_aliases: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "tenant_id", _coerce_uuid(self.tenant_id, "tenant_id"))
        object.__setattr__(self, "build_id", _coerce_uuid(self.build_id, "build_id"))
        if not isinstance(self.lexicon_policy, WeightedLexiconPolicyConfig):
            raise _fail(_VAL_ERR, "lexicon_policy must be WeightedLexiconPolicyConfig.")
        if any(not isinstance(e, WeightedLexiconEntry) for e in _req_tuple(self.entries, "entries")):
            raise _fail(_VAL_ERR, "entries must contain WeightedLexiconEntry.")
        if any(not isinstance(fc, FamilyLexiconPrefixCheckInput) for fc in _req_tuple(self.family_checks, "family_checks")):
            raise _fail(_VAL_ERR, "family_checks must contain FamilyLexiconPrefixCheckInput.")
        if any(type(a) is not str for a in _req_tuple(self.partner_nda_aliases, "partner_nda_aliases")):
            raise _fail(_VAL_ERR, "partner_nda_aliases must be tuple of str.")


@dataclass(frozen=True, slots=True)
class GateC14IsolationAndPackInput:
    tenant_id: UUID
    build_id: UUID
    substrate_scope: TenantExecutionSubstrateScope
    verified_pack_digests: tuple[tuple[str, str, str], ...]
    leaf_c2_pinned_pack_digests: tuple[tuple[str, str, str], ...]
    actual_total_drg_states: int
    actual_drg_table_ids: tuple[str, ...]
    stratum_alpha_emitted_tokens: tuple[str, ...] = ()
    payload_referenced_tenant_ids: tuple[UUID, ...] = ()
    stratum_beta_pack_tokens: tuple[str, ...] = ()
    tenant_stratum_gamma_only_tokens: tuple[str, ...] = ()
    tenant_scope_initialized: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "tenant_id", _coerce_uuid(self.tenant_id, "tenant_id"))
        object.__setattr__(self, "build_id", _coerce_uuid(self.build_id, "build_id"))
        if not isinstance(self.substrate_scope, TenantExecutionSubstrateScope):
            raise _fail(_VAL_ERR, "substrate_scope must be TenantExecutionSubstrateScope.")
        for fname, seq in (("verified_pack_digests", self.verified_pack_digests), ("leaf_c2_pinned_pack_digests", self.leaf_c2_pinned_pack_digests)):
            for item in _req_tuple(seq, fname):
                if type(item) is not tuple or len(item) != 3 or any(type(x) is not str for x in item):
                    raise _fail(_VAL_ERR, f"{fname} items must be 3-tuples of str.")
        _req_int(self.actual_total_drg_states, "actual_total_drg_states", 0, MAX_REPORT_ENTITY_COUNT)
        if any(type(t) is not str or not t.strip() for t in _req_tuple(self.actual_drg_table_ids, "actual_drg_table_ids")):
            raise _fail(_VAL_ERR, "actual_drg_table_ids must be tuple of non-blank str.")
        for fname, seq in (
            ("stratum_alpha_emitted_tokens", self.stratum_alpha_emitted_tokens),
            ("stratum_beta_pack_tokens", self.stratum_beta_pack_tokens),
            ("tenant_stratum_gamma_only_tokens", self.tenant_stratum_gamma_only_tokens),
        ):
            if any(type(t) is not str for t in _req_tuple(seq, fname)):
                raise _fail(_VAL_ERR, f"{fname} must be tuple of str.")
        if any(not isinstance(u, UUID) for u in _req_tuple(self.payload_referenced_tenant_ids, "payload_referenced_tenant_ids")):
            raise _fail(_VAL_ERR, "payload_referenced_tenant_ids must be tuple of UUID.")
        _req_bool(self.tenant_scope_initialized, "tenant_scope_initialized")


@dataclass(frozen=True, slots=True)
class SpecialistStepAttestationInput:
    family_code: str
    step_code: str
    is_live_specialist_output: bool
    is_stub_or_fallback: bool
    is_verified_grounded: bool
    expected_family_epoch: int = 0

    def __post_init__(self) -> None:
        if type(self.family_code) is not str or _FAMILY_CODE_RE.fullmatch(self.family_code.strip().upper()) is None:
            raise _fail(_VAL_ERR, "Invalid SpecialistStepAttestationInput.family_code.")
        if type(self.step_code) is not str or not self.step_code.strip():
            raise _fail(_VAL_ERR, "Invalid SpecialistStepAttestationInput.step_code.")
        _req_bool(self.is_live_specialist_output, "is_live_specialist_output")
        _req_bool(self.is_stub_or_fallback, "is_stub_or_fallback")
        _req_bool(self.is_verified_grounded, "is_verified_grounded")
        _req_int(self.expected_family_epoch, "expected_family_epoch", MIN_EXPECTED_FAMILY_EPOCH, MAX_EXPECTED_FAMILY_EPOCH)


@dataclass(frozen=True, slots=True)
class GateC15CompletenessAndMerkleInput:
    """Pre-seal Gate C15 inputs bridged 1:1 to Q-SS-51 (`ARB-S2-01`).

    Canonical Leaf & C11 Mapping to `supply_assembly_kernel_contracts.py` (`Q-SS-51`):
    - `leaf_c1_sha256` -> `FiveLeafMerkleBundleSeal.leaf_c1_ontology_and_lexicon_sha256`
    - `leaf_c2_sha256` -> `FiveLeafMerkleBundleSeal.leaf_c2_safety_and_packs_sha256`
    - `leaf_c3_sha256` -> `FiveLeafMerkleBundleSeal.leaf_c3_joins_skills_and_vectors_sha256`
    - `leaf_c4_sha256` -> `FiveLeafMerkleBundleSeal.leaf_c4_policies_and_lenses_sha256`
    - `leaf_c5_pre_linker_sha256` -> pre-linker crucible digest folded with `report_sha256` into `leaf_c5_crucible_and_linker_sha256`
    - `c11_leaf_skills_sha256` -> always-64-hex `CheckC11SkillLinkerReport.leaf_skills_sha256` (`skill_playbook_engine.py:363-365`,
      even when `SkillsMerkleFoldReceipt.skill_entry_count == 0` and `skills_manifest_sha256 is None`).
    """

    tenant_id: UUID
    build_id: UUID
    production_mode: bool
    specialist_attestations: tuple[SpecialistStepAttestationInput, ...]
    ungrounded_override_ids: tuple[str, ...]
    leaf_c1_sha256: str
    leaf_c2_sha256: str
    leaf_c3_sha256: str
    leaf_c4_sha256: str
    leaf_c5_pre_linker_sha256: str
    c11_leaf_skills_sha256: str
    c11_folded_into_leaf_c3: bool
    upstream_c1_to_c14_outcomes: tuple[StaticLinkerGateOutcomeDto, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "tenant_id", _coerce_uuid(self.tenant_id, "tenant_id"))
        object.__setattr__(self, "build_id", _coerce_uuid(self.build_id, "build_id"))
        _req_bool(self.production_mode, "production_mode")
        if any(not isinstance(a, SpecialistStepAttestationInput) for a in _req_tuple(self.specialist_attestations, "specialist_attestations")):
            raise _fail(_VAL_ERR, "specialist_attestations must contain SpecialistStepAttestationInput.")
        if any(type(o) is not str or not o.strip() for o in _req_tuple(self.ungrounded_override_ids, "ungrounded_override_ids")):
            raise _fail(_VAL_ERR, "ungrounded_override_ids must be tuple of non-blank str.")
        for fname, val in (
            ("leaf_c1_sha256", self.leaf_c1_sha256), ("leaf_c2_sha256", self.leaf_c2_sha256),
            ("leaf_c3_sha256", self.leaf_c3_sha256), ("leaf_c4_sha256", self.leaf_c4_sha256),
            ("leaf_c5_pre_linker_sha256", self.leaf_c5_pre_linker_sha256), ("c11_leaf_skills_sha256", self.c11_leaf_skills_sha256),
        ):
            if type(val) is not str:
                raise _fail(_VAL_ERR, f"{fname} must be str.")
        _req_bool(self.c11_folded_into_leaf_c3, "c11_folded_into_leaf_c3")
        if any(not isinstance(o, StaticLinkerGateOutcomeDto) for o in _req_tuple(self.upstream_c1_to_c14_outcomes, "upstream_c1_to_c14_outcomes")):
            raise _fail(_VAL_ERR, "upstream_c1_to_c14_outcomes must contain StaticLinkerGateOutcomeDto.")


def _make_emitter(
    diag_codes: list[str], proposals: list[CompilerDiagnosticProposalDto],
    tenant_id: UUID, build_id: UUID, gate: StaticLinkerGateCode,
):
    def emit(
        code: str, fam: str, headline: str, op: ProposedPatchOpKind, payload: Mapping[str, object],
        *, page: int | None = None, bbox: NormalizedBBoxBps | None = None, epoch: int = 0,
        overlay_kind: str = "PATCH_FAMILY_IDENTITY_AND_LEXICON",
    ) -> None:
        """Emits fingerprint-deduplicated proposal aligned 1:1 to Q-SS-53 13-member OverlayDomainKind."""
        pj = canonicalize_linker_jcs_str(dict(payload))
        fp = compute_diagnostic_fingerprint(
            tenant_id=tenant_id, build_id=build_id, gate_code=gate, family_code=fam,
            diagnostic_code=code, proposed_patch_op=op, proposed_payload_json=pj,
        )
        pid = compute_deterministic_proposal_uuid(
            tenant_id=tenant_id, build_id=build_id, gate_code=gate, family_code=fam, diagnostic_fingerprint=fp,
        )
        diag_codes.append(code)
        proposals.append(
            CompilerDiagnosticProposalDto(
                proposal_id=pid, tenant_id=tenant_id, build_id=build_id, gate_code=gate,
                severity=DiagnosticSeverity.HARD_BLOCK, diagnostic_code=code, family_code=fam,
                headline=headline[:MAX_HEADLINE_CHARS], evidence_page=page, evidence_bbox_bps=bbox,
                proposed_overlay_kind=overlay_kind, proposed_patch_op=op,
                proposed_payload_json=pj, diagnostic_fingerprint=fp, expected_family_epoch=epoch,
                status=DiagnosticProposalStatus.OPEN, auto_fix_eligible=False, human_signoff_required=True,
            )
        )
    return emit


def evaluate_gate_c12_identity_and_coprint(
    inp: GateC12IdentityAndCoprintInput,
) -> tuple[StaticLinkerGateOutcomeDto, tuple[CompilerDiagnosticProposalDto, ...]]:
    """Gate C12: Identity, brand watermark hygiene, logo-only AMBER clamp, co-print & M7 G2."""
    gate = StaticLinkerGateCode.C12_IDENTITY_AND_COPRINT
    ep_map = {k.strip().upper(): v for k, v in inp.family_epochs}
    brands = tuple(_norm_text(p) for p in inp.cover_policy.brand_watermark_stop_phrases if _norm_text(p))
    sec_denys = frozenset(_norm_text(p) for p in (UNIVERSAL_SECTION_HEADING_DENY_PHRASES + inp.cover_policy.cover_section_heading_deny_phrases) if _norm_text(p))
    diags: list[str] = []
    props: list[CompilerDiagnosticProposalDto] = []
    emit = _make_emitter(diags, props, inp.tenant_id, inp.build_id, gate)
    mflen = inp.cover_policy.fuzzy_min_token_len

    for ident in inp.family_identities:
        fam_u, ep = ident.family_code.strip().upper(), ep_map.get(ident.family_code.strip().upper(), 0)
        nt = _norm_text(ident.display_title)
        toks = nt.split()
        is_brand = any(
            _matches_brand_phrase(nt, toks, bp, fuzzy_max_ed=inp.cover_policy.fuzzy_max_edit_distance, min_tok_len=mflen)
            for bp in brands
        )
        if is_brand:
            emit(CoverNoiseDiagnosticCode.C12_BRAND_WATERMARK_TITLE_DETECTED.value, fam_u, f"Brand watermark hijacked display_title for {fam_u}", ProposedPatchOpKind.FIX_FAMILY_TITLE, {"family_code": fam_u, "rejected_title": ident.display_title}, page=ident.title_anchor_page, bbox=ident.title_bbox_bps, epoch=ep)
        if nt in sec_denys:
            emit(CoverNoiseDiagnosticCode.C12_SECTION_HEADING_TITLE_DETECTED.value, fam_u, f"Section heading promoted as display_title for {fam_u}", ProposedPatchOpKind.FIX_FAMILY_TITLE, {"family_code": fam_u, "rejected_heading": ident.display_title}, page=ident.title_anchor_page, bbox=ident.title_bbox_bps, epoch=ep)

    for fam_raw, bps in inp.logo_only_family_confidence_bps:
        fam_u = fam_raw.strip().upper()
        if bps > LOGO_ONLY_AMBER_CLAMP_BPS:
            emit(CoverNoiseDiagnosticCode.C12_LOGO_ONLY_TITLE_REQUIRES_STEWARD.value, fam_u, f"Logo-only family {fam_u} exceeded 8800 bps AMBER ceiling", ProposedPatchOpKind.FIX_FAMILY_TITLE, {"family_code": fam_u, "observed_bps": bps, "max_bps": LOGO_ONLY_AMBER_CLAMP_BPS}, page=1, epoch=ep_map.get(fam_u, 0))

    by_art: dict[str, list[CoprintFamilyCheckRecord]] = {}
    for sib in inp.coprint_siblings:
        by_art.setdefault(sib.source_artifact_sha256, []).append(sib)
    for art_sha, grp in sorted(by_art.items()):
        if len(grp) < 2:
            continue
        s_disc: dict[tuple[str, tuple[str, ...]], str] = {}
        s_tit: dict[str, str] = {}
        s_opt: dict[str, str] = {}
        for sib in grp:
            fu = sib.family_code.strip().upper()
            if sib.discriminator is None:
                emit(MorphologyVariabilityErrorCode.COPRINT_DISCRIMINATOR_MISSING.value, fu, f"Co-printed family {fu} missing CoPrintedFamilyDiscriminator", ProposedPatchOpKind.SPLIT_COPRINT_DISCRIMINATOR, {"artifact_sha256": art_sha, "family_code": fu}, page=1, epoch=sib.expected_family_epoch)
            else:
                sig = (sib.discriminator.axis.value, tuple(sorted(t.strip().upper() for t in sib.discriminator.include_tokens)))
                if sig in s_disc:
                    emit(MorphologyVariabilityErrorCode.COPRINT_SIBLING_DUPLICATE_DISCRIMINATOR.value, fu, f"Duplicate co-print discriminator between {s_disc[sig]} and {fu}", ProposedPatchOpKind.SPLIT_COPRINT_DISCRIMINATOR, {"artifact_sha256": art_sha, "collision_with": s_disc[sig], "family_code": fu}, page=sib.discriminator.page_number, bbox=sib.discriminator.discriminator_bbox_bps, epoch=sib.expected_family_epoch)
                else:
                    s_disc[sig] = fu
            nt = _norm_text(sib.display_title)
            if nt in s_tit:
                emit(MorphologyVariabilityErrorCode.COPRINT_SIBLING_DUPLICATE_TITLE.value, fu, f"Identical co-print title between {s_tit[nt]} and {fu}", ProposedPatchOpKind.FIX_FAMILY_TITLE, {"artifact_sha256": art_sha, "collision_with": s_tit[nt], "family_code": fu}, page=1, epoch=sib.expected_family_epoch)
            else:
                s_tit[nt] = fu
            if sib.option_fingerprint_sha256 in s_opt:
                emit(MorphologyVariabilityErrorCode.COPRINT_SIBLING_DUPLICATE_PROJECTION.value, fu, f"Duplicate co-print option projection between {s_opt[sib.option_fingerprint_sha256]} and {fu}", ProposedPatchOpKind.SPLIT_COPRINT_DISCRIMINATOR, {"artifact_sha256": art_sha, "family_code": fu}, page=1, epoch=sib.expected_family_epoch)
            else:
                s_opt[sib.option_fingerprint_sha256] = fu

    for m7 in inp.m7_gate_g2_summaries:
        fu = m7.family_code.strip().upper()
        if not m7.passed or m7.feasible_cells_tested < 1 or m7.feasible_cells_passed < m7.feasible_cells_tested:
            emit(MorphologyVariabilityErrorCode.MATRIX_CARTESIAN_COVERAGE_INCOMPLETE.value, fu, f"Tabular matrix Gate G2 failed for {fu} ({m7.feasible_cells_passed}/{m7.feasible_cells_tested})", ProposedPatchOpKind.REPAIR_M7_MATRIX_BIJECTION, {"family_code": fu, "failure_codes": list(m7.failure_codes)}, page=1, epoch=m7.expected_family_epoch)

    for df in inp.dropped_variant_family_codes:
        fu = df.strip().upper()
        emit("C12_DROPPED_VARIANT_WITHOUT_DISPOSITION", fu, f"Variant partition for {fu} dropped without Steward disposition", ProposedPatchOpKind.MANUAL_STEWARD_ACTION, {"family_code": fu}, page=1, epoch=ep_map.get(fu, 0))

    ok = len(diags) == 0
    return (
        StaticLinkerGateOutcomeDto(
            gate_code=gate, title="Identity, Brand Watermark Hygiene, Co-Print Distinctness & M7 Gate G2", passed=ok,
            severity_if_failed=DiagnosticSeverity.HARD_BLOCK,
            summary=(f"Verified {len(inp.family_identities)} identities, {len(inp.coprint_siblings)} co-prints, {len(inp.m7_gate_g2_summaries)} M7 matrices." if ok else f"Gate C12 blocked build with {len(diags)} violation(s)."),
            diagnostic_codes=tuple(diags[:MAX_DIAGNOSTICS_PER_GATE]),
            evaluated_item_count=len(inp.family_identities) + len(inp.coprint_siblings) + len(inp.m7_gate_g2_summaries) + len(inp.dropped_variant_family_codes),
            failed_item_count=len(diags),
        ),
        tuple(props),
    )


def evaluate_gate_c13_lexicon_and_prefix(
    inp: GateC13LexiconAndPrefixInput,
) -> tuple[StaticLinkerGateOutcomeDto, tuple[CompilerDiagnosticProposalDto, ...]]:
    """Gate C13: Weighted Leaf C1 Lexicon Hygiene, Monotonic Fan-Out & Prefix Alignment Fence."""
    gate, pol = StaticLinkerGateCode.C13_LEXICON_AND_PREFIX, inp.lexicon_policy
    denyset = frozenset(t.strip().upper() for t in pol.stopword_and_table_header_denyset)
    nda = frozenset(_norm_text(a) for a in inp.partner_nda_aliases if _norm_text(a))
    ep_map = {fc.family_code.strip().upper(): fc.expected_family_epoch for fc in inp.family_checks}
    diags: list[str] = []
    props: list[CompilerDiagnosticProposalDto] = []
    emit = _make_emitter(diags, props, inp.tenant_id, inp.build_id, gate)
    can_ids: set[str] = set()
    phr_cov: set[str] = set()
    cat_owners: dict[str, set[str]] = {}

    for e in inp.entries:
        fu = (e.target_family_code or e.canonical_concept_id).strip().upper()
        au, an, ep = e.alias_token.strip().upper(), _norm_text(e.alias_token), ep_map.get(fu, 0)
        if an in nda:
            emit(LexiconHygieneErrorCode.C13_PARTNER_NDA_ALIAS_IN_GLOBAL_LEAF_C1.value, fu, f"NDA partner alias '{e.alias_token}' leaked into global Leaf C1", ProposedPatchOpKind.PURGE_TENANT_OR_VERTICAL_BLEED, {"alias_token": e.alias_token, "family_code": fu}, epoch=ep)
        if e.provenance is LexicalAliasProvenance.CANONICAL_FAMILY_ID and len(au) >= pol.min_canonical_family_id_len:
            can_ids.add(fu)
        elif e.provenance is LexicalAliasProvenance.VALIDATED_PREFIX_TOKEN and (len(au) < pol.min_auto_alias_len or au in denyset):
            emit(LexiconHygieneErrorCode.C13_STOPWORD_PREFIX_HIJACK.value, fu, f"Stopword/short prefix hijack '{au}' -> {fu} blocked by C13", ProposedPatchOpKind.ADD_PREFIX_FENCE_GUARD, {"blocked_prefix": au, "family_code": fu}, page=1, epoch=ep)
        if e.namespace is CanonicalLexiconNamespace.FAMILY:
            if e.provenance in (LexicalAliasProvenance.CLEAN_TITLE_PHRASE, LexicalAliasProvenance.COUSIN_SHARED_PHRASE, LexicalAliasProvenance.STEWARD_PROMOTED_OVERLAY) and pol.min_phrase_words <= len(an.split()) <= pol.max_phrase_words:
                phr_cov.add(fu)
            if e.provenance in (LexicalAliasProvenance.CLEAN_TITLE_PHRASE, LexicalAliasProvenance.COUSIN_SHARED_PHRASE):
                if e.owner_fanout_count > pol.k_max_family_fanout:
                    emit(LexiconHygieneErrorCode.C13_LEXICON_FANOUT_EXCEEDS_CEILING.value, fu, f"FAMILY phrase '{e.alias_token}' fanout {e.owner_fanout_count} > K_max={pol.k_max_family_fanout}", ProposedPatchOpKind.PATCH_FAMILY_IDENTITY_AND_LEXICON, {"alias_token": e.alias_token, "fanout": e.owner_fanout_count, "k_max": pol.k_max_family_fanout}, epoch=ep)
                else:
                    exp_bps = _expected_fanout_bps(pol, e.owner_fanout_count)
                    if e.fidelity_bps != exp_bps:
                        emit(LexiconHygieneErrorCode.C13_FLOAT_OR_INVALID_BPS_WEIGHT.value, fu, f"Phrase '{e.alias_token}' bps {e.fidelity_bps} != schedule {exp_bps}", ProposedPatchOpKind.PATCH_FAMILY_IDENTITY_AND_LEXICON, {"alias_token": e.alias_token, "actual_bps": e.fidelity_bps, "expected_bps": exp_bps}, epoch=ep)
        elif e.namespace is CanonicalLexiconNamespace.CONCEPT_CATEGORY:
            cat_owners.setdefault(an, set()).add(fu)
            if e.fidelity_bps != pol.concept_category_weight_bps or e.owner_fanout_count > pol.k_max_concept_category_fanout:
                emit(LexiconHygieneErrorCode.C13_LEXICON_FANOUT_EXCEEDS_CEILING.value, fu, f"CONCEPT_CATEGORY '{e.alias_token}' violated fanout/weight bounds", ProposedPatchOpKind.PATCH_FAMILY_IDENTITY_AND_LEXICON, {"alias_token": e.alias_token, "fanout": e.owner_fanout_count, "bps": e.fidelity_bps}, epoch=ep)

    for an, owners in sorted(cat_owners.items()):
        if len(owners) > pol.k_max_concept_category_fanout:
            emit(LexiconHygieneErrorCode.C13_LEXICON_FANOUT_EXCEEDS_CEILING.value, "GLOBAL_BUILD", f"CONCEPT_CATEGORY '{an}' exceeded ceiling {pol.k_max_concept_category_fanout}", ProposedPatchOpKind.PATCH_FAMILY_IDENTITY_AND_LEXICON, {"alias_norm": an, "owner_count": len(owners)})

    for fc in inp.family_checks:
        fu = fc.family_code.strip().upper()
        if fu not in can_ids:
            emit(LexiconHygieneErrorCode.C13_MISSING_CANONICAL_TWO_CHAR_FAMILY.value, fu, f"Family {fu} missing 10000-bps CANONICAL_FAMILY_ID row", ProposedPatchOpKind.PATCH_FAMILY_IDENTITY_AND_LEXICON, {"family_code": fu, "required_bps": CANONICAL_FAMILY_ID_BPS}, epoch=fc.expected_family_epoch)
        if fc.coverage_disposition is FamilyPhraseCoverageDisposition.PHRASE_COVERED and fu not in phr_cov:
            emit(LexiconHygieneErrorCode.C13_ZERO_ENGLISH_FAMILY_PHRASES.value, fu, f"Active family {fu} has 0 multi-word English phrases", ProposedPatchOpKind.PATCH_FAMILY_IDENTITY_AND_LEXICON, {"family_code": fu, "disposition": fc.coverage_disposition.value}, page=1, epoch=fc.expected_family_epoch)
        if fc.prefix_verdict is not None:
            pv, cu = fc.prefix_verdict, fc.prefix_verdict.candidate_prefix.strip().upper()
            al_ok = pv.total_feasible_samples > 0 and pv.aligned_sample_count * BPS_MAX >= pol.min_prefix_gate_g2_match_bps * pv.total_feasible_samples
            if cu in denyset or len(cu) < pol.min_auto_alias_len:
                emit(LexiconHygieneErrorCode.C13_STOPWORD_PREFIX_HIJACK.value, fu, f"Stopword/short printed prefix '{cu}' hijacked {fu}", ProposedPatchOpKind.ADD_PREFIX_FENCE_GUARD, {"candidate_prefix": cu, "family_code": fu}, page=1, epoch=fc.expected_family_epoch)
            elif not pv.admitted or not al_ok:
                emit((pv.rejection_code or LexiconHygieneErrorCode.C13_PREFIX_ALIGNMENT_BELOW_THRESHOLD).value, fu, f"Prefix '{cu}' alignment {pv.alignment_bps} < {pol.min_prefix_gate_g2_match_bps} bps", ProposedPatchOpKind.ADD_PREFIX_FENCE_GUARD, {"candidate_prefix": cu, "alignment_bps": pv.alignment_bps, "threshold_bps": pol.min_prefix_gate_g2_match_bps}, page=1, epoch=fc.expected_family_epoch)

    ok = len(diags) == 0
    return (
        StaticLinkerGateOutcomeDto(
            gate_code=gate, title="Weighted Leaf C1 Lexicon Hygiene, Monotonic Fan-Out & Prefix Fence", passed=ok,
            severity_if_failed=DiagnosticSeverity.HARD_BLOCK,
            summary=(f"Verified {len(inp.entries)} Leaf C1 rows across {len(inp.family_checks)} families with 0 breaches." if ok else f"Gate C13 blocked build with {len(diags)} violation(s)."),
            diagnostic_codes=tuple(diags[:MAX_DIAGNOSTICS_PER_GATE]),
            evaluated_item_count=len(inp.entries) + len(inp.family_checks), failed_item_count=len(diags),
        ),
        tuple(props),
    )


def evaluate_gate_c14_tenant_vertical_isolation(
    inp: GateC14IsolationAndPackInput,
) -> tuple[StaticLinkerGateOutcomeDto, tuple[CompilerDiagnosticProposalDto, ...]]:
    """Gate C14: Cross-Tenant & Cross-Vertical Isolation, Signed Stratum-beta Packs & DRG Count."""
    gate = StaticLinkerGateCode.C14_TENANT_VERTICAL_ISOLATION
    diags: list[str] = []
    props: list[CompilerDiagnosticProposalDto] = []
    emit = _make_emitter(diags, props, inp.tenant_id, inp.build_id, gate)

    if not inp.tenant_scope_initialized or inp.substrate_scope.tenant_id.value != inp.tenant_id:
        emit(LinkerContractViolationCode.C14_TENANT_ISOLATION_SCOPE_BREACH.value, "GLOBAL_BUILD", "Tenant substrate uninitialized or mismatched tenant_id", ProposedPatchOpKind.PURGE_TENANT_OR_VERTICAL_BLEED, {"expected_tenant_id": str(inp.tenant_id), "scope_initialized": inp.tenant_scope_initialized})
    for ref_tid in inp.payload_referenced_tenant_ids:
        if ref_tid != inp.tenant_id:
            emit(LinkerContractViolationCode.C14_TENANT_ISOLATION_SCOPE_BREACH.value, "GLOBAL_BUILD", "Cross-tenant UUID bleed detected in cartridge payload", ProposedPatchOpKind.PURGE_TENANT_OR_VERTICAL_BLEED, {"expected_tenant_id": str(inp.tenant_id), "leaked_tenant_id": str(ref_tid)})

    vmap = {(s, v): h for s, v, h in inp.verified_pack_digests}
    lmap = {(s, v): h for s, v, h in inp.leaf_c2_pinned_pack_digests}
    bound: set[tuple[str, str]] = set()
    for pin in inp.substrate_scope.bound_vertical_packs:
        k = (pin.vertical_slug, pin.pack_semver)
        bound.add(k)
        if vmap.get(k) != pin.pack_jcs_sha256 or lmap.get(k) != pin.pack_jcs_sha256:
            emit(LinkerContractViolationCode.C14_PACK_DIGEST_MISMATCH.value, "GLOBAL_BUILD", f"Signed Stratum-beta digest mismatch for {k[0]}@{k[1]}", ProposedPatchOpKind.RATIFY_STRATUM_BETA_PACK, {"vertical_slug": k[0], "pack_semver": k[1]})
    for k in sorted(set(vmap) | set(lmap)):
        if k not in bound:
            emit(LinkerContractViolationCode.C14_UNBOUND_VERTICAL_PACK.value, "GLOBAL_BUILD", f"Unbound Stratum-beta pack {k[0]}@{k[1]} referenced", ProposedPatchOpKind.RATIFY_STRATUM_BETA_PACK, {"vertical_slug": k[0], "pack_semver": k[1]})

    blocklist = frozenset(t.strip().casefold() for p in inp.substrate_scope.linker_profiles for t in p.vertical_vocabulary_blocklist_for_alpha_ast if t.strip())
    for tok in inp.stratum_alpha_emitted_tokens:
        if any(bad in tok.strip().casefold() for bad in blocklist):
            emit(LinkerContractViolationCode.C14_STRATUM_ALPHA_VERTICAL_NOUN_LEAK.value, "GLOBAL_BUILD", "Vertical vocabulary noun leaked into Stratum-alpha stream", ProposedPatchOpKind.PURGE_TENANT_OR_VERTICAL_BLEED, {"leaked_token": tok})

    gammas = frozenset(t.strip().upper() for t in inp.tenant_stratum_gamma_only_tokens if t.strip())
    for bt in inp.stratum_beta_pack_tokens:
        if bt.strip().upper() in gammas:
            emit(LinkerContractViolationCode.C14_CROSS_TENANT_STRATUM_GAMMA_LEAK.value, "GLOBAL_BUILD", f"Tenant Stratum-gamma token '{bt}' leaked into Stratum-beta pack", ProposedPatchOpKind.PURGE_TENANT_OR_VERTICAL_BLEED, {"leaked_gamma_token": bt})

    exp_drg = sum(p.expected_total_drg_states for p in inp.substrate_scope.linker_profiles)
    req_tbls = frozenset(tid for p in inp.substrate_scope.linker_profiles for tid in p.expected_decision_table_ids)
    miss_tbls = sorted(req_tbls - frozenset(inp.actual_drg_table_ids))
    if (exp_drg > 0 and inp.actual_total_drg_states != exp_drg) or miss_tbls:
        emit(LinkerContractViolationCode.C14_DRG_STATE_COUNT_MISMATCH.value, "GLOBAL_BUILD", f"DRG state/table mismatch (actual={inp.actual_total_drg_states}, expected={exp_drg})", ProposedPatchOpKind.RATIFY_STRATUM_BETA_PACK, {"actual_total_drg_states": inp.actual_total_drg_states, "expected_total_drg_states": exp_drg, "missing_tables": miss_tbls})

    ok = len(diags) == 0
    return (
        StaticLinkerGateOutcomeDto(
            gate_code=gate, title="Cross-Tenant & Cross-Vertical Isolation, Pack Signatures & DRG Closure", passed=ok,
            severity_if_failed=DiagnosticSeverity.HARD_BLOCK,
            summary=(f"Verified {len(inp.substrate_scope.bound_vertical_packs)} signed pack(s), {inp.actual_total_drg_states} DRG states, 0 leaks." if ok else f"Gate C14 blocked build with {len(diags)} violation(s)."),
            diagnostic_codes=tuple(diags[:MAX_DIAGNOSTICS_PER_GATE]),
            evaluated_item_count=len(inp.substrate_scope.bound_vertical_packs) + len(inp.payload_referenced_tenant_ids) + len(inp.stratum_alpha_emitted_tokens) + len(inp.stratum_beta_pack_tokens) + 1,
            failed_item_count=len(diags),
        ),
        tuple(props),
    )


def evaluate_gate_c15_completeness_and_merkle(
    inp: GateC15CompletenessAndMerkleInput,
) -> tuple[StaticLinkerGateOutcomeDto, tuple[CompilerDiagnosticProposalDto, ...]]:
    """Gate C15: Live Specialist Completeness, Grounded Overrides & Unified Merkle Pre-Seal Lock."""
    gate = StaticLinkerGateCode.C15_COMPLETENESS_AND_MERKLE
    diags: list[str] = []
    props: list[CompilerDiagnosticProposalDto] = []
    emit = _make_emitter(diags, props, inp.tenant_id, inp.build_id, gate)

    for att in inp.specialist_attestations:
        fu = att.family_code.strip().upper()
        if inp.production_mode and (att.is_stub_or_fallback or not att.is_live_specialist_output):
            emit(LinkerContractViolationCode.C15_STUB_OR_FALLBACK_SPECIALIST_OUTPUT.value, fu, f"Stub/fallback guild output forbidden in prod ({fu}:{att.step_code})", ProposedPatchOpKind.RERUN_LIVE_SPECIALIST_STEP, {"family_code": fu, "step_code": att.step_code}, epoch=att.expected_family_epoch)
        if not att.is_verified_grounded:
            emit(LinkerContractViolationCode.C15_UNVERIFIED_OR_UNGROUNDED_OVERRIDE.value, fu, f"Unverified specialist step output ({fu}:{att.step_code})", ProposedPatchOpKind.RERUN_LIVE_SPECIALIST_STEP, {"family_code": fu, "step_code": att.step_code}, epoch=att.expected_family_epoch)
    for ov_id in inp.ungrounded_override_ids:
        emit(LinkerContractViolationCode.C15_UNVERIFIED_OR_UNGROUNDED_OVERRIDE.value, "GLOBAL_BUILD", f"Ungrounded or UNVERIFIED steward override '{ov_id}' blocked", ProposedPatchOpKind.MANUAL_STEWARD_ACTION, {"override_id": ov_id})
    for lname, lval in (("leaf_c1_sha256", inp.leaf_c1_sha256), ("leaf_c2_sha256", inp.leaf_c2_sha256), ("leaf_c3_sha256", inp.leaf_c3_sha256), ("leaf_c4_sha256", inp.leaf_c4_sha256), ("leaf_c5_pre_linker_sha256", inp.leaf_c5_pre_linker_sha256), ("c11_leaf_skills_sha256", inp.c11_leaf_skills_sha256)):
        if type(lval) is not str or _SHA256_HEX_RE.fullmatch(lval) is None:
            emit(LinkerContractViolationCode.C15_INVALID_MERKLE_LEAF_DIGEST.value, "GLOBAL_BUILD", f"Pre-seal Merkle input '{lname}' is not 64 lowercase hex chars", ProposedPatchOpKind.MANUAL_STEWARD_ACTION, {"leaf_field": lname})
    if not inp.c11_folded_into_leaf_c3:
        emit(LinkerContractViolationCode.C15_C11_SKILLS_PRE_SEAL_NOT_CLOSED.value, "GLOBAL_BUILD", "C11 skill playbooks digest not folded into Leaf C3 pre-seal", ProposedPatchOpKind.MANUAL_STEWARD_ACTION, {"c11_folded_into_leaf_c3": False})

    exp_up = CANONICAL_LINKER_GATE_ORDER[:14]
    up_map = {o.gate_code: o for o in inp.upstream_c1_to_c14_outcomes}
    miss_up = [gc.value for gc in exp_up if gc not in up_map]
    fail_up = [gc.value for gc in exp_up if gc in up_map and not up_map[gc].passed]
    if miss_up or fail_up:
        emit(LinkerContractViolationCode.C15_UPSTREAM_GATE_BYPASS_OR_FAILURE.value, "GLOBAL_BUILD", "C15 fail-closed lock triggered by missing/failed C1..C14 gate(s)", ProposedPatchOpKind.MANUAL_STEWARD_ACTION, {"missing_gates": miss_up, "failed_gates": fail_up})

    ok = len(diags) == 0
    return (
        StaticLinkerGateOutcomeDto(
            gate_code=gate, title="Completeness, Live Specialists & Unified Merkle Pre-Seal Lock", passed=ok,
            severity_if_failed=DiagnosticSeverity.HARD_BLOCK,
            summary=(f"Verified {len(inp.specialist_attestations)} live specialist steps, 6 Merkle digests, C11->C3 fold, 14/14 gates." if ok else f"Gate C15 blocked pre-seal with {len(diags)} violation(s)."),
            diagnostic_codes=tuple(diags[:MAX_DIAGNOSTICS_PER_GATE]),
            evaluated_item_count=len(inp.specialist_attestations) + len(inp.ungrounded_override_ids) + 20, failed_item_count=len(diags),
        ),
        tuple(props),
    )


def aggregate_15gate_linker_report(
    *, tenant_id: UUID, build_id: UUID, promoted_family_count: int, quarantined_hold_family_count: int,
    drg_table_counts: Sequence[DrgTableStateCountEntry], c11_leaf_skills_sha256: str,
    gate_outcomes: Sequence[StaticLinkerGateOutcomeDto], diagnostic_proposals: Sequence[CompilerDiagnosticProposalDto],
) -> StaticCartridgeLinkerReportDto:
    """Zero-bypass aggregator enforcing exact 15/15 gates (C1..C15) & Leaf C5 SHA-256."""
    tid = _coerce_uuid(tenant_id, "tenant_id")
    bid = _coerce_uuid(build_id, "build_id")
    pf = _req_int(promoted_family_count, "promoted_family_count", 0, MAX_REPORT_ENTITY_COUNT)
    qf = _req_int(quarantined_hold_family_count, "quarantined_hold_family_count", 0, MAX_REPORT_ENTITY_COUNT)
    c11_sha = _req_sha256(c11_leaf_skills_sha256, "c11_leaf_skills_sha256")
    if isinstance(gate_outcomes, (str, bytes)) or not isinstance(gate_outcomes, Sequence):
        raise _fail(_VAL_ERR, "gate_outcomes must be Sequence[StaticLinkerGateOutcomeDto].")
    if isinstance(drg_table_counts, (str, bytes)) or not isinstance(drg_table_counts, Sequence):
        raise _fail(_VAL_ERR, "drg_table_counts must be Sequence[DrgTableStateCountEntry].")
    if isinstance(diagnostic_proposals, (str, bytes)) or not isinstance(diagnostic_proposals, Sequence):
        raise _fail(_VAL_ERR, "diagnostic_proposals must be Sequence[CompilerDiagnosticProposalDto].")
    by_code: dict[StaticLinkerGateCode, StaticLinkerGateOutcomeDto] = {}
    for outcome in gate_outcomes:
        if not isinstance(outcome, StaticLinkerGateOutcomeDto):
            raise _fail(_VAL_ERR, "gate_outcomes items must be StaticLinkerGateOutcomeDto.")
        if outcome.gate_code in by_code:
            raise _fail(LinkerContractViolationCode.LINKER_REPORT_DUPLICATE_GATE_CODE, f"Duplicate {outcome.gate_code.value}.")
        by_code[outcome.gate_code] = outcome
    missing = [gc.value for gc in CANONICAL_LINKER_GATE_ORDER if gc not in by_code]
    if missing:
        raise _fail(LinkerContractViolationCode.LINKER_REPORT_INCOMPLETE_GATE_SET, f"Missing gate(s): {missing!r}.")
    ordered_outcomes = tuple(by_code[gc] for gc in CANONICAL_LINKER_GATE_ORDER)
    if any(not isinstance(d, DrgTableStateCountEntry) for d in drg_table_counts):
        raise _fail(_VAL_ERR, "drg_table_counts items must be DrgTableStateCountEntry.")
    ordered_drg = tuple(sorted(drg_table_counts, key=lambda d: d.table_id))
    total_drg = sum(d.verified_state_count for d in ordered_drg)
    dedup: dict[str, CompilerDiagnosticProposalDto] = {}
    for prop in diagnostic_proposals:
        if not isinstance(prop, CompilerDiagnosticProposalDto):
            raise _fail(_VAL_ERR, "diagnostic_proposals items must be CompilerDiagnosticProposalDto.")
        dedup.setdefault(prop.diagnostic_fingerprint, prop)
    ordered_props = tuple(sorted(dedup.values(), key=lambda p: (CANONICAL_LINKER_GATE_ORDER.index(p.gate_code), p.family_code, p.diagnostic_code, p.diagnostic_fingerprint)))
    all_ok = all(g.passed for g in ordered_outcomes) and not any(p.severity is DiagnosticSeverity.HARD_BLOCK for p in ordered_props)
    sha = compute_linker_report_sha256(
        tenant_id=tid, build_id=bid, all_gates_c1_to_c15_passed=all_ok,
        promoted_family_count=pf, quarantined_hold_family_count=qf,
        total_drg_verified_states=total_drg, drg_table_counts=ordered_drg, c11_leaf_skills_sha256=c11_sha,
        gate_outcomes=ordered_outcomes, diagnostic_proposals=ordered_props,
    )
    return StaticCartridgeLinkerReportDto(
        tenant_id=tid, build_id=bid, all_gates_c1_to_c15_passed=all_ok,
        promoted_family_count=pf, quarantined_hold_family_count=qf,
        total_drg_verified_states=total_drg, drg_table_counts=ordered_drg, c11_leaf_skills_sha256=c11_sha,
        gate_outcomes=ordered_outcomes, diagnostic_proposals=ordered_props, report_sha256=sha,
    )
