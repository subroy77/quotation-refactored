using './container-apps.bicep'

// Production Parameter Profile (`Q-SS-35` / `Q-SS-37` / `BUG-02` / `SEC-07` / `AP-19`)
// Pins PostgreSQL 16 Flexible Server to `Standard_B2s_v2` (2 vCores, 4 GiB RAM, AVX-512 SIMD)
// inside `VnetDelegatedPrivate` (/27 ACA Consumption Workload Profile + /28 PG16 subnet + Private DNS Zone)
// so partitioned `pgvector 0.8` `vector(1536)` HNSW graphs stay resident in `shared_buffers` within <= Rs. 50,000/mo.
// Fail-closed 1-arg `readEnvironmentVariable(...)` enforces distinct required credentials & chiral Ed25519 seeds
// with zero hardcoded fallback secrets or tenant names.
param envName = readEnvironmentVariable('AZURE_ENV_NAME')
param postgresAdminPassword = readEnvironmentVariable('POSTGRES_ADMIN_PASSWORD')
param postgresRuntimePassword = readEnvironmentVariable('POSTGRES_RUNTIME_PASSWORD')
param postgresCanaryRuntimePassword = readEnvironmentVariable('POSTGRES_CANARY_RUNTIME_PASSWORD')
param notaryEd25519SeedHex = readEnvironmentVariable('NOTARY_ED25519_SEED_HEX')
param canaryNotaryEd25519SeedHex = readEnvironmentVariable('CANARY_NOTARY_ED25519_SEED_HEX')
// The gateway refuses to start without these two (`validate_required_cloud_workload_env`), so the
// deployment fails here when they are unset instead of producing a container that cannot boot.
param entraClientId = readEnvironmentVariable('ENTRA_CLIENT_ID')
param allowedSpaCorsOrigin = readEnvironmentVariable('ALLOWED_SPA_CORS_ORIGIN')
param postgresSkuName = 'Standard_B2s_v2'
param postgresNetworkMode = 'VnetDelegatedPrivate'
param allowAzureServicesPgFirewall = false
param deployRoleAssignments = true
param enableIngestionKedaScaler = true
param enableCompilerKedaScaler = true
param enableDemandRfqKedaScaler = true
