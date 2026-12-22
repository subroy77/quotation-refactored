"""Supply-side (catalog) frozen contracts of the Ring 0 kernel layer.

Imported by catalog stewardship code. Modules here may import the kernel root
(`src.core.shared_kernel.*`) but never `src.core.shared_kernel.demand`.
The kernel root never imports this package. Same purity rules as the root: stdlib only.
"""

from __future__ import annotations

from src.core.shared_kernel.supply import (
    cegar_safety_guards,
    supply_advisory_contracts,
    supply_assembly_kernel_contracts,
    supply_auth_stepup_wire_contracts,
    supply_behavioral_double_contracts,
    supply_cloud_runtime_and_ci_contracts,
    supply_connector_and_repo_hygiene_contracts,
    supply_cover_noise_contracts,
    supply_crucible_and_epoch_seal_contracts,
    supply_distillation_contracts,
    supply_finops_and_metrology_contracts,
    supply_genome_contracts,
    supply_glassbox_ux_contracts,
    supply_guild_contracts,
    supply_join_contracts,
    supply_lexicon_contracts,
    supply_linker_diagnostic_contracts,
    supply_migration_commutativity_contracts,
    supply_ops_control_and_pava_contracts,
    supply_overlay_and_studio_contracts,
    supply_port_detox_contracts,
    supply_seam_plan_critique_contracts,
    supply_spa_purity_and_occ_contracts,
    supply_sql_closure_contracts,
    supply_swappable_port_and_naming_contracts,
    supply_track_c1_intake_and_safety_contracts,
    supply_triage_contracts,
    supply_variability_contracts,
    supply_vertical_pack_contracts,
    supply_wire_openapi_contracts,
)

__all__: tuple[str, ...] = (
    "cegar_safety_guards",
    "supply_advisory_contracts",
    "supply_assembly_kernel_contracts",
    "supply_auth_stepup_wire_contracts",
    "supply_behavioral_double_contracts",
    "supply_cloud_runtime_and_ci_contracts",
    "supply_connector_and_repo_hygiene_contracts",
    "supply_cover_noise_contracts",
    "supply_crucible_and_epoch_seal_contracts",
    "supply_distillation_contracts",
    "supply_finops_and_metrology_contracts",
    "supply_genome_contracts",
    "supply_glassbox_ux_contracts",
    "supply_guild_contracts",
    "supply_join_contracts",
    "supply_lexicon_contracts",
    "supply_linker_diagnostic_contracts",
    "supply_migration_commutativity_contracts",
    "supply_ops_control_and_pava_contracts",
    "supply_overlay_and_studio_contracts",
    "supply_port_detox_contracts",
    "supply_seam_plan_critique_contracts",
    "supply_spa_purity_and_occ_contracts",
    "supply_sql_closure_contracts",
    "supply_swappable_port_and_naming_contracts",
    "supply_track_c1_intake_and_safety_contracts",
    "supply_triage_contracts",
    "supply_variability_contracts",
    "supply_vertical_pack_contracts",
    "supply_wire_openapi_contracts",
)
