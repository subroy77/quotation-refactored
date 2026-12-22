"""Ring-0 Shared-Kernel Cross-PDF G1/G2 Join Lifecycle, Z1 Dual-Key Revocation & Directed Edge Contracts.

Strictly Layer 0 (`shared_kernel`): stdlib + `primitives.{LexoRank, TenantId, WalLsn}` only.
Zero floats, zero `typing.Any`, zero `getattr`, zero mutable dataclass fields, zero vertical nouns.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
import re
from typing import NoReturn, TypeVar
from uuid import UUID

_EnumT = TypeVar("_EnumT", bound=StrEnum)

from src.core.shared_kernel.primitives import LexoRank, TenantId, WalLsn

MAX_JOIN_GRAFT_INSTANCES: int = 16
MAX_JOIN_REVOCATION_AUTH_AGE_SECONDS: int = 900
MIN_GATE_G2_SAMPLE_COUNT: int = 1
MAX_GATE_G2_SAMPLE_COUNT: int = 64
TARGET_GATE_G2_ROUNDTRIP_COUNT: int = 20
MAX_JOIN_LEXORANK_LEN: int = 32
MAX_JOIN_DELIMITER_LEN: int = 8
MIN_JOIN_REASON_LEN: int = 8
MAX_JOIN_REASON_LEN: int = 512
MAX_ACTOR_SUB_LEN: int = 128

_FAMILY_CODE_RE = re.compile(r"\A[A-Z0-9][A-Z0-9_-]{1,31}\Z", re.ASCII)
_VARIANT_KEY_RE = re.compile(r"\A[A-Z0-9][A-Z0-9_.-]{0,63}\Z", re.ASCII)
_SHA256_HEX_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_ED25519_SIG_HEX_RE = re.compile(r"\A[0-9a-f]{128}\Z", re.ASCII)
_DRG_CODE_RE = re.compile(r"\A[A-Z0-9][A-Z0-9_.-]{1,63}\Z", re.ASCII)
_LEXORANK_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._-]{0,31}\Z", re.ASCII)
_ACTOR_SUB_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._:@|-]{2,127}\Z", re.ASCII)
_SAMPLE_MODEL_CODE_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._/-]{1,63}\Z", re.ASCII)
_COMPOSITE_DELIMITER_RE = re.compile(r"\A[ -~]*[!-~][ -~]*\Z", re.ASCII)
_REVOCATION_REASON_RE = re.compile(r"\A[!-~][ -~]{6,510}[!-~]\Z", re.ASCII)
_NOTARY_KEY_ID_RE = re.compile(r"\A[!-~][ -~]{2,126}[!-~]\Z", re.ASCII)
_WAL_LSN_UPPER_RE = re.compile(r"\A[0-9A-F]{1,8}/[0-9A-F]{1,8}\Z", re.ASCII)
_VERTICAL_SLUG_RE = re.compile(r"\A[a-z][a-z0-9_]{2,63}\Z", re.ASCII)
_UUID_CANONICAL_RE = re.compile(
    r"\A[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\Z",
    re.ASCII,
)


class CrossSliceLinkMode(StrEnum):
    """Downward-promoted verbatim from `systems/cross_pdf_grafting.py`."""

    G1_INLINE_SUBGRAMMAR_GRAFT = "G1_INLINE_SUBGRAMMAR_GRAFT"
    G2_ARCHETYPE_B_SYSTEM_JOIN = "G2_ARCHETYPE_B_SYSTEM_JOIN"
    COUSIN_OR_SHARED_NORM_DEPENDENCY = "COUSIN_OR_SHARED_NORM_DEPENDENCY"


class CrossSliceAttachmentPolicy(StrEnum):
    """Downward-promoted verbatim from `systems/cross_pdf_grafting.py`."""

    MUST_ATTACH = "MUST_ATTACH"
    MAY_JOIN = "MAY_JOIN"
    OPTIONAL_TAIL_SLOT = "OPTIONAL_TAIL_SLOT"


class GraftPhysicsBoundaryKind(StrEnum):
    """Downward-promoted verbatim from `systems/cross_pdf_grafting.py`."""

    NON_WETTED_CLAMP_ON_FIELD = "NON_WETTED_CLAMP_ON_FIELD"
    WETTED_PROCESS_BARRIER_INSERTION = "WETTED_PROCESS_BARRIER_INSERTION"
    SAFE_AREA_CONTROL_ROOM_PEER = "SAFE_AREA_CONTROL_ROOM_PEER"
    DIRECT_SHARED_WETTED_PROCESS = "DIRECT_SHARED_WETTED_PROCESS"


class CrossSliceLinkStatus(StrEnum):
    """Live `024.sql` statuses extended with `REVOKED_SUPERSEDED` (0 shadow enum)."""

    PENDING_PEER_SLICE = "PENDING_PEER_SLICE"
    AWAITING_STEWARD_CONFIRM = "AWAITING_STEWARD_CONFIRM"
    CONFIRMED_ACTIVE = "CONFIRMED_ACTIVE"
    REJECTED_BY_STEWARD = "REJECTED_BY_STEWARD"
    STALE_PREMISE_REQUIRES_RECONFIRM = "STALE_PREMISE_REQUIRES_RECONFIRM"
    REVOKED_SUPERSEDED = "REVOKED_SUPERSEDED"


class DirectedEdgeKind(StrEnum):
    """Downward-promoted from `catalog_ontology_engine.py` + 3 Stratum-alpha dependency kinds."""

    IS_A_CLASS = "IS_A_CLASS"
    PART_OF_X_COUPLED = "PART_OF_X_COUPLED"
    GRAFT_SUBGRAMMAR = "GRAFT_SUBGRAMMAR"
    MATERIAL_UPGRADE_PREORDER = "MATERIAL_UPGRADE_PREORDER"
    OPTION_DOMINANCE_PREORDER = "OPTION_DOMINANCE_PREORDER"
    SYNONYM_EQUIVALENCE = "SYNONYM_EQUIVALENCE"
    DIMENSIONAL_SPLIT_RELAXATION = "DIMENSIONAL_SPLIT_RELAXATION"
    MUTUAL_DISJOINTNESS = "MUTUAL_DISJOINTNESS"
    ACCESSORY_MOUNT = "ACCESSORY_MOUNT"
    STATUTORY_COUSIN = "STATUTORY_COUSIN"
    COMPATIBLE_SENSOR = "COMPATIBLE_SENSOR"


class JoinDualKeyAuthorityRole(StrEnum):
    """Chiral human principal roles governing join confirmation & Z1 dual-key revocation."""

    CATALOG_STEWARD_PROPOSER = "CATALOG_STEWARD_PROPOSER"
    SAFETY_APPROVER_COUNTERSIGNER = "SAFETY_APPROVER_COUNTERSIGNER"


class JoinLifecycleErrorCode(StrEnum):
    """Exhaustive 100%-reachable fail-closed error codes across G1/G2 joins & Z1 revocation."""

    INVALID_FAMILY_CODE = "INVALID_FAMILY_CODE"
    INVALID_VARIANT_PARTITION_KEY = "INVALID_VARIANT_PARTITION_KEY"
    SELF_LOOP_FORBIDDEN = "SELF_LOOP_FORBIDDEN"
    JOIN_CYCLE_DETECTED = "JOIN_CYCLE_DETECTED"
    DANGLING_HOST_FAMILY = "DANGLING_HOST_FAMILY"
    DANGLING_TARGET_FAMILY = "DANGLING_TARGET_FAMILY"
    INVALID_INSTANCE_CARDINALITY = "INVALID_INSTANCE_CARDINALITY"
    INVALID_MOUNT_SLOT_LEXORANK = "INVALID_MOUNT_SLOT_LEXORANK"
    MISSING_MOUNT_SLOT_LEXORANK = "MISSING_MOUNT_SLOT_LEXORANK"
    INVALID_COMPOSITE_DELIMITER = "INVALID_COMPOSITE_DELIMITER"
    GATE_G2_ROUNDTRIP_FAILED = "GATE_G2_ROUNDTRIP_FAILED"
    MISSING_DUAL_BBOX_PROVENANCE = "MISSING_DUAL_BBOX_PROVENANCE"
    INVALID_DIGEST_OR_SIGNATURE = "INVALID_DIGEST_OR_SIGNATURE"
    INVALID_STATUS_TRANSITION = "INVALID_STATUS_TRANSITION"
    Z1_DUAL_KEY_APPROVER_REQUIRED = "Z1_DUAL_KEY_APPROVER_REQUIRED"
    Z1_SELF_APPROVAL_FORBIDDEN = "Z1_SELF_APPROVAL_FORBIDDEN"
    STEP_UP_AUTH_AGE_EXCEEDED = "STEP_UP_AUTH_AGE_EXCEEDED"
    INVALID_REVOCATION_REASON = "INVALID_REVOCATION_REASON"
    INVALID_ACTOR_SUBJECT = "INVALID_ACTOR_SUBJECT"
    PACK_PHYSICS_INCOMPATIBLE = "PACK_PHYSICS_INCOMPATIBLE"
    UNKNOWN_DEPENDENCY_EDGE_KIND = "UNKNOWN_DEPENDENCY_EDGE_KIND"


class JoinLifecycleContractError(ValueError):
    """Fail-closed contract violation emitted by Ring-0 join validators and DTOs."""

    def __init__(self, code: JoinLifecycleErrorCode, detail: str) -> None:
        self.code = code
        self.detail = detail
        super().__init__(f"{code.value}: {detail}")


_SQL_DEPENDENCY_LOOKUP: dict[str, DirectedEdgeKind] = {
    "C2_ACCESSORY_TO_C1_HOST": DirectedEdgeKind.ACCESSORY_MOUNT,
    "ACCESSORY_MOUNT": DirectedEdgeKind.ACCESSORY_MOUNT,
    "X_COUPLED_PEER": DirectedEdgeKind.PART_OF_X_COUPLED,
    "COUPLED_COMPANION": DirectedEdgeKind.PART_OF_X_COUPLED,
    "PART_OF_X_COUPLED": DirectedEdgeKind.PART_OF_X_COUPLED,
    "GRAFT_SUBGRAMMAR": DirectedEdgeKind.GRAFT_SUBGRAMMAR,
    "STATUTORY_COUSIN": DirectedEdgeKind.STATUTORY_COUSIN,
    "COUSIN_OR_SHARED_NORM_DEPENDENCY": DirectedEdgeKind.STATUTORY_COUSIN,
    "COMPATIBLE_SENSOR": DirectedEdgeKind.COMPATIBLE_SENSOR,
    "UPGRADE_SIBLING": DirectedEdgeKind.OPTION_DOMINANCE_PREORDER,
    "MINIATURIZED_SIBLING": DirectedEdgeKind.OPTION_DOMINANCE_PREORDER,
    "INDICATION_SIBLING": DirectedEdgeKind.OPTION_DOMINANCE_PREORDER,
}


def _fail(code: JoinLifecycleErrorCode, detail: str) -> NoReturn:
    raise JoinLifecycleContractError(code, detail)


def _is_strict_int(val: object) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _coerce_enum(
    enum_cls: type[_EnumT],
    raw: object,
    field_name: str,
    *,
    error_code: JoinLifecycleErrorCode = JoinLifecycleErrorCode.INVALID_STATUS_TRANSITION,
) -> _EnumT:
    if isinstance(raw, enum_cls):
        return raw
    if isinstance(raw, str):
        try:
            return enum_cls(raw)
        except ValueError as exc:
            _fail(error_code, f"Invalid {field_name}={raw!r}: {exc}")
    _fail(error_code, f"{field_name} must be {enum_cls.__name__} or str, got {type(raw).__name__}.")


def _require_strict_bool(val: object, field_name: str, code: JoinLifecycleErrorCode) -> bool:
    if not isinstance(val, bool):
        _fail(code, f"{field_name} must be strict bool, got {val!r}.")
    return val


def _coerce_uuid(value: UUID | str, field_name: str) -> UUID:
    if isinstance(value, UUID):
        return value
    if isinstance(value, str) and _UUID_CANONICAL_RE.fullmatch(value):
        return UUID(value)
    _fail(JoinLifecycleErrorCode.INVALID_DIGEST_OR_SIGNATURE, f"{field_name} must be canonical UUID.")


def _coerce_opt_uuid(value: UUID | str | None, field_name: str) -> UUID | None:
    return None if value is None else _coerce_uuid(value, field_name)


def _validate_family_code(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not _FAMILY_CODE_RE.fullmatch(value):
        _fail(JoinLifecycleErrorCode.INVALID_FAMILY_CODE, f"Invalid {field_name}={value!r}.")
    return value


def _validate_variant_key(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not _VARIANT_KEY_RE.fullmatch(value):
        _fail(JoinLifecycleErrorCode.INVALID_VARIANT_PARTITION_KEY, f"Invalid {field_name}={value!r}.")
    return value


def _validate_cardinality(min_instances: int, max_instances: int) -> None:
    if not (_is_strict_int(min_instances) and _is_strict_int(max_instances)):
        _fail(JoinLifecycleErrorCode.INVALID_INSTANCE_CARDINALITY, "Cardinality must be strict int.")
    if min_instances < 0 or max_instances < 1 or max_instances > MAX_JOIN_GRAFT_INSTANCES or min_instances > max_instances:
        _fail(JoinLifecycleErrorCode.INVALID_INSTANCE_CARDINALITY, f"Invalid bounds ({min_instances}, {max_instances}).")


def _validate_composite_delimiter(delimiter: str) -> str:
    if not isinstance(delimiter, str) or not (1 <= len(delimiter) <= MAX_JOIN_DELIMITER_LEN) or not _COMPOSITE_DELIMITER_RE.fullmatch(delimiter):
        _fail(JoinLifecycleErrorCode.INVALID_COMPOSITE_DELIMITER, f"Invalid composite_delimiter={delimiter!r}.")
    return delimiter


def _validate_sha256_hex(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not _SHA256_HEX_RE.fullmatch(value):
        _fail(JoinLifecycleErrorCode.INVALID_DIGEST_OR_SIGNATURE, f"{field_name} must be 64 lowercase hex.")
    return value


def _validate_ed25519_sig_hex(sig_hex: str, payload_sha256: str) -> str:
    if not isinstance(sig_hex, str) or not _ED25519_SIG_HEX_RE.fullmatch(sig_hex):
        _fail(JoinLifecycleErrorCode.INVALID_DIGEST_OR_SIGNATURE, "notary_ed25519_sig_hex must be 128 hex.")
    if sig_hex[:64] == sig_hex[64:] or sig_hex == payload_sha256 + payload_sha256:
        _fail(JoinLifecycleErrorCode.INVALID_DIGEST_OR_SIGNATURE, "Doubled SHA-256 substitute forbidden.")
    return sig_hex


def _validate_wal_lsn(raw: str, field_name: str) -> str:
    if not isinstance(raw, str) or not _WAL_LSN_UPPER_RE.fullmatch(raw):
        _fail(JoinLifecycleErrorCode.INVALID_DIGEST_OR_SIGNATURE, f"{field_name} must be canonical uppercase PG16 WalLsn.")
    try:
        WalLsn.parse(raw)
    except ValueError as exc:
        _fail(JoinLifecycleErrorCode.INVALID_DIGEST_OR_SIGNATURE, f"Invalid {field_name}={raw!r}: {exc}")
    return raw


def _validate_actor_sub(actor_sub: str, field_name: str) -> str:
    if not isinstance(actor_sub, str) or not (3 <= len(actor_sub) <= MAX_ACTOR_SUB_LEN) or not _ACTOR_SUB_RE.fullmatch(actor_sub):
        _fail(JoinLifecycleErrorCode.INVALID_ACTOR_SUBJECT, f"Invalid {field_name}={actor_sub!r}.")
    return actor_sub


def _validate_auth_age(age: int, field_name: str) -> None:
    if not _is_strict_int(age) or not (0 <= age <= MAX_JOIN_REVOCATION_AUTH_AGE_SECONDS):
        _fail(JoinLifecycleErrorCode.STEP_UP_AUTH_AGE_EXCEEDED, f"{field_name}={age!r} outside 0..900s.")


def _validate_nonneg_auth_age(age: int, field_name: str) -> None:
    if not _is_strict_int(age) or age < 0:
        _fail(JoinLifecycleErrorCode.STEP_UP_AUTH_AGE_EXCEEDED, f"{field_name}={age!r} must be >= 0.")


def _validate_opt_drg_code(code: str | None) -> None:
    if code is not None and (not isinstance(code, str) or not _DRG_CODE_RE.fullmatch(code)):
        _fail(JoinLifecycleErrorCode.PACK_PHYSICS_INCOMPATIBLE, f"Invalid compatibility_drg_model_code={code!r}.")


def _coerce_sample_codes(raw_samples: Sequence[str], field_name: str) -> tuple[str, ...]:
    if isinstance(raw_samples, (str, bytes)) or not isinstance(raw_samples, Sequence):
        _fail(JoinLifecycleErrorCode.GATE_G2_ROUNDTRIP_FAILED, f"{field_name} must be sequence of strings.")
    coerced = tuple(raw_samples)
    if len(coerced) > MAX_GATE_G2_SAMPLE_COUNT:
        _fail(JoinLifecycleErrorCode.GATE_G2_ROUNDTRIP_FAILED, f"{field_name} exceeds {MAX_GATE_G2_SAMPLE_COUNT}.")
    for item in coerced:
        if not isinstance(item, str) or not _SAMPLE_MODEL_CODE_RE.fullmatch(item):
            _fail(JoinLifecycleErrorCode.GATE_G2_ROUNDTRIP_FAILED, f"Invalid sample token {item!r}.")
    return coerced


def validate_join_mount_lexorank(raw_rank: str | None, *, required: bool = False) -> LexoRank | None:
    """Validates dense LexoRank (`RULE-07` / `00C INV-1.4`) for G1 inline sub-grammar mount slots."""
    if raw_rank is None:
        if required:
            _fail(JoinLifecycleErrorCode.MISSING_MOUNT_SLOT_LEXORANK, "G1 join requires mount_slot_lexorank.")
        return None
    if not isinstance(raw_rank, str) or not (1 <= len(raw_rank) <= MAX_JOIN_LEXORANK_LEN) or not _LEXORANK_RE.fullmatch(raw_rank):
        _fail(JoinLifecycleErrorCode.INVALID_MOUNT_SLOT_LEXORANK, f"Invalid mount_slot_lexorank={raw_rank!r}.")
    try:
        return LexoRank(raw_rank)
    except ValueError as exc:
        _fail(JoinLifecycleErrorCode.INVALID_MOUNT_SLOT_LEXORANK, str(exc))


def requires_z1_dual_key_revocation(
    physics_boundary_kind: GraftPhysicsBoundaryKind,
    attachment_policy: CrossSliceAttachmentPolicy,
) -> bool:
    """True whenever revoking the edge alters Z1 safety-shield physics or mandatory attachment."""
    return (
        physics_boundary_kind is GraftPhysicsBoundaryKind.WETTED_PROCESS_BARRIER_INSERTION
        or attachment_policy is CrossSliceAttachmentPolicy.MUST_ATTACH
    )


def assert_distinct_z1_dual_key_principals(
    *,
    proposer_actor_sub: str,
    approver_actor_sub: str | None,
    proposer_auth_age_seconds: int,
    approver_auth_age_seconds: int | None,
    requires_z1_dual_key: bool,
    approver_authority_role: JoinDualKeyAuthorityRole | None = None,
) -> None:
    """Fail-closed 2-person distinctness and <=900s step-up guard for Z1/MUST_ATTACH revocations."""
    _require_strict_bool(
        requires_z1_dual_key,
        "requires_z1_dual_key",
        JoinLifecycleErrorCode.Z1_DUAL_KEY_APPROVER_REQUIRED,
    )
    clean_proposer = _validate_actor_sub(proposer_actor_sub, "proposer_actor_sub")
    _validate_nonneg_auth_age(proposer_auth_age_seconds, "proposer_auth_age_seconds")
    if requires_z1_dual_key:
        if approver_actor_sub is None or approver_authority_role is not JoinDualKeyAuthorityRole.SAFETY_APPROVER_COUNTERSIGNER:
            _fail(JoinLifecycleErrorCode.Z1_DUAL_KEY_APPROVER_REQUIRED, "Z1/MUST_ATTACH requires SAFETY_APPROVER_COUNTERSIGNER.")
        if approver_auth_age_seconds is None:
            _fail(JoinLifecycleErrorCode.STEP_UP_AUTH_AGE_EXCEEDED, "approver_auth_age_seconds required.")
    if approver_auth_age_seconds is not None:
        _validate_auth_age(approver_auth_age_seconds, "approver_auth_age_seconds")
    if approver_actor_sub is not None:
        clean_approver = _validate_actor_sub(approver_actor_sub, "approver_actor_sub")
        if clean_proposer.casefold() == clean_approver.casefold():
            _fail(JoinLifecycleErrorCode.Z1_SELF_APPROVAL_FORBIDDEN, f"proposer == approver ({clean_proposer!r}).")


def normalize_sql_dependency_kind(raw_kind: str) -> DirectedEdgeKind:
    """Maps SQL `010`/`063` dependency_kind strings into pure Stratum-alpha `DirectedEdgeKind`."""
    if not isinstance(raw_kind, str) or not raw_kind.strip():
        _fail(JoinLifecycleErrorCode.UNKNOWN_DEPENDENCY_EDGE_KIND, f"Empty dependency_kind={raw_kind!r}.")
    token = raw_kind.strip().upper()
    if token in _SQL_DEPENDENCY_LOOKUP:
        return _SQL_DEPENDENCY_LOOKUP[token]
    try:
        return DirectedEdgeKind(token)
    except ValueError:
        pass
    if token.endswith("_COUSIN") and _FAMILY_CODE_RE.fullmatch(token):
        return DirectedEdgeKind.STATUTORY_COUSIN
    _fail(JoinLifecycleErrorCode.UNKNOWN_DEPENDENCY_EDGE_KIND, f"Unrecognized dependency_kind={raw_kind!r}.")


def detect_directed_join_cycles(edges: Sequence[tuple[str, str]]) -> tuple[tuple[str, ...], ...]:
    """Iterative Tarjan SCC + deterministic shortest closed-cycle witness extraction (O(V + E))."""
    adj: dict[str, list[str]] = {}
    nodes: set[str] = set()
    for src, dst in edges:
        nodes.add(src)
        nodes.add(dst)
        adj.setdefault(src, []).append(dst)
    for node in nodes:
        adj[node] = sorted(set(adj.get(node, ())))

    idx_seq = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    on_stack: set[str] = set()
    tarjan_stack: list[str] = []
    sccs: list[tuple[str, ...]] = []

    for start in sorted(nodes):
        if start in indices:
            continue
        call_stack: list[tuple[str, int]] = [(start, 0)]
        indices[start] = lowlink[start] = idx_seq
        idx_seq += 1
        tarjan_stack.append(start)
        on_stack.add(start)
        while call_stack:
            v, nbr_i = call_stack[-1]
            nbrs = adj[v]
            if nbr_i < len(nbrs):
                call_stack[-1] = (v, nbr_i + 1)
                w = nbrs[nbr_i]
                if w not in indices:
                    indices[w] = lowlink[w] = idx_seq
                    idx_seq += 1
                    tarjan_stack.append(w)
                    on_stack.add(w)
                    call_stack.append((w, 0))
                elif w in on_stack and indices[w] < lowlink[v]:
                    lowlink[v] = indices[w]
            else:
                call_stack.pop()
                if call_stack and lowlink[v] < lowlink[call_stack[-1][0]]:
                    lowlink[call_stack[-1][0]] = lowlink[v]
                if lowlink[v] == indices[v]:
                    comp: list[str] = []
                    while True:
                        m = tarjan_stack.pop()
                        on_stack.remove(m)
                        comp.append(m)
                        if m == v:
                            break
                    sccs.append(tuple(sorted(comp)))

    witnesses: list[tuple[str, ...]] = []
    for comp in sorted(sccs):
        if len(comp) == 1:
            if comp[0] in adj[comp[0]]:
                witnesses.append((comp[0], comp[0]))
            continue
        comp_set, root = set(comp), comp[0]
        queue: deque[tuple[str, tuple[str, ...]]] = deque([(root, (root,))])
        seen: set[str] = set()
        while queue:
            curr, path = queue.popleft()
            found = False
            for nxt in adj[curr]:
                if nxt not in comp_set:
                    continue
                if nxt == root:
                    witnesses.append(path + (root,))
                    found = True
                    break
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append((nxt, path + (nxt,)))
            if found:
                break
    return tuple(sorted(witnesses))


@dataclass(frozen=True, slots=True)
class CrossSliceJoinEdgeRecord:
    """Complete immutable persisted 024+063 cross-slice join edge record (Ring-0 single owner)."""

    edge_id: UUID
    tenant_id: TenantId
    host_family_code: str
    host_variant_partition_key: str
    target_family_code: str
    target_variant_partition_key: str
    link_mode: CrossSliceLinkMode
    attachment_policy: CrossSliceAttachmentPolicy
    physics_boundary_kind: GraftPhysicsBoundaryKind
    mount_slot_lexorank: str | None
    composite_delimiter: str
    min_instances: int
    max_instances: int
    link_status: CrossSliceLinkStatus
    proposed_by_slice_id: UUID | None = None
    host_anchor_id: UUID | None = None
    target_anchor_id: UUID | None = None
    host_premise_bbox_sha256: str | None = None
    target_premise_bbox_sha256: str | None = None
    compatibility_drg_model_code: str | None = None
    confirmed_steward_pin_id: UUID | None = None
    worm_governance_event_id: UUID | None = None
    confirmed_by_entra_oid: UUID | None = None
    revocation_worm_event_id: UUID | None = None
    revoked_by_proposer_sub: str | None = None
    revoked_by_approver_sub: str | None = None
    committed_wal_lsn: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.tenant_id, TenantId):
            raise TypeError("tenant_id must be a Ring-0 TenantId instance.")
        object.__setattr__(self, "edge_id", _coerce_uuid(self.edge_id, "edge_id"))
        _validate_family_code(self.host_family_code, "host_family_code")
        _validate_family_code(self.target_family_code, "target_family_code")
        _validate_variant_key(self.host_variant_partition_key, "host_variant_partition_key")
        _validate_variant_key(self.target_variant_partition_key, "target_variant_partition_key")
        if self.host_family_code == self.target_family_code:
            _fail(JoinLifecycleErrorCode.SELF_LOOP_FORBIDDEN, f"Self-loop on {self.host_family_code!r}.")
        object.__setattr__(self, "link_mode", _coerce_enum(CrossSliceLinkMode, self.link_mode, "link_mode"))
        object.__setattr__(self, "attachment_policy", _coerce_enum(CrossSliceAttachmentPolicy, self.attachment_policy, "attachment_policy"))
        object.__setattr__(self, "physics_boundary_kind", _coerce_enum(GraftPhysicsBoundaryKind, self.physics_boundary_kind, "physics_boundary_kind"))
        object.__setattr__(self, "link_status", _coerce_enum(CrossSliceLinkStatus, self.link_status, "link_status"))
        validate_join_mount_lexorank(self.mount_slot_lexorank, required=(self.link_mode is CrossSliceLinkMode.G1_INLINE_SUBGRAMMAR_GRAFT))
        _validate_composite_delimiter(self.composite_delimiter)
        _validate_cardinality(self.min_instances, self.max_instances)
        object.__setattr__(self, "proposed_by_slice_id", _coerce_opt_uuid(self.proposed_by_slice_id, "proposed_by_slice_id"))
        object.__setattr__(self, "host_anchor_id", _coerce_opt_uuid(self.host_anchor_id, "host_anchor_id"))
        object.__setattr__(self, "target_anchor_id", _coerce_opt_uuid(self.target_anchor_id, "target_anchor_id"))
        if self.host_anchor_id is not None and self.target_anchor_id is not None and self.host_anchor_id == self.target_anchor_id:
            _fail(JoinLifecycleErrorCode.MISSING_DUAL_BBOX_PROVENANCE, "host_anchor_id and target_anchor_id must be distinct.")
        object.__setattr__(self, "confirmed_steward_pin_id", _coerce_opt_uuid(self.confirmed_steward_pin_id, "confirmed_steward_pin_id"))
        object.__setattr__(self, "worm_governance_event_id", _coerce_opt_uuid(self.worm_governance_event_id, "worm_governance_event_id"))
        object.__setattr__(self, "confirmed_by_entra_oid", _coerce_opt_uuid(self.confirmed_by_entra_oid, "confirmed_by_entra_oid"))
        object.__setattr__(self, "revocation_worm_event_id", _coerce_opt_uuid(self.revocation_worm_event_id, "revocation_worm_event_id"))
        if self.host_premise_bbox_sha256 is not None:
            _validate_sha256_hex(self.host_premise_bbox_sha256, "host_premise_bbox_sha256")
        if self.target_premise_bbox_sha256 is not None:
            _validate_sha256_hex(self.target_premise_bbox_sha256, "target_premise_bbox_sha256")
        _validate_opt_drg_code(self.compatibility_drg_model_code)
        if self.link_status is CrossSliceLinkStatus.CONFIRMED_ACTIVE:
            if None in (self.host_anchor_id, self.target_anchor_id, self.host_premise_bbox_sha256, self.target_premise_bbox_sha256, self.worm_governance_event_id, self.confirmed_by_entra_oid):
                _fail(JoinLifecycleErrorCode.MISSING_DUAL_BBOX_PROVENANCE, "CONFIRMED_ACTIVE requires dual-bbox anchors, hashes, WORM event & actor.")
        if self.link_status is CrossSliceLinkStatus.REVOKED_SUPERSEDED:
            if self.revocation_worm_event_id is None or self.revoked_by_proposer_sub is None:
                _fail(JoinLifecycleErrorCode.INVALID_STATUS_TRANSITION, "REVOKED_SUPERSEDED requires revocation_worm_event_id & proposer.")
            assert_distinct_z1_dual_key_principals(
                proposer_actor_sub=self.revoked_by_proposer_sub,
                approver_actor_sub=self.revoked_by_approver_sub,
                proposer_auth_age_seconds=0,
                approver_auth_age_seconds=0 if self.revoked_by_approver_sub is not None else None,
                requires_z1_dual_key=requires_z1_dual_key_revocation(self.physics_boundary_kind, self.attachment_policy),
                approver_authority_role=JoinDualKeyAuthorityRole.SAFETY_APPROVER_COUNTERSIGNER if self.revoked_by_approver_sub is not None else None,
            )
        elif self.revoked_by_proposer_sub is not None and self.revoked_by_approver_sub is not None:
            assert_distinct_z1_dual_key_principals(
                proposer_actor_sub=self.revoked_by_proposer_sub,
                approver_actor_sub=self.revoked_by_approver_sub,
                proposer_auth_age_seconds=0,
                approver_auth_age_seconds=0,
                requires_z1_dual_key=False,
            )
        elif self.revoked_by_proposer_sub is not None:
            _validate_actor_sub(self.revoked_by_proposer_sub, "revoked_by_proposer_sub")
        elif self.revoked_by_approver_sub is not None:
            _validate_actor_sub(self.revoked_by_approver_sub, "revoked_by_approver_sub")
        if self.committed_wal_lsn is not None:
            _validate_wal_lsn(self.committed_wal_lsn, "committed_wal_lsn")

    def requires_z1_dual_key(self) -> bool:
        return requires_z1_dual_key_revocation(self.physics_boundary_kind, self.attachment_policy)


@dataclass(frozen=True, slots=True)
class CrossSliceJoinDryRunRequestDto:
    """Read-only G1/G2 join simulation request (Draft 2020-12 JSON Schema bijective)."""

    host_family_code: str
    target_family_code: str
    link_mode: CrossSliceLinkMode
    attachment_policy: CrossSliceAttachmentPolicy
    physics_boundary_kind: GraftPhysicsBoundaryKind
    host_variant_partition_key: str = "ROOT"
    target_variant_partition_key: str = "ROOT"
    mount_slot_lexorank: str | None = None
    composite_delimiter: str = " + "
    min_instances: int = 0
    max_instances: int = 1
    compatibility_drg_model_code: str | None = None
    host_sample_model_codes: tuple[str, ...] = ()
    target_sample_model_codes: tuple[str, ...] = ()
    required_stratum_beta_vertical_slug: str | None = None

    def __post_init__(self) -> None:
        _validate_family_code(self.host_family_code, "host_family_code")
        _validate_family_code(self.target_family_code, "target_family_code")
        _validate_variant_key(self.host_variant_partition_key, "host_variant_partition_key")
        _validate_variant_key(self.target_variant_partition_key, "target_variant_partition_key")
        object.__setattr__(self, "link_mode", _coerce_enum(CrossSliceLinkMode, self.link_mode, "link_mode"))
        object.__setattr__(self, "attachment_policy", _coerce_enum(CrossSliceAttachmentPolicy, self.attachment_policy, "attachment_policy"))
        object.__setattr__(self, "physics_boundary_kind", _coerce_enum(GraftPhysicsBoundaryKind, self.physics_boundary_kind, "physics_boundary_kind"))
        if self.mount_slot_lexorank is not None:
            validate_join_mount_lexorank(self.mount_slot_lexorank, required=False)
        _validate_composite_delimiter(self.composite_delimiter)
        _validate_cardinality(self.min_instances, self.max_instances)
        _validate_opt_drg_code(self.compatibility_drg_model_code)
        if self.required_stratum_beta_vertical_slug is not None and (
            not isinstance(self.required_stratum_beta_vertical_slug, str)
            or not _VERTICAL_SLUG_RE.fullmatch(self.required_stratum_beta_vertical_slug)
        ):
            _fail(JoinLifecycleErrorCode.PACK_PHYSICS_INCOMPATIBLE, f"Invalid vertical slug {self.required_stratum_beta_vertical_slug!r}.")
        object.__setattr__(self, "host_sample_model_codes", _coerce_sample_codes(self.host_sample_model_codes, "host_sample_model_codes"))
        object.__setattr__(self, "target_sample_model_codes", _coerce_sample_codes(self.target_sample_model_codes, "target_sample_model_codes"))


@dataclass(frozen=True, slots=True)
class CrossSliceJoinDryRunResultDto:
    """Deterministic read-only simulation verdict emitted by `evaluate_g1_join_dry_run`."""

    passed: bool
    host_family_code: str
    target_family_code: str
    link_mode: CrossSliceLinkMode
    error_codes: tuple[JoinLifecycleErrorCode, ...]
    diagnostics: tuple[str, ...]
    detected_cycle_paths: tuple[tuple[str, ...], ...]
    gate_g2_samples_passed: int
    requires_z1_dual_key_on_revoke: bool
    evaluated_readonly_tx: bool = True

    def __post_init__(self) -> None:
        _require_strict_bool(self.passed, "passed", JoinLifecycleErrorCode.INVALID_STATUS_TRANSITION)
        _require_strict_bool(self.requires_z1_dual_key_on_revoke, "requires_z1_dual_key_on_revoke", JoinLifecycleErrorCode.Z1_DUAL_KEY_APPROVER_REQUIRED)
        _require_strict_bool(self.evaluated_readonly_tx, "evaluated_readonly_tx", JoinLifecycleErrorCode.INVALID_STATUS_TRANSITION)
        _validate_family_code(self.host_family_code, "host_family_code")
        _validate_family_code(self.target_family_code, "target_family_code")
        object.__setattr__(self, "link_mode", _coerce_enum(CrossSliceLinkMode, self.link_mode, "link_mode"))
        if not _is_strict_int(self.gate_g2_samples_passed) or not (0 <= self.gate_g2_samples_passed <= TARGET_GATE_G2_ROUNDTRIP_COUNT):
            _fail(JoinLifecycleErrorCode.GATE_G2_ROUNDTRIP_FAILED, f"gate_g2_samples_passed must be strict int in 0..{TARGET_GATE_G2_ROUNDTRIP_COUNT}, got {self.gate_g2_samples_passed!r}.")
        if not isinstance(self.error_codes, tuple) or not all(isinstance(code, JoinLifecycleErrorCode) for code in self.error_codes):
            _fail(JoinLifecycleErrorCode.INVALID_STATUS_TRANSITION, "error_codes must be immutable tuple[JoinLifecycleErrorCode, ...].")
        if not isinstance(self.diagnostics, tuple) or not all(isinstance(msg, str) for msg in self.diagnostics):
            _fail(JoinLifecycleErrorCode.INVALID_STATUS_TRANSITION, "diagnostics must be immutable tuple[str, ...].")
        if not isinstance(self.detected_cycle_paths, tuple) or not all(
            isinstance(path, tuple)
            and len(path) >= 2
            and all(isinstance(node, str) and bool(_FAMILY_CODE_RE.fullmatch(node)) for node in path)
            for path in self.detected_cycle_paths
        ):
            _fail(JoinLifecycleErrorCode.JOIN_CYCLE_DETECTED, "detected_cycle_paths must be immutable tuple[tuple[str, ...], ...] with >= 2 valid family codes per cycle.")
        if self.passed != (len(self.error_codes) == 0):
            _fail(JoinLifecycleErrorCode.INVALID_STATUS_TRANSITION, f"passed={self.passed!r} contradicts error_codes count={len(self.error_codes)}.")


@dataclass(frozen=True, slots=True)
class CrossSliceJoinProposalRequestDto:
    """G2 Propose command carrying mandatory dual-bbox spatial provenance."""

    host_family_code: str
    target_family_code: str
    link_mode: CrossSliceLinkMode
    attachment_policy: CrossSliceAttachmentPolicy
    physics_boundary_kind: GraftPhysicsBoundaryKind
    host_anchor_id: UUID
    target_anchor_id: UUID
    host_premise_bbox_sha256: str
    target_premise_bbox_sha256: str
    proposed_by_slice_id: UUID | None = None
    host_variant_partition_key: str = "ROOT"
    target_variant_partition_key: str = "ROOT"
    mount_slot_lexorank: str | None = None
    composite_delimiter: str = " + "
    min_instances: int = 0
    max_instances: int = 1
    compatibility_drg_model_code: str | None = None

    def __post_init__(self) -> None:
        _validate_family_code(self.host_family_code, "host_family_code")
        _validate_family_code(self.target_family_code, "target_family_code")
        _validate_variant_key(self.host_variant_partition_key, "host_variant_partition_key")
        _validate_variant_key(self.target_variant_partition_key, "target_variant_partition_key")
        if self.host_family_code == self.target_family_code:
            _fail(JoinLifecycleErrorCode.SELF_LOOP_FORBIDDEN, f"Self-loop proposal on {self.host_family_code!r}.")
        object.__setattr__(self, "link_mode", _coerce_enum(CrossSliceLinkMode, self.link_mode, "link_mode"))
        object.__setattr__(self, "attachment_policy", _coerce_enum(CrossSliceAttachmentPolicy, self.attachment_policy, "attachment_policy"))
        object.__setattr__(self, "physics_boundary_kind", _coerce_enum(GraftPhysicsBoundaryKind, self.physics_boundary_kind, "physics_boundary_kind"))
        if self.host_anchor_id is None or self.target_anchor_id is None:
            _fail(JoinLifecycleErrorCode.MISSING_DUAL_BBOX_PROVENANCE, "Proposal requires host_anchor_id & target_anchor_id.")
        object.__setattr__(self, "host_anchor_id", _coerce_uuid(self.host_anchor_id, "host_anchor_id"))
        object.__setattr__(self, "target_anchor_id", _coerce_uuid(self.target_anchor_id, "target_anchor_id"))
        if self.host_anchor_id == self.target_anchor_id:
            _fail(JoinLifecycleErrorCode.MISSING_DUAL_BBOX_PROVENANCE, "host_anchor_id and target_anchor_id must be distinct.")
        object.__setattr__(self, "proposed_by_slice_id", _coerce_opt_uuid(self.proposed_by_slice_id, "proposed_by_slice_id"))
        _validate_sha256_hex(self.host_premise_bbox_sha256, "host_premise_bbox_sha256")
        _validate_sha256_hex(self.target_premise_bbox_sha256, "target_premise_bbox_sha256")
        validate_join_mount_lexorank(self.mount_slot_lexorank, required=(self.link_mode is CrossSliceLinkMode.G1_INLINE_SUBGRAMMAR_GRAFT))
        _validate_composite_delimiter(self.composite_delimiter)
        _validate_cardinality(self.min_instances, self.max_instances)
        _validate_opt_drg_code(self.compatibility_drg_model_code)


@dataclass(frozen=True, slots=True)
class CrossSliceJoinConfirmationRequestDto:
    """G2 Steward Confirm command enforcing OCC expected_current_status & Gate G2 samples."""

    edge_id: UUID
    expected_current_status: CrossSliceLinkStatus
    host_sample_model_codes: tuple[str, ...] = ()
    target_sample_model_codes: tuple[str, ...] = ()
    confirmed_steward_pin_id: UUID | None = None
    confirmation_rationale: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "edge_id", _coerce_uuid(self.edge_id, "edge_id"))
        status = _coerce_enum(CrossSliceLinkStatus, self.expected_current_status, "expected_current_status")
        object.__setattr__(self, "expected_current_status", status)
        if status not in (CrossSliceLinkStatus.AWAITING_STEWARD_CONFIRM, CrossSliceLinkStatus.STALE_PREMISE_REQUIRES_RECONFIRM):
            _fail(JoinLifecycleErrorCode.INVALID_STATUS_TRANSITION, f"Cannot confirm from {status.value!r}.")
        object.__setattr__(self, "host_sample_model_codes", _coerce_sample_codes(self.host_sample_model_codes, "host_sample_model_codes"))
        object.__setattr__(self, "target_sample_model_codes", _coerce_sample_codes(self.target_sample_model_codes, "target_sample_model_codes"))
        object.__setattr__(self, "confirmed_steward_pin_id", _coerce_opt_uuid(self.confirmed_steward_pin_id, "confirmed_steward_pin_id"))
        if not isinstance(self.confirmation_rationale, str) or len(self.confirmation_rationale) > MAX_JOIN_REASON_LEN:
            _fail(JoinLifecycleErrorCode.INVALID_REVOCATION_REASON, f"confirmation_rationale exceeds {MAX_JOIN_REASON_LEN} chars.")


@dataclass(frozen=True, slots=True)
class CrossSliceJoinRevocationRequestDto:
    """Z1 Dual-Key Revocation command (Draft 2020-12 JSON Schema bijective; zero DELETE)."""

    edge_id: UUID
    expected_current_status: CrossSliceLinkStatus
    revocation_reason: str
    proposer_actor_sub: str
    proposer_authority_role: JoinDualKeyAuthorityRole
    proposer_auth_age_seconds: int
    approver_actor_sub: str | None = None
    approver_authority_role: JoinDualKeyAuthorityRole | None = None
    approver_auth_age_seconds: int | None = None
    requires_z1_dual_key: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "edge_id", _coerce_uuid(self.edge_id, "edge_id"))
        status = _coerce_enum(CrossSliceLinkStatus, self.expected_current_status, "expected_current_status")
        object.__setattr__(self, "expected_current_status", status)
        if status is not CrossSliceLinkStatus.CONFIRMED_ACTIVE:
            _fail(JoinLifecycleErrorCode.INVALID_STATUS_TRANSITION, f"Only CONFIRMED_ACTIVE revocable, got {status.value!r}.")
        if not isinstance(self.revocation_reason, str) or not (MIN_JOIN_REASON_LEN <= len(self.revocation_reason) <= MAX_JOIN_REASON_LEN) or not _REVOCATION_REASON_RE.fullmatch(self.revocation_reason):
            _fail(JoinLifecycleErrorCode.INVALID_REVOCATION_REASON, "revocation_reason must be 8..512 trimmed printable ASCII.")
        _require_strict_bool(self.requires_z1_dual_key, "requires_z1_dual_key", JoinLifecycleErrorCode.Z1_DUAL_KEY_APPROVER_REQUIRED)
        object.__setattr__(
            self,
            "proposer_authority_role",
            _coerce_enum(JoinDualKeyAuthorityRole, self.proposer_authority_role, "proposer_authority_role", error_code=JoinLifecycleErrorCode.Z1_DUAL_KEY_APPROVER_REQUIRED),
        )
        if self.approver_authority_role is not None:
            object.__setattr__(
                self,
                "approver_authority_role",
                _coerce_enum(JoinDualKeyAuthorityRole, self.approver_authority_role, "approver_authority_role", error_code=JoinLifecycleErrorCode.Z1_DUAL_KEY_APPROVER_REQUIRED),
            )
        assert_distinct_z1_dual_key_principals(
            proposer_actor_sub=self.proposer_actor_sub,
            approver_actor_sub=self.approver_actor_sub,
            proposer_auth_age_seconds=self.proposer_auth_age_seconds,
            approver_auth_age_seconds=self.approver_auth_age_seconds,
            requires_z1_dual_key=self.requires_z1_dual_key,
            approver_authority_role=self.approver_authority_role,
        )


@dataclass(frozen=True, slots=True)
class CrossSliceJoinRevocationReceiptDto:
    """Immutable WORM-notarized revocation receipt returned by `revoke_cross_slice_join_async`."""

    revocation_log_id: UUID
    edge_id: UUID
    tenant_id: TenantId
    previous_status: CrossSliceLinkStatus
    new_status: CrossSliceLinkStatus
    is_z1_safety_shield: bool
    proposer_actor_sub: str
    approver_actor_sub: str | None
    worm_governance_event_id: UUID
    notary_key_id: str
    notary_ed25519_sig_hex: str
    revocation_payload_jcs_sha256: str
    dirty_families_enqueued: tuple[str, ...]
    committed_wal_lsn: str

    def __post_init__(self) -> None:
        if not isinstance(self.tenant_id, TenantId):
            raise TypeError("tenant_id must be a Ring-0 TenantId instance.")
        _require_strict_bool(self.is_z1_safety_shield, "is_z1_safety_shield", JoinLifecycleErrorCode.Z1_DUAL_KEY_APPROVER_REQUIRED)
        object.__setattr__(self, "revocation_log_id", _coerce_uuid(self.revocation_log_id, "revocation_log_id"))
        object.__setattr__(self, "edge_id", _coerce_uuid(self.edge_id, "edge_id"))
        object.__setattr__(self, "worm_governance_event_id", _coerce_uuid(self.worm_governance_event_id, "worm_governance_event_id"))
        prev = _coerce_enum(CrossSliceLinkStatus, self.previous_status, "previous_status")
        curr = _coerce_enum(CrossSliceLinkStatus, self.new_status, "new_status")
        if prev is not CrossSliceLinkStatus.CONFIRMED_ACTIVE or curr is not CrossSliceLinkStatus.REVOKED_SUPERSEDED:
            _fail(JoinLifecycleErrorCode.INVALID_STATUS_TRANSITION, f"Expected CONFIRMED_ACTIVE -> REVOKED_SUPERSEDED, got {prev} -> {curr}.")
        object.__setattr__(self, "previous_status", prev)
        object.__setattr__(self, "new_status", curr)
        _validate_sha256_hex(self.revocation_payload_jcs_sha256, "revocation_payload_jcs_sha256")
        if not isinstance(self.notary_key_id, str) or not _NOTARY_KEY_ID_RE.fullmatch(self.notary_key_id):
            _fail(JoinLifecycleErrorCode.INVALID_DIGEST_OR_SIGNATURE, "notary_key_id must be 4..128 trimmed printable ASCII chars.")
        _validate_ed25519_sig_hex(self.notary_ed25519_sig_hex, self.revocation_payload_jcs_sha256)
        assert_distinct_z1_dual_key_principals(
            proposer_actor_sub=self.proposer_actor_sub,
            approver_actor_sub=self.approver_actor_sub,
            proposer_auth_age_seconds=0,
            approver_auth_age_seconds=0 if self.approver_actor_sub is not None else None,
            requires_z1_dual_key=self.is_z1_safety_shield,
            approver_authority_role=JoinDualKeyAuthorityRole.SAFETY_APPROVER_COUNTERSIGNER if self.approver_actor_sub is not None else None,
        )
        if not isinstance(self.dirty_families_enqueued, tuple):
            _fail(JoinLifecycleErrorCode.INVALID_FAMILY_CODE, "dirty_families_enqueued must be immutable tuple[str, ...].")
        if len(self.dirty_families_enqueued) < 2:
            _fail(JoinLifecycleErrorCode.INVALID_FAMILY_CODE, "Revocation must enqueue >= 2 dirty families.")
        for fam in self.dirty_families_enqueued:
            _validate_family_code(fam, "dirty_families_enqueued")
        _validate_wal_lsn(self.committed_wal_lsn, "committed_wal_lsn")


def _verify_g1_composite_roundtrip_closure(
    *,
    host_samples: tuple[str, ...],
    target_samples: tuple[str, ...],
    delimiter: str,
    min_instances: int,
    max_instances: int,
) -> tuple[bool, int, tuple[str, ...]]:
    """Pure Ring-0 Gate G2 20-sample bijective formatter/parser with delimiter-collision guard."""
    if len(host_samples) < MIN_GATE_G2_SAMPLE_COUNT or len(target_samples) < MIN_GATE_G2_SAMPLE_COUNT:
        return (False, 0, ("Gate G2 requires >= 1 host and >= 1 target sample model code.",))
    for tok in host_samples + target_samples:
        if delimiter in tok:
            return (False, 0, (f"Delimiter {delimiter!r} collides with sample token {tok!r}.",))
    passed, errors = 0, []
    for idx in range(TARGET_GATE_G2_ROUNDTRIP_COUNT):
        h_code = host_samples[idx % len(host_samples)]
        t_code = target_samples[idx % len(target_samples)]
        qty = max(1, min_instances) if (idx % 2 == 0 or max_instances == 1) else min(max_instances, 2)
        rendered = f"{h_code}{delimiter}{f'{qty}x {t_code}' if qty > 1 else t_code}"
        parts = [seg.strip() for seg in rendered.split(delimiter)]
        if len(parts) != 2:
            errors.append(f"Sample {idx} split into {len(parts)} segments.")
            continue
        p_host, p_rhs = parts
        if "x " in p_rhs and p_rhs.split("x ", 1)[0].isdigit():
            q_s, m_s = p_rhs.split("x ", 1)
            p_qty, p_mod = int(q_s), m_s
        else:
            p_qty, p_mod = 1, p_rhs
        if p_host == h_code and p_qty == qty and p_mod == t_code:
            passed += 1
        else:
            errors.append(f"Sample {idx} mismatch on {rendered!r}.")
    return (passed == TARGET_GATE_G2_ROUNDTRIP_COUNT and not errors, passed, tuple(errors))


def evaluate_g1_join_dry_run(
    *,
    request: CrossSliceJoinDryRunRequestDto,
    active_families: frozenset[str],
    existing_edges: Sequence[CrossSliceJoinEdgeRecord],
    bound_vertical_slugs: frozenset[str] = frozenset(),
    known_drg_model_codes: frozenset[str] = frozenset(),
) -> CrossSliceJoinDryRunResultDto:
    """Zero-DB-write deterministic G1/G2 join simulator (acyclicity, LexoRank, Stratum-beta, Gate G2)."""
    error_codes: list[JoinLifecycleErrorCode] = []
    diagnostics: list[str] = []
    if request.host_family_code not in active_families:
        error_codes.append(JoinLifecycleErrorCode.DANGLING_HOST_FAMILY)
        diagnostics.append(f"Host family {request.host_family_code!r} is inactive.")
    if request.target_family_code not in active_families:
        error_codes.append(JoinLifecycleErrorCode.DANGLING_TARGET_FAMILY)
        diagnostics.append(f"Target family {request.target_family_code!r} is inactive.")
    if request.host_family_code == request.target_family_code:
        error_codes.append(JoinLifecycleErrorCode.SELF_LOOP_FORBIDDEN)
        diagnostics.append(f"Self-loop forbidden on {request.host_family_code!r}.")
    if request.link_mode is CrossSliceLinkMode.G1_INLINE_SUBGRAMMAR_GRAFT:
        try:
            validate_join_mount_lexorank(request.mount_slot_lexorank, required=True)
        except JoinLifecycleContractError as exc:
            error_codes.append(exc.code)
            diagnostics.append(exc.detail)
    if request.required_stratum_beta_vertical_slug is not None and request.required_stratum_beta_vertical_slug not in bound_vertical_slugs:
        error_codes.append(JoinLifecycleErrorCode.PACK_PHYSICS_INCOMPATIBLE)
        diagnostics.append(f"Unbound Stratum-beta pack {request.required_stratum_beta_vertical_slug!r}.")
    if request.compatibility_drg_model_code is not None and known_drg_model_codes and request.compatibility_drg_model_code not in known_drg_model_codes:
        error_codes.append(JoinLifecycleErrorCode.PACK_PHYSICS_INCOMPATIBLE)
        diagnostics.append(f"Unknown DRG model {request.compatibility_drg_model_code!r}.")

    active_graph = [(e.host_family_code, e.target_family_code) for e in existing_edges if e.link_status is CrossSliceLinkStatus.CONFIRMED_ACTIVE]
    active_graph.append((request.host_family_code, request.target_family_code))
    cycle_paths = detect_directed_join_cycles(active_graph)
    if cycle_paths and JoinLifecycleErrorCode.SELF_LOOP_FORBIDDEN not in error_codes:
        error_codes.append(JoinLifecycleErrorCode.JOIN_CYCLE_DETECTED)
        diagnostics.extend(f"Cycle detected: {' -> '.join(c)}." for c in cycle_paths)

    g2_passed = TARGET_GATE_G2_ROUNDTRIP_COUNT
    if request.link_mode is CrossSliceLinkMode.G1_INLINE_SUBGRAMMAR_GRAFT:
        g2_ok, g2_passed, g2_errs = _verify_g1_composite_roundtrip_closure(
            host_samples=request.host_sample_model_codes,
            target_samples=request.target_sample_model_codes,
            delimiter=request.composite_delimiter,
            min_instances=request.min_instances,
            max_instances=request.max_instances,
        )
        if not g2_ok:
            error_codes.append(JoinLifecycleErrorCode.GATE_G2_ROUNDTRIP_FAILED)
            diagnostics.extend(g2_errs)

    dedup = tuple(dict.fromkeys(error_codes))
    return CrossSliceJoinDryRunResultDto(
        passed=(len(dedup) == 0),
        host_family_code=request.host_family_code,
        target_family_code=request.target_family_code,
        link_mode=request.link_mode,
        error_codes=dedup,
        diagnostics=tuple(diagnostics),
        detected_cycle_paths=cycle_paths,
        gate_g2_samples_passed=g2_passed,
        requires_z1_dual_key_on_revoke=requires_z1_dual_key_revocation(request.physics_boundary_kind, request.attachment_policy),
        evaluated_readonly_tx=True,
    )


__all__ = [
    "CrossSliceAttachmentPolicy",
    "CrossSliceJoinConfirmationRequestDto",
    "CrossSliceJoinDryRunRequestDto",
    "CrossSliceJoinDryRunResultDto",
    "CrossSliceJoinEdgeRecord",
    "CrossSliceJoinProposalRequestDto",
    "CrossSliceJoinRevocationReceiptDto",
    "CrossSliceJoinRevocationRequestDto",
    "CrossSliceLinkMode",
    "CrossSliceLinkStatus",
    "DirectedEdgeKind",
    "GraftPhysicsBoundaryKind",
    "JoinDualKeyAuthorityRole",
    "JoinLifecycleContractError",
    "JoinLifecycleErrorCode",
    "MAX_ACTOR_SUB_LEN",
    "MAX_GATE_G2_SAMPLE_COUNT",
    "MAX_JOIN_DELIMITER_LEN",
    "MAX_JOIN_GRAFT_INSTANCES",
    "MAX_JOIN_LEXORANK_LEN",
    "MAX_JOIN_REASON_LEN",
    "MAX_JOIN_REVOCATION_AUTH_AGE_SECONDS",
    "MIN_GATE_G2_SAMPLE_COUNT",
    "MIN_JOIN_REASON_LEN",
    "TARGET_GATE_G2_ROUNDTRIP_COUNT",
    "assert_distinct_z1_dual_key_principals",
    "detect_directed_join_cycles",
    "evaluate_g1_join_dry_run",
    "normalize_sql_dependency_kind",
    "requires_z1_dual_key_revocation",
    "validate_join_mount_lexorank",
]
