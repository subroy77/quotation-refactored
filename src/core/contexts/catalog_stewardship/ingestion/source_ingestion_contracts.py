"""Pure Core Hexagon 3-Door Source Ingestion, OS/WIP Sieve & 4-Class RBAC Router (`Q-SS-12`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 5: System of Compliance x Col 1: Pure In-Engine Symbolic Kernel (`0` SDK Imports, `0` Floats, `0` Tenant Nouns)]
- Is It a Sidecar?: NO (`100%` pure Python stdlib domain contracts enforced by `FG-01` & `FG-09`).

Core Invariants:
1. Unified 3-Door Arrival (`SupplyIngestionDoorKind`): Browser drop (`D1`), authenticated CLI sync (`D2`),
   and external discovery staging (`D3`) share one RBAC-enforced preflight & quarantine contract.
2. Deterministic OS/Lock Noise Sieve: Drops `~$*`, `.DS_Store`, `Thumbs.db`, `desktop.ini`, `0`-byte,
   and `> 250 MiB` files before touching database or object storage.
3. 4-Class Artifact Router & Separation of Privilege (`SupplyArtifactClass`):
   - `CORPORATE_OUTPUT_TEMPLATE` routes to zero-OCR OpenXML sanitization (`invokes_paid_layout_ocr = False`).
   - `QA_STATUTORY_CERT_PDF` and `NORMATIVE_STANDARD_SEED` allow upload by either `CATALOG_STEWARD`
     (`UPLOAD_SUPPLY_SOURCE`) or `SAFETY_APPROVER` (`RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE`), while
     always requiring `SAFETY_APPROVER` counter-sign before `T1` authority activation.
4. Quarantine Magic-Byte Attestation: Verifies `%PDF-` header on PDF arrivals and OpenXML ZIP `PK\\x03\\x04`
   header on `.docx/.xlsx` templates so spoofed HTML/executables renamed to `.pdf` never enter staging.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import PurePosixPath
import re

from src.core.shared_kernel.identity_and_governance import AuthenticatedPrincipal, SystemPermission

QUIET_WINDOW_SECONDS: int = 120
MAX_SUPPLY_SOURCE_BYTES: int = 250 * 1024 * 1024  # 250 MiB ceiling (lockstep with Q-S1P-11)

OS_NOISE_EXACT_NAMES: frozenset[str] = frozenset({"thumbs.db", ".ds_store", "desktop.ini"})
OS_NOISE_PREFIXES: tuple[str, ...] = ("~$", ".~", "._")
OS_NOISE_SUFFIXES: tuple[str, ...] = (".tmp", ".bak", ".lnk", ".swp", ".crdownload", ".part")

ALLOWED_SUPPLY_EXTENSIONS: frozenset[str] = frozenset(
    {".pdf", ".docx", ".xlsx", ".html", ".json"}
)

WIP_DRAFT_PATH_RE = re.compile(
    r"(?i)(?:^|[\s_/\\.\-])(?:draft|wip|do[_\s\-]*not[_\s\-]*use|rough|obsolete|backup|copy\s+of)(?:$|[\s_/\\.\-\d])"
)

DEFAULT_STATUTORY_CERT_PATH_TOKENS: tuple[str, ...] = (
    "/cert",
    "certificate",
    "statutory",
    "type_approval",
    "atex",
    "iecex",
    "ul_",
    "fm_",
    "ped_",
    "ce_cert",
    "sil_",
    "tuv",
    "t\u00fcv",
    "dnv",
    "csa_",
    "vds_",
    "peso",
    "ccoe",
    "ibr_cert",
)


class SupplyIngestionDoorKind(StrEnum):
    """Canonical arrival door recorded on every Supply batch, session, and job."""

    D1_WEB_WORKBENCH_DROP = "D1_WEB_WORKBENCH_DROP"
    D2_CLI_AUTHENTICATED_SEEDER = "D2_CLI_AUTHENTICATED_SEEDER"
    D3_EXTERNAL_CONNECTOR_DISCOVERY = "D3_EXTERNAL_CONNECTOR_DISCOVERY"


class SupplyArtifactClass(StrEnum):
    """4-way Supply-Side artifact classification governing RBAC and OCR routing."""

    CATALOG_OR_IOM_PDF = "CATALOG_OR_IOM_PDF"
    QA_STATUTORY_CERT_PDF = "QA_STATUTORY_CERT_PDF"
    CORPORATE_OUTPUT_TEMPLATE = "CORPORATE_OUTPUT_TEMPLATE"
    NORMATIVE_STANDARD_SEED = "NORMATIVE_STANDARD_SEED"


class ProcessingPipelineTarget(StrEnum):
    """Downstream extraction pipeline assigned deterministically at Stage W1."""

    STAGE_W4_PDF_LAYOUT_AND_TRIAGE = "STAGE_W4_PDF_LAYOUT_AND_TRIAGE"
    STAGE_W5_STATUTORY_CERT_WITH_SAFETY_COUNTERSIGN = "STAGE_W5_STATUTORY_CERT_WITH_SAFETY_COUNTERSIGN"
    STAGE_W2_OPENXML_TEMPLATE_FASTPATH_ZERO_OCR = "STAGE_W2_OPENXML_TEMPLATE_FASTPATH_ZERO_OCR"
    STAGE_W6_NORMATIVE_SEED_SAFETY_RATIFICATION = "STAGE_W6_NORMATIVE_SEED_SAFETY_RATIFICATION"


class DiscoveryStabilityState(StrEnum):
    """Door-D3 Rs. 0 staging state prior to Steward admission."""

    IGNORED_OS_OR_TEMP_LOCK = "IGNORED_OS_OR_TEMP_LOCK"
    COOLING_DOWN_ACTIVE_EDIT = "COOLING_DOWN_ACTIVE_EDIT"
    FLAGGED_DRAFT_UNCHECKED = "FLAGGED_DRAFT_UNCHECKED"
    READY_FOR_STEWARD_ADMIT = "READY_FOR_STEWARD_ADMIT"
    ADMITTED_TO_STAGE_W1 = "ADMITTED_TO_STAGE_W1"
    DISMISSED_BY_STEWARD = "DISMISSED_BY_STEWARD"


@dataclass(frozen=True, slots=True)
class DiscoveredRemoteFileMetadata:
    """Metadata-only remote entry observed by a Door-D3 discovery connector."""

    connector_id: str
    remote_item_id: str
    remote_version_fingerprint: str
    relative_folder_path: str
    original_filename: str
    declared_byte_size: int
    remote_last_modified_utc: datetime
    connector_default_class: SupplyArtifactClass = SupplyArtifactClass.CATALOG_OR_IOM_PDF


@dataclass(frozen=True, slots=True)
class ArtifactRoutingDecision:
    """Resolved pipeline route, upload permission set, and OCR cost flag."""

    artifact_class: SupplyArtifactClass
    pipeline_target: ProcessingPipelineTarget
    allowed_upload_permissions: frozenset[SystemPermission]
    requires_safety_approver_countersign: bool
    invokes_paid_layout_ocr: bool


_ROUTING_TABLE: dict[SupplyArtifactClass, ArtifactRoutingDecision] = {
    SupplyArtifactClass.CATALOG_OR_IOM_PDF: ArtifactRoutingDecision(
        artifact_class=SupplyArtifactClass.CATALOG_OR_IOM_PDF,
        pipeline_target=ProcessingPipelineTarget.STAGE_W4_PDF_LAYOUT_AND_TRIAGE,
        allowed_upload_permissions=frozenset({SystemPermission.UPLOAD_SUPPLY_SOURCE}),
        requires_safety_approver_countersign=False,
        invokes_paid_layout_ocr=True,
    ),
    SupplyArtifactClass.QA_STATUTORY_CERT_PDF: ArtifactRoutingDecision(
        artifact_class=SupplyArtifactClass.QA_STATUTORY_CERT_PDF,
        pipeline_target=ProcessingPipelineTarget.STAGE_W5_STATUTORY_CERT_WITH_SAFETY_COUNTERSIGN,
        allowed_upload_permissions=frozenset(
            {
                SystemPermission.UPLOAD_SUPPLY_SOURCE,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
            }
        ),
        requires_safety_approver_countersign=True,
        invokes_paid_layout_ocr=True,
    ),
    SupplyArtifactClass.CORPORATE_OUTPUT_TEMPLATE: ArtifactRoutingDecision(
        artifact_class=SupplyArtifactClass.CORPORATE_OUTPUT_TEMPLATE,
        pipeline_target=ProcessingPipelineTarget.STAGE_W2_OPENXML_TEMPLATE_FASTPATH_ZERO_OCR,
        allowed_upload_permissions=frozenset({SystemPermission.UPLOAD_SUPPLY_SOURCE}),
        requires_safety_approver_countersign=False,
        invokes_paid_layout_ocr=False,
    ),
    SupplyArtifactClass.NORMATIVE_STANDARD_SEED: ArtifactRoutingDecision(
        artifact_class=SupplyArtifactClass.NORMATIVE_STANDARD_SEED,
        pipeline_target=ProcessingPipelineTarget.STAGE_W6_NORMATIVE_SEED_SAFETY_RATIFICATION,
        allowed_upload_permissions=frozenset(
            {
                SystemPermission.UPLOAD_SUPPLY_SOURCE,
                SystemPermission.RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE,
            }
        ),
        requires_safety_approver_countersign=True,
        invokes_paid_layout_ocr=False,
    ),
}


def is_ignored_os_or_temp_filename(filename: str, byte_size: int = 1) -> bool:
    """Returns True when a dropped file is OS metadata, an Office `~$` lock file, or empty."""
    cleaned = filename.strip().replace("\\", "/").split("/")[-1].lower()
    if not cleaned or byte_size <= 0:
        return True
    if cleaned in OS_NOISE_EXACT_NAMES:
        return True
    if cleaned.startswith(OS_NOISE_PREFIXES) or cleaned.endswith(OS_NOISE_SUFFIXES):
        return True
    return False


def infer_supply_artifact_class(
    relative_path: str,
    explicit_class_hint: SupplyArtifactClass | None = None,
    *,
    cert_path_tokens: tuple[str, ...] | None = None,
) -> SupplyArtifactClass:
    """Deterministically classifies incoming Supply-Side files into one of the 4 routing classes."""
    if explicit_class_hint is not None:
        return explicit_class_hint

    norm_path = relative_path.strip().replace("\\", "/")
    low_path = norm_path.lower()
    suffix = PurePosixPath(norm_path).suffix.lower()
    active_cert_tokens = cert_path_tokens if cert_path_tokens is not None else DEFAULT_STATUTORY_CERT_PATH_TOKENS

    if "04_output_templates" in low_path or "/templates/" in low_path or suffix in (".docx", ".xlsx", ".html"):
        return SupplyArtifactClass.CORPORATE_OUTPUT_TEMPLATE
    if suffix == ".json" and ("normative" in low_path or "seed" in low_path):
        return SupplyArtifactClass.NORMATIVE_STANDARD_SEED
    if any(tok.lower() in low_path for tok in active_cert_tokens):
        return SupplyArtifactClass.QA_STATUTORY_CERT_PDF
    return SupplyArtifactClass.CATALOG_OR_IOM_PDF


def resolve_artifact_pipeline_route(artifact_class: SupplyArtifactClass) -> ArtifactRoutingDecision:
    """Maps `SupplyArtifactClass` to its pipeline target, RBAC upload gate, and OCR cost profile."""
    return _ROUTING_TABLE[artifact_class]


def can_principal_upload_artifact_class(
    principal: AuthenticatedPrincipal,
    artifact_class: SupplyArtifactClass,
) -> bool:
    """Checks non-linear RBAC permissions for the resolved `SupplyArtifactClass` (`Q-SS-12` x `Q-S1P-16`)."""
    route = resolve_artifact_pipeline_route(artifact_class)
    return bool(principal.effective_permissions & route.allowed_upload_permissions)


def infer_mime_type_from_path(relative_path: str) -> str:
    """Returns canonical MIME type string from file extension."""
    suffix = PurePosixPath(relative_path.strip().replace("\\", "/")).suffix.lower()
    mime_by_ext: dict[str, str] = {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".html": "text/html",
        ".json": "application/json",
    }
    return mime_by_ext.get(suffix, "application/octet-stream")


def verify_artifact_magic_header_bytes(
    artifact_class: SupplyArtifactClass,
    relative_path: str,
    head_bytes: bytes,
) -> tuple[bool, str]:
    """Server-side Stage W1/W2 magic-header guard blocking spoofed files renamed to `.pdf` / `.docx`."""
    if not head_bytes:
        return False, "EMPTY_PAYLOAD_BYTES"

    suffix = PurePosixPath(relative_path.strip().replace("\\", "/")).suffix.lower()
    if suffix == ".pdf" or artifact_class in (
        SupplyArtifactClass.CATALOG_OR_IOM_PDF,
        SupplyArtifactClass.QA_STATUTORY_CERT_PDF,
    ) and suffix not in (".xlsx", ".docx", ".json", ".html"):
        if b"%PDF-" not in head_bytes[:1024]:
            return False, "INVALID_PDF_MAGIC_HEADER"
        return True, "PDF_HEADER_OK"

    if suffix in (".docx", ".xlsx"):
        if not head_bytes.startswith(b"PK\x03\x04"):
            return False, "INVALID_OPENXML_ZIP_MAGIC_HEADER"
        return True, "OPENXML_ZIP_HEADER_OK"

    if suffix == ".json" or artifact_class is SupplyArtifactClass.NORMATIVE_STANDARD_SEED:
        stripped = head_bytes.lstrip()
        if not stripped or stripped[:1] not in (b"{", b"["):
            return False, "INVALID_JSON_MAGIC_HEADER"
        return True, "JSON_HEADER_OK"

    if suffix == ".html":
        stripped = head_bytes.lstrip().lower()
        if not (stripped.startswith(b"<") or b"<html" in stripped[:512]):
            return False, "INVALID_HTML_MAGIC_HEADER"
        return True, "HTML_HEADER_OK"

    return False, "UNSUPPORTED_SUPPLY_EXTENSION"


def classify_external_discovery_entry(
    meta: DiscoveredRemoteFileMetadata,
    *,
    observed_at_utc: datetime,
    quiet_window_seconds: int = QUIET_WINDOW_SECONDS,
    cert_path_tokens: tuple[str, ...] | None = None,
) -> tuple[DiscoveryStabilityState, SupplyArtifactClass]:
    """Rs. 0 Door-D3 sieve: filters OS noise / unsupported extensions, enforces 120s debounce, flags WIP drafts."""
    suffix = PurePosixPath(meta.original_filename.strip()).suffix.lower()
    if (
        meta.declared_byte_size > MAX_SUPPLY_SOURCE_BYTES
        or is_ignored_os_or_temp_filename(meta.original_filename, meta.declared_byte_size)
        or suffix not in ALLOWED_SUPPLY_EXTENSIONS
    ):
        return (DiscoveryStabilityState.IGNORED_OS_OR_TEMP_LOCK, meta.connector_default_class)

    hint = (
        None
        if meta.connector_default_class is SupplyArtifactClass.CATALOG_OR_IOM_PDF
        else meta.connector_default_class
    )
    art_class = infer_supply_artifact_class(
        f"{meta.relative_folder_path}/{meta.original_filename}",
        explicit_class_hint=hint,
        cert_path_tokens=cert_path_tokens,
    )

    age = observed_at_utc - meta.remote_last_modified_utc
    if age < timedelta(seconds=quiet_window_seconds):
        return (DiscoveryStabilityState.COOLING_DOWN_ACTIVE_EDIT, art_class)

    combined_path = f"{meta.relative_folder_path}/{meta.original_filename}"
    if WIP_DRAFT_PATH_RE.search(combined_path):
        return (DiscoveryStabilityState.FLAGGED_DRAFT_UNCHECKED, art_class)

    return (DiscoveryStabilityState.READY_FOR_STEWARD_ADMIT, art_class)
