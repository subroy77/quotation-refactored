"""Ring 0 Shared Kernel Supply Seam Crypto Merkle Receipts & Gear-1 Errata Contracts (`Q-DS-45`).

Pure Python stdlib frozen value objects and verifiers (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import re

_SHA256_LOWER_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)

_ERRATUM_CODE_RE = re.compile(r"\AE-[0-9]{2,3}\Z", re.ASCII)


class ErratumTargetLayer(StrEnum):
    """Governance layer classification for read-only deferred human-ratified errata records."""

    RATIFIED_CONSTITUTION_00 = "RATIFIED_CONSTITUTION_00"
    STAGED_CANDIDATES_00B = "STAGED_CANDIDATES_00B"
    ARCHITECTURE_FOUNDATION_01 = "ARCHITECTURE_FOUNDATION_01"
    SUPPLY_DECISION_DOC_02 = "SUPPLY_DECISION_DOC_02"


@dataclass(frozen=True, slots=True)
class EpochBundleSealVerificationReceipt:
    """Cryptographic parity witness binding PG16 epoch merkle root, .tar.zst seal, and tenant identity."""

    tenant_id_str: str
    cartridge_epoch_id: str
    unified_merkle_root_sha256: str
    skills_manifest_sha256: str | None
    skill_entry_count: int
    tenant_bound_verified: bool
    issuer_bound_verified: bool

    def __post_init__(self) -> None:
        if not self.tenant_id_str.strip():
            raise ValueError("SEAL_RECEIPT_EMPTY_TENANT_ID")
        if not self.cartridge_epoch_id.strip():
            raise ValueError("SEAL_RECEIPT_EMPTY_EPOCH_ID")
        if not _SHA256_LOWER_RE.fullmatch(self.unified_merkle_root_sha256):
            raise ValueError("SEAL_RECEIPT_INVALID_MERKLE_ROOT_SHA256")
        if self.skills_manifest_sha256 is not None and not _SHA256_LOWER_RE.fullmatch(
            self.skills_manifest_sha256
        ):
            raise ValueError("SEAL_RECEIPT_INVALID_SKILLS_MANIFEST_SHA256")
        if (
            isinstance(self.skill_entry_count, bool)
            or not isinstance(self.skill_entry_count, int)
            or self.skill_entry_count < 0
        ):
            raise ValueError("SEAL_RECEIPT_NEGATIVE_SKILL_COUNT")
        if self.skill_entry_count == 0 and self.skills_manifest_sha256 is not None:
            raise ValueError("SEAL_RECEIPT_UNEXPECTED_SKILLS_MANIFEST_ON_ZERO_ENTRIES")
        if self.skill_entry_count > 0 and self.skills_manifest_sha256 is None:
            raise ValueError("SEAL_RECEIPT_MISSING_SKILLS_MANIFEST_FOR_NONEMPTY_SKILLS")


@dataclass(frozen=True, slots=True)
class SkillPlaybookVerificationSummary:
    """Immutable linker witness emitted by Hoare skill-subtyping verification during epoch sealing."""

    verified_playbook_count: int
    total_reference_slice_count: int
    leaf_skills_sha256: str
    subtyping_closed: bool
    diagnostics: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if (
            isinstance(self.verified_playbook_count, bool)
            or isinstance(self.total_reference_slice_count, bool)
            or self.verified_playbook_count < 0
            or self.total_reference_slice_count < 0
        ):
            raise ValueError("SKILL_SUMMARY_NEGATIVE_COUNT")
        if not _SHA256_LOWER_RE.fullmatch(self.leaf_skills_sha256):
            raise ValueError("SKILL_SUMMARY_INVALID_LEAF_SHA256")
        if any(not d.strip() for d in self.diagnostics):
            raise ValueError("SKILL_SUMMARY_BLANK_DIAGNOSTIC_ENTRY")
        if self.subtyping_closed and self.diagnostics:
            raise ValueError("SKILL_SUMMARY_CLOSED_WITH_DIAGNOSTICS")
        if not self.subtyping_closed and not self.diagnostics:
            raise ValueError("SKILL_SUMMARY_FAILED_WITHOUT_DIAGNOSTICS")


@dataclass(frozen=True, slots=True)
class GovernanceErratumRecord:
    """Read-only tracking descriptor for deferred Gear-1 human-ratified specification errata."""

    erratum_code: str
    target_layer: ErratumTargetLayer
    target_document_relpath: str
    conflict_summary: str
    authoritative_resolution: str
    requires_human_ratification: bool = True

    def __post_init__(self) -> None:
        if not _ERRATUM_CODE_RE.fullmatch(self.erratum_code):
            raise ValueError(f"ERRATUM_INVALID_CODE: {self.erratum_code!r}")
        rel = self.target_document_relpath.strip()
        if (
            not rel
            or ".." in rel
            or rel.startswith(("/", "\\"))
            or ":" in rel.split("/")[0].split("\\")[0]
        ):
            raise ValueError("ERRATUM_INVALID_RELPATH")
        if not self.conflict_summary.strip() or not self.authoritative_resolution.strip():
            raise ValueError("ERRATUM_EMPTY_CONFLICT_OR_RESOLUTION")


def verify_epoch_bundle_seal_receipt(
    *,
    receipt: EpochBundleSealVerificationReceipt,
    expected_tenant_id_str: str,
    expected_pg_merkle_root_sha256: str,
) -> EpochBundleSealVerificationReceipt:
    """Fail-closed verifier proving tenant binding, issuer binding, and PG16-to-bundle Merkle parity."""
    if not receipt.tenant_bound_verified or not receipt.issuer_bound_verified:
        raise PermissionError("SEAL_RECEIPT_UNVERIFIED_TENANT_OR_ISSUER_LINK")
    if receipt.tenant_id_str.strip().lower() != expected_tenant_id_str.strip().lower():
        raise PermissionError("LINK2_CROSS_TENANT_SEAL_REPLAY_BLOCKED")
    if not _SHA256_LOWER_RE.fullmatch(expected_pg_merkle_root_sha256):
        raise ValueError("EXPECTED_PG_MERKLE_ROOT_INVALID_SHA256")
    if receipt.unified_merkle_root_sha256 != expected_pg_merkle_root_sha256:
        raise PermissionError("MERKLE_ROOT_SPLIT_BRAIN_DETECTED")
    return receipt


def build_skill_playbook_verification_summary(
    *,
    verified_playbook_count: int,
    total_reference_slice_count: int,
    leaf_skills_sha256: str,
    diagnostics: tuple[str, ...] = (),
) -> SkillPlaybookVerificationSummary:
    """Constructs a canonical Check C11 summary where zero diagnostics strictly implies closure."""
    return SkillPlaybookVerificationSummary(
        verified_playbook_count=verified_playbook_count,
        total_reference_slice_count=total_reference_slice_count,
        leaf_skills_sha256=leaf_skills_sha256,
        subtyping_closed=(len(diagnostics) == 0),
        diagnostics=diagnostics,
    )


def verify_governance_erratum_record(record: GovernanceErratumRecord) -> GovernanceErratumRecord:
    """Enforces RULE-02 / RULE-09 invariant: 00* and 01/ errata always require human Gear-1 ratification."""
    if record.target_layer in (
        ErratumTargetLayer.RATIFIED_CONSTITUTION_00,
        ErratumTargetLayer.STAGED_CANDIDATES_00B,
        ErratumTargetLayer.ARCHITECTURE_FOUNDATION_01,
    ) and not record.requires_human_ratification:
        raise PermissionError(
            f"GEAR1_HUMAN_RATIFICATION_MANDATORY:{record.erratum_code}:{record.target_layer.value}"
        )
    return record


__all__: tuple[str, ...] = (
    "EpochBundleSealVerificationReceipt",
    "ErratumTargetLayer",
    "GovernanceErratumRecord",
    "SkillPlaybookVerificationSummary",
    "build_skill_playbook_verification_summary",
    "verify_epoch_bundle_seal_receipt",
    "verify_governance_erratum_record",
)
