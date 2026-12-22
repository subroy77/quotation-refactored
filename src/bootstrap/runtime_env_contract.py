"""Declarative Bootstrap Runtime Environment Contract (`src/bootstrap/runtime_env_contract.py`).

Partitions every environment variable read by the composition root (`src/bootstrap/container.py`
and its sibling modules `shared_wiring.py`, `worker_runtimes.py`, `canary_jobs.py`) into disjoint
categories so:
1. Phase 3A CI verifies exhaustiveness (`AllReads(container.py) ⊆ ClassifiedKeys`) and
   IaC closure (`RequiredCloud(workload) ⊆ DeclaredEnv(container-apps.bicep[workload])`).
2. Cloud workloads fail fast at startup if any required environment variable is absent,
   rather than silently degrading required adapters to `None`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment


@dataclass(frozen=True, slots=True)
class CloudWorkloadEnvContract:
    """Immutable declarative partition of runtime environment keys owned by the composition root."""

    required_cloud_by_workload: Mapping[str, frozenset[str]]
    conditional_cloud_keys: frozenset[str]
    optional_cloud_keys: frozenset[str]
    fallback_aliases: Mapping[str, str]
    local_dev_only_keys: frozenset[str]

    def all_required_cloud_keys(self) -> frozenset[str]:
        combined: set[str] = set()
        for keys in self.required_cloud_by_workload.values():
            combined.update(keys)
        return frozenset(combined)

    def all_classified_keys(self) -> frozenset[str]:
        return (
            self.all_required_cloud_keys()
            | self.conditional_cloud_keys
            | self.optional_cloud_keys
            | frozenset(self.fallback_aliases.keys())
            | self.local_dev_only_keys
        )


CLOUD_WORKLOAD_ENV_CONTRACT: CloudWorkloadEnvContract = CloudWorkloadEnvContract(
    required_cloud_by_workload=MappingProxyType(
        {
            "workbenchGateway": frozenset(
                {
                    "ALLOWED_SPA_CORS_ORIGIN",
                    "APP_ENV",
                    "AZURE_CLIENT_ID",
                    "AZURE_DOC_INTELLIGENCE_ENDPOINT",
                    "AZURE_FOUNDRY_DEMAND_ENDPOINT",
                    "AZURE_STORAGE_INTERNAL_ENDPOINT",
                    "AZURE_STORAGE_PUBLIC_SAS_ENDPOINT",
                    "DATABASE_POOL_DSN",
                    "ENTRA_CLIENT_ID",
                    "ENTRA_TENANT_ID",
                    "NOTARY_ED25519_SEED_HEX",
                }
            ),
            "demandRfqJob": frozenset(
                {
                    "APP_ENV",
                    "AZURE_CLIENT_ID",
                    "AZURE_DOC_INTELLIGENCE_ENDPOINT",
                    "AZURE_FOUNDRY_DEMAND_ENDPOINT",
                    "AZURE_STORAGE_INTERNAL_ENDPOINT",
                    "DATABASE_POOL_DSN",
                    "NOTARY_ED25519_SEED_HEX",
                }
            ),
            "supplyIngestionJob": frozenset(
                {
                    "APP_ENV",
                    "AZURE_CLIENT_ID",
                    "AZURE_DOC_INTELLIGENCE_ENDPOINT",
                    "AZURE_FOUNDRY_SUPPLY_ENDPOINT",
                    "AZURE_STORAGE_INTERNAL_ENDPOINT",
                    "DATABASE_POOL_DSN",
                    "NOTARY_ED25519_SEED_HEX",
                }
            ),
            "supplyCompilerJob": frozenset(
                {
                    "APP_ENV",
                    "AZURE_CLIENT_ID",
                    "AZURE_FOUNDRY_SUPPLY_ENDPOINT",
                    "AZURE_STORAGE_INTERNAL_ENDPOINT",
                    "DATABASE_POOL_DSN",
                    "NOTARY_ED25519_SEED_HEX",
                }
            ),
            "canaryEvalJob": frozenset(
                {
                    "APP_ENV",
                    "AZURE_CLIENT_ID",
                    "AZURE_FOUNDRY_SUPPLY_ENDPOINT",
                    "AZURE_STORAGE_INTERNAL_ENDPOINT",
                    "DATABASE_POOL_DSN",
                    "NOTARY_ED25519_SEED_HEX",
                }
            ),
        }
    ),
    conditional_cloud_keys=frozenset(
        {
            "AZURE_DOC_INTELLIGENCE_KEY",
            "AZURE_STORAGE_CACHE_SAS_URL",
            "AZURE_STORAGE_DEMAND_OFFERS_SAS_URL",
            "AZURE_STORAGE_DEMAND_QUARANTINE_SAS_URL",
            "AZURE_STORAGE_DEMAND_SANITIZED_SAS_URL",
            "AZURE_STORAGE_DEV55_READONLY_SAS_URL",
            "AZURE_STORAGE_DEV55_READWRITE_SAS_URL",
            "AZURE_STORAGE_HOLDOUT_READONLY_SAS_URL",
            "AZURE_STORAGE_QUARANTINE_SAS_URL",
            "AZURE_STORAGE_SANITIZED_SAS_URL",
            "AZURE_STORAGE_TEMPLATES_READONLY_SAS_URL",
            "AZURE_STORAGE_TEMPLATES_SAS_URL",
        }
    ),
    optional_cloud_keys=frozenset(
        {
            "APPLICATIONINSIGHTS_CONNECTION_STRING",
            "AUTH_MODE",
            "AZURE_CANARY_JOB_RESOURCE_ID",
            "AZURE_COMPILER_JOB_RESOURCE_ID",
            "AZURE_DEMAND_RFQ_JOB_RESOURCE_ID",
            "AZURE_ENV_NAME",
            "AZURE_FOUNDRY_EMBEDDING_DEPLOYMENT",
            "AZURE_FOUNDRY_TRIAGE_DEPLOYMENT",
            "AZURE_INGESTION_JOB_RESOURCE_ID",
            "AZURE_RESOURCE_GROUP",
            "AZURE_SUBSCRIPTION_ID",
            "BUILD_GIT_SHA",
            "CANARY_CANDIDATE_BUILD_ID",
            "CANARY_MODE",
            "CANARY_TARGET_TENANT_ID",
            "CANARY_TENANT_ID",
            "CANARY_WORKER_MODE",
            "CARTRIDGE_SLUG",
            "COMPILER_TARGET_TENANT_ID",
            "DEMAND_WORKER_TARGET_TENANT_ID",
            "INGESTION_TARGET_TENANT_ID",
            "SUPPLY_ENQUEUE_RENORMALIZE_BELOW_REV",
            "SUPPLY_W4_BATCH_CAP_MICRO_INR",
            "TRACE_XRAY_ALLOWED_OIDS",
        }
    ),
    fallback_aliases=MappingProxyType(
        {
            "AZURE_FOUNDRY_ENDPOINT": "AZURE_FOUNDRY_DEMAND_ENDPOINT",
            "AZURE_FOUNDRY_TRIAGE_ENDPOINT": "AZURE_FOUNDRY_SUPPLY_ENDPOINT",
            "CANARY_NOTARY_ED25519_SEED_HEX": "NOTARY_ED25519_SEED_HEX",
        }
    ),
    local_dev_only_keys=frozenset(
        {
            "AZURE_ARM_BEARER_TOKEN",
            "AZURE_DI_KEY",
            "AZURE_FOUNDRY_DEMAND_API_KEY",
            "AZURE_FOUNDRY_TRIAGE_API_KEY",
            "AZURE_STORAGE_CONNECTION_STRING",
            "SHAREPOINT_GRAPH_BEARER_TOKEN",
            "SUPPLY_PDF_EXTRACTOR_BACKEND",
        }
    ),
)


def validate_required_cloud_workload_env(
    workload: str,
    env_map: Mapping[str, str],
    *,
    app_env: str | None = None,
) -> tuple[str, ...]:
    """Fail-fast guard asserting every required cloud env key for `workload` is set in cloud runtime."""
    if workload not in CLOUD_WORKLOAD_ENV_CONTRACT.required_cloud_by_workload:
        raise ValueError(f"UNKNOWN_CLOUD_WORKLOAD_CONTRACT:{workload!r}")
    if not evaluate_is_cloud_environment(env_map, app_env_override=app_env):
        return ()
    required = CLOUD_WORKLOAD_ENV_CONTRACT.required_cloud_by_workload[workload]
    missing = tuple(sorted(k for k in required if not str(env_map.get(k, "")).strip()))
    if missing:
        raise RuntimeError(
            f"FATAL_CLOUD_CONFIG_MISSING: workload={workload} missing required env vars: {', '.join(missing)}"
        )
    return ()


__all__: tuple[str, ...] = (
    "CLOUD_WORKLOAD_ENV_CONTRACT",
    "CloudWorkloadEnvContract",
    "validate_required_cloud_workload_env",
)
