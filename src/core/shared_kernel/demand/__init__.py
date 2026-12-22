"""Demand-side (quotation) frozen contracts of the Ring 0 kernel layer.

Imported by quotation code. Modules here may import the kernel root
(`src.core.shared_kernel.*`) but never `src.core.shared_kernel.supply`.
The kernel root never imports this package. Same purity rules as the root: stdlib only.
"""

from __future__ import annotations

from src.core.shared_kernel.demand import (
    demand_autonomy_governance_contracts,
    demand_canary_cutover_contracts,
    demand_copilot_enums,
    demand_finops_contracts,
    demand_finops_parity_contracts,
    demand_glassbox_models,
    demand_metrology_contracts,
    demand_model_slot_parity,
    demand_naming_and_poset_contracts,
    demand_occ_contracts,
    demand_pg_pool_budget,
    demand_shard_milestone_contracts,
    demand_sql_closure_contracts,
    demand_supply_seam_receipts,
    demand_uat_airlock_contracts,
    demand_uat_gate_contracts,
)

__all__: tuple[str, ...] = (
    "demand_autonomy_governance_contracts",
    "demand_canary_cutover_contracts",
    "demand_copilot_enums",
    "demand_finops_contracts",
    "demand_finops_parity_contracts",
    "demand_glassbox_models",
    "demand_metrology_contracts",
    "demand_model_slot_parity",
    "demand_naming_and_poset_contracts",
    "demand_occ_contracts",
    "demand_pg_pool_budget",
    "demand_shard_milestone_contracts",
    "demand_sql_closure_contracts",
    "demand_supply_seam_receipts",
    "demand_uat_airlock_contracts",
    "demand_uat_gate_contracts",
)
