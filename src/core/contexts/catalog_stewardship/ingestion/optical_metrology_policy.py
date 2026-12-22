"""Compatibility re-export shim (`Q-DS-02 § 4.1`, `ScaffoldingLease`, `retire_by_epoch="epoch_0018"`).

Downward-promoted to `src.core.shared_kernel.optical_metrology_policy` by `Q-DS-02` / `Q-DS-46`.
Preserves exact Python `is` object identity for Supply ingestion callers (`0` wildcard imports, `0` defaults).
"""

from __future__ import annotations

from src.core.shared_kernel.optical_metrology_policy import (
    OpticalMetrologyPolicyProfile as OpticalMetrologyPolicyProfile,
    SupplyOpticalPolicyProfile as SupplyOpticalPolicyProfile,
    bind_default_optical_policy as bind_default_optical_policy,
    compute_optical_policy_sha256 as compute_optical_policy_sha256,
    get_bound_optical_policy as get_bound_optical_policy,
    parse_optical_policy_from_dict as parse_optical_policy_from_dict,
    reset_default_optical_policy as reset_default_optical_policy,
)

__all__ = [
    "OpticalMetrologyPolicyProfile",
    "SupplyOpticalPolicyProfile",
    "bind_default_optical_policy",
    "compute_optical_policy_sha256",
    "get_bound_optical_policy",
    "parse_optical_policy_from_dict",
    "reset_default_optical_policy",
]
