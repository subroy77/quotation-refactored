"""Guardrail Notary Sidecar package (pure system WORKBENCH_GOVERNANCE Ed25519 boundary; LM-21 retired)."""

from sidecars.guardrail_notary.ed25519_notary_sidecar import (
    CLOUD_ENV_MARKERS,
    NON_CLOUD_APP_ENVS,
    REQUIRED_PROPOSAL_ISSUANCE_AUTHORITY,
    Ed25519GuardrailNotarySidecar,
    GuardrailNotaryRejectError,
    canonical_approval_grant_bytes,
    is_cloud_environment,
    load_chiral_notary_signing_key,
)

__all__ = [
    "CLOUD_ENV_MARKERS",
    "NON_CLOUD_APP_ENVS",
    "REQUIRED_PROPOSAL_ISSUANCE_AUTHORITY",
    "Ed25519GuardrailNotarySidecar",
    "GuardrailNotaryRejectError",
    "canonical_approval_grant_bytes",
    "is_cloud_environment",
    "load_chiral_notary_signing_key",
]
