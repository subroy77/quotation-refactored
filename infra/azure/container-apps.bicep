// =============================================================================
// PUNE TECHTROL QUOTATION ENGINE — HARDENED AZURE PARITY TOPOLOGY (CA-00.3)
// =============================================================================
// Governing Specs:
//   - Platform-Stage1-to-Stage2-Parity-Plan.md (<= Rs. 50,000/mo Cloud Ceiling)
//   - ClusterA-Domain-Compilation-Engineering-Plan.md (§ 5.1: ~Rs. 9,500–16,500/mo)
//   - Q-S1P-01 (ACA Event-Driven Jobs, replicaRetryLimit=0, minExecutions=0)
//   - Q-S1P-05 & Q-S1P-19 (StorageV2 Version-Level WORM, 6 Private Containers, 0 Shared Key)
//   - Q-S1P-21 (Azure AI Document Intelligence Standard S0, Zero Local Keys)
//   - Q-S1P-22 (PostgreSQL 16 Standard_B* Burstable connects over :5432 via psycopg_pool; GeneralPurpose/MemoryOptimized SKUs enable built-in PgBouncer on :6432)
//   - Wall 5 Blind-Holdout Airlock (Q-SS-13 Fence 1) & CLASH-08 (5 Managed Identities; 0 Supply/Demand RBAC on eval-blind-holdout-vault!)

@description('Azure deployment region (e.g., centralindia or southindia)')
param location string = resourceGroup().location

@description('Environment prefix (lowercase alphanumeric + hyphens)')
@minLength(3)
@maxLength(20)
param envName string = 'quotation-engine-v1'

@secure()
@minLength(32)
@description('PostgreSQL 16 administrator password (confined exclusively to schemaMigratorJob on :5432)')
param postgresAdminPassword string

@secure()
@minLength(32)
@description('PostgreSQL 16 required least-privilege runtime pool password for quotation_app_runtime (SEC-04 / AP-19 — distinct credential, zero admin fallback)')
param postgresRuntimePassword string

@secure()
@minLength(32)
@description('PostgreSQL 16 required chiral verifier pool password for quotation_canary_verifier (CE-001 / AP-19 — distinct credential, zero admin fallback)')
param postgresCanaryRuntimePassword string

@secure()
@minLength(64)
@maxLength(64)
@description('64-hex-char Ed25519 governance notary seed stored in Key Vault (Q-S1P-05 / Q-S1P-16)')
param notaryEd25519SeedHex string

@secure()
@minLength(64)
@maxLength(64)
@description('Distinct required 64-hex-char Ed25519 chiral verifier seed stored exclusively in keyVaultCanaryHoldout (CE-001 / PRIN-5.3 / AP-19)')
param canaryNotaryEd25519SeedHex string

@description('Initial or digest-pinned OCI image URI (defaults to public placeholder for AZ-1 bootstrap before first ACR push)')
param containerImage string = 'mcr.microsoft.com/azuredocs/containerapps-helloworld:latest'

@description('Git commit SHA stamped onto running ACA workloads')
param buildGitSha string = 'az1-bootstrap'

@description('Minimum replicas for workbench-gateway (0 for scale-to-zero idle; 1 during active sprint)')
@minValue(0)
@maxValue(2)
param gatewayMinReplicas int = 0

@description('Legacy umbrella KEDA flag (superseded by independent enableIngestionKedaScaler / enableCompilerKedaScaler)')
param enableKedaQueueScalers bool = false

@description('Enable PostgreSQL KEDA scaler on supply-ingestion-job (safe in CA-03+ once 002 platform_fenced_jobs exists)')
param enableIngestionKedaScaler bool = enableKedaQueueScalers

@description('Enable PostgreSQL KEDA scaler on supply-compiler-job (stays false until CA-07/CA-09 creates 005 supply_transactional_outbox)')
param enableCompilerKedaScaler bool = false

@description('Toggle KEDA Postgres scaler specifically on the Demand RFQ Job.')
param enableDemandRfqKedaScaler bool = enableKedaQueueScalers

@description('WORM retention days for demand-issued-worm-offers (2555 days = 7 years).')
param demandOffersWormRetentionDays int = 2555

@description('Run database schema migrations via dedicated deploy-time ACA job (`schemaMigratorJob`) instead of cold-wake `workbenchGateway` `initContainers` (`mu M6-FS3 #1`)')
param enableDeployTimeMigratorJob bool = true

@description('Microsoft Entra ID Tenant ID for v2.0 RS256 OIDC verification (Q-S1P-16)')
param entraTenantId string = subscription().tenantId

@description('Microsoft Entra ID Application (Client) ID for SPA/CLI RBAC verification')
param entraClientId string = ''

@description('Allowed SPA CORS origin for browser Lane H1-B User Delegation SAS PUTs (empty disables wildcard CORS)')
param allowedSpaCorsOrigin string = ''

@description('Azure AI Foundry Demand Live (`foundry-southindia.bicep` `demandLiveFoundryEndpoint` output) endpoint URL for `workbenchGateway` and `demandRfqJob`')
param azureFoundryDemandEndpoint string = 'https://${envName}-foundry-demand-live.cognitiveservices.azure.com/'

@description('Azure AI Foundry Supply-Batch 25% Quota endpoint (southindia; matches foundry-southindia.bicep supplyBatchFoundryEndpoint) for supplyIngestionJob, supplyCompilerJob, and canaryEvalJob')
param azureFoundrySupplyEndpoint string = 'https://${envName}-foundry-supply-batch.cognitiveservices.azure.com/'

@description('Optional single-tenant UUID filter for canaryEvalJob (empty enables PG16 active/queued multi-tenant discovery; zero Tenant-1 hardcoding)')
param canaryTargetTenantId string = ''

@description('Optional operator Entra User Object ID for zero-friction AZ-2 eval-vault seeding & Key Vault inspection (0 Supply worker holdout leak)')
param operatorPrincipalId string = ''

@description('Optional operator alert email for Microsoft.Consumption hard Rupee budget alerts (50% / 80% / 100% of monthlyBudgetInr)')
param budgetAlertEmail string = ''

@description('Monthly Resource-Group FinOps Alert Cap in INR (matches <= Rs. 50,000/mo Wall-4 mission ceiling)')
param monthlyBudgetInr int = 50000

@description('Budget start date in YYYY-MM-01T00:00:00Z format (required when budgetAlertEmail is set)')
param budgetStartDateUtc string = '2026-11-01T00:00:00Z'

@description('Dual-Mode RBAC Switch (RULE-08): true = Pure Azure RBAC Zero-Trust Mode (0 SAS tokens, 0 Shared Keys, 0 Local API Keys — active default); false = Legacy Contributor fallback')
param deployRoleAssignments bool = true

@description('Key Vault RBAC toggle: false = Dual-Vault AccessPolicies (required when UAA carries ABAC GuidNotEquals condition, because Key Vault enableRbacAuthorization checks unconstrained roleAssignments/write); true = Key Vault RBAC when deployed by unconstrained Owner')
param enableKeyVaultRbac bool = false

@description('UTC base timestamp used strictly when deployRoleAssignments == false to mint short-lived 7-day container SAS tokens (dateTimeAdd +P7D)')
param sasBaseUtc string = utcNow('u')

@description('Optional CIDR allowlist for workbenchGateway external HTTPS ingress (e.g., ["203.0.113.10/32"]; empty array = open to any Entra-authenticated @punetechtrol.com Outlook user)')
param allowedIngressCidrs array = []

@description('Fail-closed comma-separated Entra Object IDs (UUIDs) allowed to inspect Workflow Trace X-Ray diagnostics alongside PLATFORM_DIAGNOSTICS_DEV role; empty disables Trace X-Ray for all callers')
param traceXrayAllowedOids string = ''

@description('PostgreSQL 16 SKU tier (defaults to 4 GiB Standard_B2s_v2 with AVX-512 SIMD for pgvector 0.8 vector(1536) HNSW residency per Q-SS-35 / BUG-02; Standard_B2s 4 GiB retained as universal Indian regional fallback)')
@allowed([
  'Standard_B1ms'
  'Standard_B2s'
  'Standard_B2s_v2'
  'Standard_B2ms'
  'Standard_D2ds_v4'
])
param postgresSkuName string = 'Standard_B2s_v2'

@description('HNSW 4 GiB target SKU used by container-apps.prod.bicepparam for pgvector 0.8 vector(1536) residency')
param recommendedHnswProductionPgSku string = 'Standard_B2s_v2'

@description('SEC-07 Dual-Mode PostgreSQL 16 network isolation: VnetDelegatedPrivate (/27 ACA Consumption Workload Profile + /28 PG16 delegated subnet + Private DNS Zone at ~Rs. 45/mo, publicNetworkAccess=Disabled) vs PublicParameterizedFirewall (brownfield CIDR allowlist with 0.0.0.0 off by default)')
@allowed([
  'VnetDelegatedPrivate'
  'PublicParameterizedFirewall'
])
param postgresNetworkMode string = 'VnetDelegatedPrivate'

@description('Legacy 0.0.0.0 Azure-services firewall escape hatch (strictly false by default per SEC-07; evaluated only when postgresNetworkMode == PublicParameterizedFirewall)')
param allowAzureServicesPgFirewall bool = false

@description('Explicit firewall rule objects [{name, startIpAddress, endIpAddress}] allowed when postgresNetworkMode == PublicParameterizedFirewall')
param allowedPostgresFirewallCidrs array = []

@description('Azure region for PostgreSQL 16 Flexible Server (defaults to resourceGroup().location; override to southindia/southeastasia when CSP regional capacity restricts centralindia)')
param postgresLocation string = location

@description('Azure region for Azure AI Document Intelligence S0 (defaults to location; override to centralindia when deploying VNet+ACA+PG16 in southindia where FormRecognizer S0 is unavailable)')
param docIntelligenceLocation string = location

var isPgBurstable = startsWith(postgresSkuName, 'Standard_B')
var pgComputeTier = isPgBurstable ? 'Burstable' : (startsWith(postgresSkuName, 'Standard_E') ? 'MemoryOptimized' : 'GeneralPurpose')
var isVnetPrivatePg = postgresNetworkMode == 'VnetDelegatedPrivate'
// AP-19 Connection Routing Clarity:
//   - Standard_B* Burstable SKUs do not support built-in PgBouncer on Azure Flexible Server; workloads connect over :5432
//     via bounded psycopg_pool (17 peak ACA pods = 58 runtime + 3 KEDA + 3 admin = 64 <= 78 connections).
//   - GeneralPurpose (Standard_D*) and MemoryOptimized (Standard_E*) SKUs enable built-in PgBouncer transaction mode on :6432.
var pgPoolPort = isPgBurstable ? '5432' : '6432'
var contributorSasExpiryUtc = dateTimeAdd(sasBaseUtc, 'P7D')
var pgBouncerDefaultPoolSize = postgresSkuName == 'Standard_B1ms' ? '10' : '20'

var uniqueSuffix = substring(uniqueString(resourceGroup().id, envName), 0, 6)
var pgLocationSuffix = postgresLocation == location ? uniqueSuffix : substring(uniqueString(resourceGroup().id, envName, postgresLocation), 0, 6)
var acrName = take('${replace(envName, '-', '')}acr${uniqueSuffix}', 50)
var storageAccountName = take('${replace(envName, '-', '')}st${uniqueSuffix}', 24)
var keyVaultName = take('${replace(envName, '-', '')}-kv-${uniqueSuffix}', 24)
var docIntelName = '${envName}-di-s0-${uniqueSuffix}'
var pgServerName = '${envName}-pg16-${pgLocationSuffix}'
var pgDatabaseName = 'quotation_engine'
var pgAdminLogin = 'quotation_admin'
var pgRuntimeLogin = 'quotation_app_runtime'
var pgCanaryVerifierLogin = 'quotation_canary_verifier'

// Built-in Azure RBAC Role Definition GUIDs (Subscription-Scoped)
var acrPullRoleGuid = '7f951dda-4ed3-4680-a7ca-43fe172d538d'
var storageBlobDataContributorGuid = 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
var storageBlobDataReaderGuid = '2a2b9908-6ea1-4ae2-8e65-a410df84e7d1'
var storageBlobDelegatorGuid = 'db58b8e5-c6ad-4a2a-8342-4190687cbf4a'
var cognitiveServicesUserGuid = 'a97b65f3-24c7-4388-baec-2e87135dc908'
var keyVaultSecretsUserGuid = '4633458b-17de-408a-b874-0445c86b69e6'
var keyVaultSecretsOfficerGuid = 'b86a8fe4-44ce-4948-aee5-eccb2c155cd7'

// =============================================================================
// 1. OBSERVABILITY (Log Analytics Hard-Capped <= 4.5 GB/mo = Rs. 0 Free Tier!)
// =============================================================================
resource logAnalytics 'Microsoft.OperationalInsights/workspaces@2022-10-01' = {
  name: '${envName}-logs'
  location: location
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: 30
    workspaceCapping: {
      dailyQuotaGb: json('0.15')
    }
  }
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: '${envName}-appinsights'
  location: location
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: logAnalytics.id
    SamplingPercentage: 25
    RetentionInDays: 30
  }
}

// Optional ARM-level Rupee Budget Guardrail (fires email at 50% actual, 80% actual & 100% forecasted)
resource rgMonthlyBudget 'Microsoft.Consumption/budgets@2023-11-01' = if (!empty(budgetAlertEmail)) {
  name: '${envName}-monthly-inr-cap'
  properties: {
    category: 'Cost'
    amount: monthlyBudgetInr
    timeGrain: 'Monthly'
    timePeriod: {
      startDate: budgetStartDateUtc
    }
    notifications: {
      actual50Pct: {
        enabled: true
        operator: 'GreaterThanOrEqualTo'
        threshold: 50
        thresholdType: 'Actual'
        contactEmails: [
          budgetAlertEmail
        ]
      }
      actual80Pct: {
        enabled: true
        operator: 'GreaterThanOrEqualTo'
        threshold: 80
        thresholdType: 'Actual'
        contactEmails: [
          budgetAlertEmail
        ]
      }
      forecast100Pct: {
        enabled: true
        operator: 'GreaterThanOrEqualTo'
        threshold: 100
        thresholdType: 'Forecasted'
        contactEmails: [
          budgetAlertEmail
        ]
      }
    }
  }
}

// =============================================================================
// 2. FIVE LEAST-PRIVILEGE USER-ASSIGNED MANAGED IDENTITIES ([Q-SS-CA-P4] / [CLASH-08] / [Q-DS-04])
// =============================================================================
// Hardware IAM Wall (Wall 5 Blind-Holdout Airlock (Q-SS-13 Fence 1) & SEC-05):
//   - idWorkbenchSupply, idSupplyIngestion, idCompiler & idDemandRfq receive ZERO permissions on eval-blind-holdout-vault!
//   - idCanaryHoldout receives exclusive Storage Blob Data Reader on eval-blind-holdout-vault!
// Least-Privilege Corporate Directory Discovery Architecture (FR-01 / PRIN-5.2 — Zero App-Only Graph Role):
//   - `idWorkbenchSupply` (`id-workbench-supply`, prod clientId `bec76929-759b-4076-b156-17353052384a`,
//     prod principalId `341fc313-f722-4a77-aa5e-0bc720f3f5df`) holds ZERO Microsoft Graph appRoleAssignments
//     (`0` `User.Read.All`, `0` `AppRoleAssignment.ReadWrite.All`, `0` `Directory.ReadWrite.All`).
//   - `/api/v1/ops/users/directory-search` executes strictly under the signed-in `FINOPS_ADMIN` user's
//     SPA PKCE delegated `User.ReadBasic.All` token (`oauth2PermissionScope = b340eb25-3456-403f-be2f-af7a0d370277`
//     alongside `User.Read` `e1fe6dd8-ba31-4d61-89e7-88639da4683d` on Microsoft Graph `00000003-0000-0000-c000-000000000000`)
//     passed in RAM via `X-Ms-Graph-Delegated-Token` (`0` client secrets, `0` Web Storage, `0` tenant-wide background blast radius).
resource idWorkbenchSupply 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${envName}-id-workbench-supply'
  location: location
}

resource idSupplyIngestion 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${envName}-id-supply-ingestion'
  location: location
}

resource idCompiler 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${envName}-id-compiler'
  location: location
}

resource idCanaryHoldout 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${envName}-id-canary-holdout'
  location: location
}

resource idDemandRfq 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${envName}-id-demand-rfq'
  location: location
}

// Dedicated 6th UAMI for deploy-time schemaMigratorJob (B2 / SEC-05):
// Isolates PG16 BYPASSRLS migration credentials (`database-direct-dsn-5432`) strictly away from
// `workbenchGateway` (`idWorkbenchSupply`) and all 4 runtime workers (ZERO Blob, Foundry, DI, or Holdout access!).
resource idMigrator 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${envName}-id-migrator'
  location: location
}

// =============================================================================
// 3. AZURE CONTAINER REGISTRY (Basic SKU; RBAC Mode vs Contributor Admin-Vault Seam)
// =============================================================================
resource acr 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: acrName
  location: location
  sku: {
    name: 'Basic'
  }
  properties: {
    adminUserEnabled: !deployRoleAssignments
    publicNetworkAccess: 'Enabled'
    policies: {
      retentionPolicy: {
        days: 7
        status: 'disabled'
      }
    }
  }
}

var useCustomAcr = startsWith(toLower(containerImage), '${toLower(acrName)}.azurecr.io/')

resource acrPullWorkbench 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(acr.id, idWorkbenchSupply.id, acrPullRoleGuid)
  scope: acr
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', acrPullRoleGuid)
    principalId: idWorkbenchSupply.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource acrPullIngestion 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(acr.id, idSupplyIngestion.id, acrPullRoleGuid)
  scope: acr
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', acrPullRoleGuid)
    principalId: idSupplyIngestion.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource acrPullCompiler 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(acr.id, idCompiler.id, acrPullRoleGuid)
  scope: acr
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', acrPullRoleGuid)
    principalId: idCompiler.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource acrPullCanary 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(acr.id, idCanaryHoldout.id, acrPullRoleGuid)
  scope: acr
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', acrPullRoleGuid)
    principalId: idCanaryHoldout.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource acrPullDemandRfq 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(acr.id, idDemandRfq.id, acrPullRoleGuid)
  scope: acr
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', acrPullRoleGuid)
    principalId: idDemandRfq.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource acrPullMigrator 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(acr.id, idMigrator.id, acrPullRoleGuid)
  scope: acr
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', acrPullRoleGuid)
    principalId: idMigrator.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// =============================================================================
// 4. KEY VAULT (Dual-Mode: RBAC vs Contributor AccessPolicies) & AZURE DI S0
// =============================================================================
var baseAccessPolicies = [
  {
    tenantId: subscription().tenantId
    objectId: idWorkbenchSupply.properties.principalId
    permissions: {
      secrets: [
        'get'
      ]
    }
  }
  {
    tenantId: subscription().tenantId
    objectId: idSupplyIngestion.properties.principalId
    permissions: {
      secrets: [
        'get'
      ]
    }
  }
  {
    tenantId: subscription().tenantId
    objectId: idCompiler.properties.principalId
    permissions: {
      secrets: [
        'get'
      ]
    }
  }
]

var demandRfqVaultAccessPolicyEntry = {
  tenantId: subscription().tenantId
  objectId: idDemandRfq.properties.principalId
  permissions: {
    secrets: [
      'get'
    ]
  }
}

var operatorAccessPolicy = empty(operatorPrincipalId) ? [] : [
  {
    tenantId: subscription().tenantId
    objectId: operatorPrincipalId
    permissions: {
      secrets: [
        'get'
        'list'
        'set'
        'delete'
      ]
    }
  }
]

resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: keyVaultName
  location: location
  properties: {
    tenantId: subscription().tenantId
    sku: {
      family: 'A'
      name: 'standard'
    }
    enableRbacAuthorization: enableKeyVaultRbac
    accessPolicies: enableKeyVaultRbac ? [] : concat(baseAccessPolicies, [demandRfqVaultAccessPolicyEntry], operatorAccessPolicy)
    enableSoftDelete: true
    softDeleteRetentionInDays: 7
    publicNetworkAccess: 'Enabled'
  }
}

// Dedicated Second Key Vault Exclusively for idCanaryHoldout in Contributor Mode!
// Why a separate Vault (`kvCanaryHoldout`, Rs. 0/mo base fee on Azure Key Vault Standard!)?
// Because Key Vault AccessPolicies apply to ALL secrets inside a vault! Putting `holdout-readonly-sas`
// inside a dedicated Canary-only Key Vault guarantees mathematically that `idWorkbenchSupply` and
// `idCompiler` have ZERO Key Vault access policy to read `eval-blind-holdout-vault`'s SAS token!
var canaryKeyVaultName = take('${replace(envName, '-', '')}-kvc-${uniqueSuffix}', 24)
var canaryOperatorAccessPolicy = empty(operatorPrincipalId) ? [] : [
  {
    tenantId: subscription().tenantId
    objectId: operatorPrincipalId
    permissions: {
      secrets: [
        'get'
        'list'
        'set'
      ]
    }
  }
]

resource keyVaultCanaryHoldout 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: canaryKeyVaultName
  location: location
  properties: {
    tenantId: subscription().tenantId
    sku: {
      family: 'A'
      name: 'standard'
    }
    enableRbacAuthorization: enableKeyVaultRbac
    accessPolicies: enableKeyVaultRbac ? [] : concat([
      {
        tenantId: subscription().tenantId
        objectId: idCanaryHoldout.properties.principalId
        permissions: {
          secrets: [
            'get'
          ]
        }
      }
    ], canaryOperatorAccessPolicy)
    enableSoftDelete: true
    softDeleteRetentionInDays: 7
    publicNetworkAccess: 'Enabled'
  }
}

// Dedicated Third Key Vault Exclusively for schemaMigratorJob (`idMigrator`, Rs. 0/mo base fee on Standard)!
// Isolates `database-direct-dsn-5432` (`quotation_admin`, Azure PaaS BYPASSRLS) away from `keyVault` so
// `idWorkbenchSupply`, `idSupplyIngestion`, `idCompiler`, `idDemandRfq`, and `idCanaryHoldout` have ZERO
// Key Vault access policy or RBAC role to read direct migration credentials (B2 / SEC-05).
var migratorKeyVaultName = take('${replace(envName, '-', '')}-kvm-${uniqueSuffix}', 24)
var migratorOperatorAccessPolicy = empty(operatorPrincipalId) ? [] : [
  {
    tenantId: subscription().tenantId
    objectId: operatorPrincipalId
    permissions: {
      secrets: [
        'get'
        'list'
        'set'
        'delete'
      ]
    }
  }
]

resource keyVaultMigrator 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: migratorKeyVaultName
  location: location
  properties: {
    tenantId: subscription().tenantId
    sku: {
      family: 'A'
      name: 'standard'
    }
    enableRbacAuthorization: enableKeyVaultRbac
    accessPolicies: enableKeyVaultRbac ? [] : concat([
      {
        tenantId: subscription().tenantId
        objectId: idMigrator.properties.principalId
        permissions: {
          secrets: [
            'get'
          ]
        }
      }
    ], migratorOperatorAccessPolicy)
    enableSoftDelete: true
    softDeleteRetentionInDays: 7
    publicNetworkAccess: 'Enabled'
  }
}

// Secret name retained for Key Vault URI continuity; pgPoolPort resolves to :5432 on Standard_B* Burstable and :6432 on GeneralPurpose/MemoryOptimized SKUs.
resource kvSecretPgPoolDsn 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: keyVault
  name: 'database-pool-dsn-6432'
  properties: {
    value: 'postgresql://${pgRuntimeLogin}:${uriComponent(postgresRuntimePassword)}@${postgresServer.properties.fullyQualifiedDomainName}:${pgPoolPort}/${pgDatabaseName}?sslmode=require'
  }
}

resource kvSecretPgDirectDsn 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: keyVaultMigrator
  name: 'database-direct-dsn-5432'
  properties: {
    value: 'postgresql://${pgAdminLogin}:${uriComponent(postgresAdminPassword)}@${postgresServer.properties.fullyQualifiedDomainName}:5432/${pgDatabaseName}?sslmode=require'
  }
}

// Legacy non-default fallback ONLY when enableDeployTimeMigratorJob == false (0 secret in keyVault when true!)
resource kvSecretPgDirectDsnLegacyInit 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = if (!enableDeployTimeMigratorJob) {
  parent: keyVault
  name: 'database-direct-dsn-5432'
  properties: {
    value: 'postgresql://${pgAdminLogin}:${uriComponent(postgresAdminPassword)}@${postgresServer.properties.fullyQualifiedDomainName}:5432/${pgDatabaseName}?sslmode=require'
  }
}

resource kvSecretNotarySeed 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: keyVault
  name: 'notary-ed25519-seed-hex'
  properties: {
    value: notaryEd25519SeedHex
  }
}

resource kvCanarySecretPgPoolDsn 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: keyVaultCanaryHoldout
  name: 'database-pool-dsn-6432'
  properties: {
    value: 'postgresql://${pgCanaryVerifierLogin}:${uriComponent(postgresCanaryRuntimePassword)}@${postgresServer.properties.fullyQualifiedDomainName}:${pgPoolPort}/${pgDatabaseName}?sslmode=require'
  }
}

resource kvCanarySecretNotarySeed 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: keyVaultCanaryHoldout
  name: 'canary-notary-ed25519-seed-hex'
  properties: {
    value: canaryNotaryEd25519SeedHex
  }
}

resource kvReadWorkbench 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments && enableKeyVaultRbac) {
  name: guid(keyVault.id, idWorkbenchSupply.id, keyVaultSecretsUserGuid)
  scope: keyVault
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', keyVaultSecretsUserGuid)
    principalId: idWorkbenchSupply.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource kvReadIngestion 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments && enableKeyVaultRbac) {
  name: guid(keyVault.id, idSupplyIngestion.id, keyVaultSecretsUserGuid)
  scope: keyVault
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', keyVaultSecretsUserGuid)
    principalId: idSupplyIngestion.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource kvReadCompiler 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments && enableKeyVaultRbac) {
  name: guid(keyVault.id, idCompiler.id, keyVaultSecretsUserGuid)
  scope: keyVault
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', keyVaultSecretsUserGuid)
    principalId: idCompiler.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource kvReadDemandRfq 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments && enableKeyVaultRbac) {
  name: guid(keyVault.id, idDemandRfq.id, keyVaultSecretsUserGuid)
  scope: keyVault
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', keyVaultSecretsUserGuid)
    principalId: idDemandRfq.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource kvReadCanary 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments && enableKeyVaultRbac) {
  name: guid(keyVaultCanaryHoldout.id, idCanaryHoldout.id, keyVaultSecretsUserGuid)
  scope: keyVaultCanaryHoldout
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', keyVaultSecretsUserGuid)
    principalId: idCanaryHoldout.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource kvReadMigrator 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments && enableKeyVaultRbac) {
  name: guid(keyVaultMigrator.id, idMigrator.id, keyVaultSecretsUserGuid)
  scope: keyVaultMigrator
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', keyVaultSecretsUserGuid)
    principalId: idMigrator.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// Azure AI Document Intelligence Standard S0 (Q-S1P-21: defeats F0 2-page truncation!)
resource docIntelligence 'Microsoft.CognitiveServices/accounts@2023-05-01' = {
  name: docIntelName
  location: docIntelligenceLocation
  kind: 'FormRecognizer'
  sku: {
    name: 'S0'
  }
  properties: {
    customSubDomainName: docIntelName
    disableLocalAuth: deployRoleAssignments
    publicNetworkAccess: 'Enabled'
  }
}

resource kvSecretDocIntelKey 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = if (!deployRoleAssignments) {
  parent: keyVault
  name: 'azure-doc-intelligence-key'
  properties: {
    value: docIntelligence.listKeys().key1
  }
}

resource docIntelUserWorkbench 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(docIntelligence.id, idWorkbenchSupply.id, cognitiveServicesUserGuid)
  scope: docIntelligence
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', cognitiveServicesUserGuid)
    principalId: idWorkbenchSupply.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource docIntelUserIngestion 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(docIntelligence.id, idSupplyIngestion.id, cognitiveServicesUserGuid)
  scope: docIntelligence
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', cognitiveServicesUserGuid)
    principalId: idSupplyIngestion.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource docIntelUserDemandRfq 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(docIntelligence.id, idDemandRfq.id, cognitiveServicesUserGuid)
  scope: docIntelligence
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', cognitiveServicesUserGuid)
    principalId: idDemandRfq.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// =============================================================================
// 5. PRIVATE VNET SUBNET DELEGATION & POSTGRESQL 16 FLEXIBLE SERVER (SEC-07 / BUG-02)
// =============================================================================
// Zero NAT Gateway waste (~Rs. 45/mo Private DNS Zone only within <= Rs. 50,000/mo Wall-4 ceiling)
resource acaPgVnet 'Microsoft.Network/virtualNetworks@2023-09-01' = if (isVnetPrivatePg) {
  name: '${envName}-vnet-${uniqueSuffix}'
  location: location
  properties: {
    addressSpace: {
      addressPrefixes: [
        '10.42.0.0/23'
      ]
    }
    subnets: [
      {
        name: 'snet-aca-consumption'
        properties: {
          addressPrefix: '10.42.0.0/27'
          delegations: [
            {
              name: 'aca-env-delegation'
              properties: {
                serviceName: 'Microsoft.App/environments'
              }
            }
          ]
        }
      }
      {
        name: 'snet-pg16-delegated'
        properties: {
          addressPrefix: '10.42.1.0/28'
          delegations: [
            {
              name: 'pg16-flex-delegation'
              properties: {
                serviceName: 'Microsoft.DBforPostgreSQL/flexibleServers'
              }
            }
          ]
        }
      }
    ]
  }
}

resource pgPrivateDnsZone 'Microsoft.Network/privateDnsZones@2020-06-01' = if (isVnetPrivatePg) {
  name: '${pgServerName}.private.postgres.database.azure.com'
  location: 'global'
}

resource pgPrivateDnsVnetLink 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2020-06-01' = if (isVnetPrivatePg) {
  parent: pgPrivateDnsZone
  name: '${envName}-pgdns-link'
  location: 'global'
  properties: {
    registrationEnabled: false
    virtualNetwork: {
      id: acaPgVnet.id
    }
  }
}

resource postgresServer 'Microsoft.DBforPostgreSQL/flexibleServers@2023-06-01-preview' = {
  name: pgServerName
  location: postgresLocation
  sku: {
    name: postgresSkuName
    tier: pgComputeTier
  }
  properties: {
    version: '16'
    administratorLogin: pgAdminLogin
    administratorLoginPassword: postgresAdminPassword
    network: isVnetPrivatePg ? {
      delegatedSubnetResourceId: '${acaPgVnet.id}/subnets/snet-pg16-delegated'
      privateDnsZoneArmResourceId: pgPrivateDnsZone.id
    } : {
      publicNetworkAccess: 'Enabled'
    }
    storage: {
      storageSizeGB: 32
      autoGrow: 'Disabled'
    }
    backup: {
      backupRetentionDays: 7
      geoRedundantBackup: 'Disabled'
    }
    highAvailability: {
      mode: 'Disabled'
    }
  }
  dependsOn: [
    pgPrivateDnsVnetLink
  ]
}

resource postgresAppDb 'Microsoft.DBforPostgreSQL/flexibleServers/databases@2023-06-01-preview' = {
  parent: postgresServer
  name: pgDatabaseName
  properties: {
    charset: 'UTF8'
    collation: 'en_US.utf8'
  }
}

// SEC-07: Disabled by default (`isVnetPrivatePg == true` and `allowAzureServicesPgFirewall == false`)
resource postgresAzureServicesRule 'Microsoft.DBforPostgreSQL/flexibleServers/firewallRules@2023-06-01-preview' = if (!isVnetPrivatePg && allowAzureServicesPgFirewall) {
  parent: postgresServer
  name: 'AllowAllAzureServicesAndResourcesWithinAzureIps'
  properties: {
    startIpAddress: '0.0.0.0'
    endIpAddress: '0.0.0.0'
  }
}

resource postgresAllowedCidrRules 'Microsoft.DBforPostgreSQL/flexibleServers/firewallRules@2023-06-01-preview' = [for (rule, idx) in (!isVnetPrivatePg ? allowedPostgresFirewallCidrs : []): {
  parent: postgresServer
  name: 'allow-pg-cidr-${idx}'
  properties: {
    startIpAddress: string(rule.startIpAddress)
    endIpAddress: string(rule.endIpAddress)
  }
}]

resource pgCfgExtensions 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2023-06-01-preview' = {
  parent: postgresServer
  name: 'azure.extensions'
  properties: {
    value: 'VECTOR,PG_TRGM,BTREE_GIST,PGAUDIT,PG_STAT_STATEMENTS'
    source: 'user-override'
  }
}

resource pgCfgSharedPreload 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2023-06-01-preview' = {
  parent: postgresServer
  name: 'shared_preload_libraries'
  properties: {
    value: 'pg_stat_statements,pgaudit'
    source: 'user-override'
  }
  dependsOn: [
    pgCfgExtensions
  ]
}

// `μ M6-FS2 #4`: Enable `pgaudit` (`ddl, role`) on Azure PostgreSQL 16 Flexible Server
resource pgCfgPgAuditLog 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2023-06-01-preview' = {
  parent: postgresServer
  name: 'pgaudit.log'
  properties: {
    value: 'ddl, role'
    source: 'user-override'
  }
  dependsOn: [
    pgCfgSharedPreload
  ]
}

// AP-19 Built-In PgBouncer Gate:
//   - Skipped on Standard_B* Burstable SKUs (which connect directly over :5432 via psycopg_pool).
//   - Enabled on GeneralPurpose (Standard_D*) / MemoryOptimized (Standard_E*) SKUs on :6432 transaction mode.
resource pgCfgBouncerEnabled 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2023-06-01-preview' = if (!isPgBurstable) {
  parent: postgresServer
  name: 'pgbouncer.enabled'
  properties: {
    value: 'true'
    source: 'user-override'
  }
  dependsOn: [
    pgCfgExtensions
  ]
}

resource pgCfgBouncerPoolMode 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2023-06-01-preview' = if (!isPgBurstable) {
  parent: postgresServer
  name: 'pgbouncer.pool_mode'
  properties: {
    value: 'transaction'
    source: 'user-override'
  }
  dependsOn: [
    pgCfgBouncerEnabled
  ]
}

resource pgCfgBouncerPoolSize 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2023-06-01-preview' = if (!isPgBurstable) {
  parent: postgresServer
  name: 'pgbouncer.default_pool_size'
  properties: {
    value: pgBouncerDefaultPoolSize
    source: 'user-override'
  }
  dependsOn: [
    pgCfgBouncerPoolMode
  ]
}

resource pgCfgBouncerMaxClient 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2023-06-01-preview' = if (!isPgBurstable) {
  parent: postgresServer
  name: 'pgbouncer.max_client_conn'
  properties: {
    value: '400'
    source: 'user-override'
  }
  dependsOn: [
    pgCfgBouncerPoolSize
  ]
}

resource pgCfgIdleInTxTimeout 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2023-06-01-preview' = {
  parent: postgresServer
  name: 'idle_in_transaction_session_timeout'
  properties: {
    value: '15000'
    source: 'user-override'
  }
  dependsOn: [
    pgCfgExtensions
    pgCfgBouncerMaxClient
  ]
}

// =============================================================================
// 6. BLOB STORAGE (9 Active + 1 Phase-2 Container, Version-Level WORM, Dual-Mode)
// =============================================================================
resource blobStorage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageAccountName
  location: location
  sku: {
    name: 'Standard_LRS'
  }
  kind: 'StorageV2'
  properties: {
    minimumTlsVersion: 'TLS1_2'
    allowBlobPublicAccess: false
    allowSharedKeyAccess: !deployRoleAssignments
    supportsHttpsTrafficOnly: true
  }
}

resource blobServices 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: blobStorage
  name: 'default'
  properties: {
    isVersioningEnabled: true
    deleteRetentionPolicy: {
      enabled: false
    }
    containerDeleteRetentionPolicy: {
      enabled: false
    }
    cors: {
      corsRules: empty(allowedSpaCorsOrigin) ? [] : [
        {
          allowedOrigins: [
            allowedSpaCorsOrigin
          ]
          allowedMethods: [
            'PUT'
            'OPTIONS'
          ]
          allowedHeaders: [
            'content-type'
            'content-length'
            'x-ms-blob-type'
            'x-ms-blob-content-type'
            'x-ms-blob-content-disposition'
            'x-ms-version'
            'x-ms-client-request-id'
          ]
          exposedHeaders: [
            'ETag'
            'x-ms-request-id'
          ]
          maxAgeInSeconds: 3600
        }
      ]
    }
  }
}

// 24-hour auto-GC lifecycle rule on untrusted quarantine uploads (Q-S1P-11 & Q-DS-04)
var demandBlobLifecycleRules = [
  {
    enabled: true
    name: 'expire-demand-quarantine-24h'
    type: 'Lifecycle'
    definition: {
      actions: {
        baseBlob: {
          delete: {
            daysAfterModificationGreaterThan: 1
          }
        }
        version: {
          delete: {
            daysAfterCreationGreaterThan: 1
          }
        }
      }
      filters: {
        blobTypes: ['blockBlob']
        prefixMatch: ['demand-rfq-quarantine/']
      }
    }
  }
  {
    enabled: true
    name: 'tier-demand-sanitized-to-cool-30d'
    type: 'Lifecycle'
    definition: {
      actions: {
        baseBlob: {
          tierToCool: {
            daysAfterModificationGreaterThan: 30
          }
        }
      }
      filters: {
        blobTypes: ['blockBlob']
        prefixMatch: ['demand-rfq-sanitized/']
      }
    }
  }
]

resource quarantineLifecycle 'Microsoft.Storage/storageAccounts/managementPolicies@2023-05-01' = {
  parent: blobStorage
  name: 'default'
  properties: {
    policy: {
      rules: concat([
        {
          enabled: true
          name: 'purge-quarantine-after-24h'
          type: 'Lifecycle'
          definition: {
            actions: {
              baseBlob: {
                delete: {
                  daysAfterModificationGreaterThan: 1
                }
              }
              version: {
                delete: {
                  daysAfterCreationGreaterThan: 1
                }
              }
            }
            filters: {
              blobTypes: [
                'blockBlob'
              ]
              prefixMatch: [
                'supply-airlock-quarantine/staging/'
              ]
            }
          }
        }
        {
          enabled: true
          name: 'prune-drop-zone-after-30d'
          type: 'Lifecycle'
          definition: {
            actions: {
              baseBlob: {
                delete: {
                  daysAfterModificationGreaterThan: 30
                }
              }
              version: {
                delete: {
                  daysAfterCreationGreaterThan: 30
                }
              }
            }
            filters: {
              blobTypes: [
                'blockBlob'
              ]
              prefixMatch: [
                'supply-airlock-quarantine/drop-zone/'
              ]
            }
          }
        }
        {
          enabled: true
          name: 'prune-superseded-cache-versions-after-7d'
          type: 'Lifecycle'
          definition: {
            actions: {
              version: {
                delete: {
                  daysAfterCreationGreaterThan: 7
                }
              }
            }
            filters: {
              blobTypes: [
                'blockBlob'
              ]
              prefixMatch: [
                'supply-extraction-cache/'
              ]
            }
          }
        }
        {
          enabled: true
          name: 'purge-platform-trace-witnesses-14d'
          type: 'Lifecycle'
          definition: {
            actions: {
              baseBlob: {
                delete: {
                  daysAfterModificationGreaterThan: 14
                }
              }
              version: {
                delete: {
                  daysAfterCreationGreaterThan: 14
                }
              }
            }
            filters: {
              blobTypes: [
                'blockBlob'
              ]
              prefixMatch: [
                'platform-trace-witnesses/'
              ]
            }
          }
        }
        {
          enabled: true
          name: 'tier-worm-sanitized-and-templates-hot-cool-cold'
          type: 'Lifecycle'
          definition: {
            actions: {
              baseBlob: {
                tierToCool: {
                  daysAfterModificationGreaterThan: 30
                }
                tierToCold: {
                  daysAfterModificationGreaterThan: 365
                }
              }
            }
            filters: {
              blobTypes: [
                'blockBlob'
              ]
              prefixMatch: [
                'supply-sources-sanitized/'
                'supply-worm-templates/'
              ]
            }
          }
        }
      ], demandBlobLifecycleRules)
    }
  }
}

resource cQuarantine 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobServices
  name: 'supply-airlock-quarantine'
  properties: {
    publicAccess: 'None'
  }
}

resource cSanitized 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobServices
  name: 'supply-sources-sanitized'
  properties: {
    publicAccess: 'None'
    immutableStorageWithVersioning: {
      enabled: true
    }
  }
}

resource cCache 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobServices
  name: 'supply-extraction-cache'
  properties: {
    publicAccess: 'None'
  }
}

resource cTemplates 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobServices
  name: 'supply-worm-templates'
  properties: {
    publicAccess: 'None'
    immutableStorageWithVersioning: {
      enabled: true
    }
  }
}

resource cDev55 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobServices
  name: 'eval-dev55-vault'
  properties: {
    publicAccess: 'None'
  }
}

resource cBlindHoldout 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobServices
  name: 'eval-blind-holdout-vault'
  properties: {
    publicAccess: 'None'
  }
}

resource cPhase2Commercial 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobServices
  name: 'supply-v2-commercial-vault'
  properties: {
    publicAccess: 'None'
  }
}

resource cDemandQuarantine 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobServices
  name: 'demand-rfq-quarantine'
  properties: {
    publicAccess: 'None'
  }
}

resource cDemandSanitized 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobServices
  name: 'demand-rfq-sanitized'
  properties: {
    publicAccess: 'None'
    immutableStorageWithVersioning: {
      enabled: true
    }
  }
}

resource cDemandIssuedWormOffers 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobServices
  name: 'demand-issued-worm-offers'
  properties: {
    publicAccess: 'None'
    immutableStorageWithVersioning: {
      enabled: true
    }
  }
}

resource cDemandIssuedWormOffersPolicy 'Microsoft.Storage/storageAccounts/blobServices/containers/immutabilityPolicies@2023-05-01' = {
  parent: cDemandIssuedWormOffers
  name: 'default'
  properties: {
    immutabilityPeriodSinceCreationInDays: demandOffersWormRetentionDays
    allowProtectedAppendWrites: false
  }
}

resource cPlatformTraceWitnesses 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobServices
  name: 'platform-trace-witnesses'
  properties: {
    publicAccess: 'None'
  }
}

resource rbacWbTraceWitnesses 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cPlatformTraceWitnesses.id, idWorkbenchSupply.id, storageBlobDataContributorGuid)
  scope: cPlatformTraceWitnesses
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: idWorkbenchSupply.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacDemandRfqTraceWitnesses 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cPlatformTraceWitnesses.id, idDemandRfq.id, storageBlobDataContributorGuid)
  scope: cPlatformTraceWitnesses
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: idDemandRfq.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacIngTraceWitnesses 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cPlatformTraceWitnesses.id, idSupplyIngestion.id, storageBlobDataContributorGuid)
  scope: cPlatformTraceWitnesses
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: idSupplyIngestion.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacCompTraceWitnesses 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cPlatformTraceWitnesses.id, idCompiler.id, storageBlobDataContributorGuid)
  scope: cPlatformTraceWitnesses
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: idCompiler.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// --- Container-Scoped Storage RBAC (Strict Zero-Leakage Wall 5 Blind-Holdout Airlock (Q-SS-13 Fence 1)!) ---
// 6A. Account-level Storage Blob Delegator (ONLY grants getUserDelegationKey, 0 data read!)
resource rbacDelegatorWorkbench 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(blobStorage.id, idWorkbenchSupply.id, storageBlobDelegatorGuid)
  scope: blobStorage
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDelegatorGuid)
    principalId: idWorkbenchSupply.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// 6B. idWorkbenchSupply: Contributor on Quarantine/Sanitized/Cache/Templates, Reader on Dev55 (ZERO on BlindHoldout!)
resource rbacWbQuarantine 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cQuarantine.id, idWorkbenchSupply.id, storageBlobDataContributorGuid)
  scope: cQuarantine
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: idWorkbenchSupply.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacWbSanitized 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cSanitized.id, idWorkbenchSupply.id, storageBlobDataContributorGuid)
  scope: cSanitized
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: idWorkbenchSupply.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacWbCache 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cCache.id, idWorkbenchSupply.id, storageBlobDataContributorGuid)
  scope: cCache
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: idWorkbenchSupply.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacWbTemplates 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cTemplates.id, idWorkbenchSupply.id, storageBlobDataContributorGuid)
  scope: cTemplates
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: idWorkbenchSupply.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacWbDev55 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cDev55.id, idWorkbenchSupply.id, storageBlobDataReaderGuid)
  scope: cDev55
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataReaderGuid)
    principalId: idWorkbenchSupply.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// 6B2. idSupplyIngestion: Contributor on Quarantine/Sanitized/Cache/Templates, Reader on Dev55 (ZERO on BlindHoldout!)
resource rbacIngQuarantine 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cQuarantine.id, idSupplyIngestion.id, storageBlobDataContributorGuid)
  scope: cQuarantine
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: idSupplyIngestion.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacIngSanitized 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cSanitized.id, idSupplyIngestion.id, storageBlobDataContributorGuid)
  scope: cSanitized
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: idSupplyIngestion.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacIngCache 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cCache.id, idSupplyIngestion.id, storageBlobDataContributorGuid)
  scope: cCache
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: idSupplyIngestion.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacIngTemplates 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cTemplates.id, idSupplyIngestion.id, storageBlobDataContributorGuid)
  scope: cTemplates
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: idSupplyIngestion.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacIngDev55 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cDev55.id, idSupplyIngestion.id, storageBlobDataReaderGuid)
  scope: cDev55
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataReaderGuid)
    principalId: idSupplyIngestion.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// 6C. idCompiler: Contributor on Sanitized/Cache/Templates (for Stage W10 WORM seal & Cartridge export), ZERO on BlindHoldout!
resource rbacCompSanitized 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cSanitized.id, idCompiler.id, storageBlobDataContributorGuid)
  scope: cSanitized
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: idCompiler.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacCompCache 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cCache.id, idCompiler.id, storageBlobDataContributorGuid)
  scope: cCache
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: idCompiler.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacCompTemplates 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cTemplates.id, idCompiler.id, storageBlobDataContributorGuid)
  scope: cTemplates
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: idCompiler.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// 6D. idCanaryHoldout: EXCLUSIVE Storage Blob Data Reader on eval-blind-holdout-vault (+ Contributor on Dev55 WORM receipts & Reader on Templates)!
resource rbacCanaryHoldout 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cBlindHoldout.id, idCanaryHoldout.id, storageBlobDataReaderGuid)
  scope: cBlindHoldout
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataReaderGuid)
    principalId: idCanaryHoldout.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacCanaryDev55 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cDev55.id, idCanaryHoldout.id, storageBlobDataContributorGuid)
  scope: cDev55
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: idCanaryHoldout.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacCanaryTemplates 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cTemplates.id, idCanaryHoldout.id, storageBlobDataReaderGuid)
  scope: cTemplates
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataReaderGuid)
    principalId: idCanaryHoldout.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// 6E. Optional Human Operator Bootstrap RBAC (when deployRoleAssignments == true)
resource rbacOperatorKv 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments && enableKeyVaultRbac && !empty(operatorPrincipalId)) {
  name: guid(keyVault.id, operatorPrincipalId, keyVaultSecretsOfficerGuid)
  scope: keyVault
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', keyVaultSecretsOfficerGuid)
    principalId: operatorPrincipalId
    principalType: 'User'
  }
}

resource rbacOperatorCanaryKv 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments && enableKeyVaultRbac && !empty(operatorPrincipalId)) {
  name: guid(keyVaultCanaryHoldout.id, operatorPrincipalId, keyVaultSecretsOfficerGuid)
  scope: keyVaultCanaryHoldout
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', keyVaultSecretsOfficerGuid)
    principalId: operatorPrincipalId
    principalType: 'User'
  }
}

resource rbacOperatorMigratorKv 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments && enableKeyVaultRbac && !empty(operatorPrincipalId)) {
  name: guid(keyVaultMigrator.id, operatorPrincipalId, keyVaultSecretsOfficerGuid)
  scope: keyVaultMigrator
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', keyVaultSecretsOfficerGuid)
    principalId: operatorPrincipalId
    principalType: 'User'
  }
}

resource rbacOperatorDev55 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments && !empty(operatorPrincipalId)) {
  name: guid(cDev55.id, operatorPrincipalId, storageBlobDataContributorGuid)
  scope: cDev55
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: operatorPrincipalId
    principalType: 'User'
  }
}

resource rbacOperatorHoldout 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments && !empty(operatorPrincipalId)) {
  name: guid(cBlindHoldout.id, operatorPrincipalId, storageBlobDataContributorGuid)
  scope: cBlindHoldout
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: operatorPrincipalId
    principalType: 'User'
  }
}

resource rbacDelegatorDemandRfq 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(blobStorage.id, idDemandRfq.id, storageBlobDelegatorGuid)
  scope: blobStorage
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDelegatorGuid)
    principalId: idDemandRfq.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacWorkbenchDemandQuarantine 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cDemandQuarantine.id, idWorkbenchSupply.id, storageBlobDataContributorGuid)
  scope: cDemandQuarantine
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: idWorkbenchSupply.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacWorkbenchDemandSanitized 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cDemandSanitized.id, idWorkbenchSupply.id, storageBlobDataContributorGuid)
  scope: cDemandSanitized
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: idWorkbenchSupply.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacWorkbenchDemandOffers 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cDemandIssuedWormOffers.id, idWorkbenchSupply.id, storageBlobDataReaderGuid)
  scope: cDemandIssuedWormOffers
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataReaderGuid)
    principalId: idWorkbenchSupply.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacDemandRfqQuarantine 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cDemandQuarantine.id, idDemandRfq.id, storageBlobDataContributorGuid)
  scope: cDemandQuarantine
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: idDemandRfq.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacDemandRfqSanitized 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cDemandSanitized.id, idDemandRfq.id, storageBlobDataContributorGuid)
  scope: cDemandSanitized
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: idDemandRfq.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacDemandRfqOffers 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cDemandIssuedWormOffers.id, idDemandRfq.id, storageBlobDataContributorGuid)
  scope: cDemandIssuedWormOffers
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorGuid)
    principalId: idDemandRfq.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacDemandRfqReadSupplySanitized 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cSanitized.id, idDemandRfq.id, storageBlobDataReaderGuid)
  scope: cSanitized
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataReaderGuid)
    principalId: idDemandRfq.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacDemandRfqReadTemplates 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cTemplates.id, idDemandRfq.id, storageBlobDataReaderGuid)
  scope: cTemplates
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataReaderGuid)
    principalId: idDemandRfq.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacCanaryReadDemandSanitized 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(cDemandSanitized.id, idCanaryHoldout.id, storageBlobDataReaderGuid)
  scope: cDemandSanitized
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataReaderGuid)
    principalId: idCanaryHoldout.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// 6F. Contributor-Mode Per-Container SAS Vault Partition (Zero Master AccountKey Handed to Containers!
// Supply Vault receives ONLY non-holdout container SAS tokens; Canary Vault receives ONLY read-only holdout SAS!)
var blobEndpointBase = 'https://${blobStorage.name}.blob.${environment().suffixes.storage}'

var sasPropsQuarantine = {
  canonicalizedResource: '/blob/${blobStorage.name}/supply-airlock-quarantine'
  signedResource: 'c'
  signedPermission: 'rcwdl'
  signedProtocol: 'https'
  signedExpiry: contributorSasExpiryUtc
}

var sasPropsSanitized = {
  canonicalizedResource: '/blob/${blobStorage.name}/supply-sources-sanitized'
  signedResource: 'c'
  signedPermission: 'rcwdl'
  signedProtocol: 'https'
  signedExpiry: contributorSasExpiryUtc
}

var sasPropsCache = {
  canonicalizedResource: '/blob/${blobStorage.name}/supply-extraction-cache'
  signedResource: 'c'
  signedPermission: 'rcwdl'
  signedProtocol: 'https'
  signedExpiry: contributorSasExpiryUtc
}

var sasPropsTemplatesRw = {
  canonicalizedResource: '/blob/${blobStorage.name}/supply-worm-templates'
  signedResource: 'c'
  signedPermission: 'rcwdl'
  signedProtocol: 'https'
  signedExpiry: contributorSasExpiryUtc
}

var sasPropsTemplatesReadOnly = {
  canonicalizedResource: '/blob/${blobStorage.name}/supply-worm-templates'
  signedResource: 'c'
  signedPermission: 'rl'
  signedProtocol: 'https'
  signedExpiry: contributorSasExpiryUtc
}

var sasPropsDev55ReadOnly = {
  canonicalizedResource: '/blob/${blobStorage.name}/eval-dev55-vault'
  signedResource: 'c'
  signedPermission: 'rl'
  signedProtocol: 'https'
  signedExpiry: contributorSasExpiryUtc
}

var sasPropsDev55ReadWrite = {
  canonicalizedResource: '/blob/${blobStorage.name}/eval-dev55-vault'
  signedResource: 'c'
  signedPermission: 'rcwdl'
  signedProtocol: 'https'
  signedExpiry: contributorSasExpiryUtc
}

var sasPropsHoldoutReadOnly = {
  canonicalizedResource: '/blob/${blobStorage.name}/eval-blind-holdout-vault'
  signedResource: 'c'
  signedPermission: 'rl'
  signedProtocol: 'https'
  signedExpiry: contributorSasExpiryUtc
}

resource kvSecretQuarantineSasUrl 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = if (!deployRoleAssignments) {
  parent: keyVault
  name: 'blob-quarantine-sas-url'
  properties: {
    value: '${blobEndpointBase}/supply-airlock-quarantine?${blobStorage.listServiceSas('2023-05-01', sasPropsQuarantine).serviceSasToken}'
  }
}

resource kvSecretSanitizedSasUrl 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = if (!deployRoleAssignments) {
  parent: keyVault
  name: 'blob-sanitized-sas-url'
  properties: {
    value: '${blobEndpointBase}/supply-sources-sanitized?${blobStorage.listServiceSas('2023-05-01', sasPropsSanitized).serviceSasToken}'
  }
}

resource kvSecretCacheSasUrl 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = if (!deployRoleAssignments) {
  parent: keyVault
  name: 'blob-cache-sas-url'
  properties: {
    value: '${blobEndpointBase}/supply-extraction-cache?${blobStorage.listServiceSas('2023-05-01', sasPropsCache).serviceSasToken}'
  }
}

resource kvSecretTemplatesSasUrl 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = if (!deployRoleAssignments) {
  parent: keyVault
  name: 'blob-templates-sas-url'
  properties: {
    value: '${blobEndpointBase}/supply-worm-templates?${blobStorage.listServiceSas('2023-05-01', sasPropsTemplatesRw).serviceSasToken}'
  }
}

resource kvSecretDev55ReadSasUrl 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = if (!deployRoleAssignments) {
  parent: keyVault
  name: 'blob-dev55-readonly-sas-url'
  properties: {
    value: '${blobEndpointBase}/eval-dev55-vault?${blobStorage.listServiceSas('2023-05-01', sasPropsDev55ReadOnly).serviceSasToken}'
  }
}

var sasPropsDemandQuarantine = {
  canonicalizedResource: '/blob/${blobStorage.name}/demand-rfq-quarantine'
  signedResource: 'c'
  signedPermission: 'rcwdl'
  signedProtocol: 'https'
  signedExpiry: contributorSasExpiryUtc
}

var sasPropsDemandSanitized = {
  canonicalizedResource: '/blob/${blobStorage.name}/demand-rfq-sanitized'
  signedResource: 'c'
  signedPermission: 'rcwdl'
  signedProtocol: 'https'
  signedExpiry: contributorSasExpiryUtc
}

var sasPropsDemandOffers = {
  canonicalizedResource: '/blob/${blobStorage.name}/demand-issued-worm-offers'
  signedResource: 'c'
  signedPermission: 'rcwdl'
  signedProtocol: 'https'
  signedExpiry: contributorSasExpiryUtc
}

resource kvSecretDemandQuarantineSasUrl 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = if (!deployRoleAssignments) {
  parent: keyVault
  name: 'blob-demand-quarantine-sas-url'
  properties: {
    value: '${blobEndpointBase}/demand-rfq-quarantine?${blobStorage.listServiceSas('2023-05-01', sasPropsDemandQuarantine).serviceSasToken}'
  }
}

resource kvSecretDemandSanitizedSasUrl 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = if (!deployRoleAssignments) {
  parent: keyVault
  name: 'blob-demand-sanitized-sas-url'
  properties: {
    value: '${blobEndpointBase}/demand-rfq-sanitized?${blobStorage.listServiceSas('2023-05-01', sasPropsDemandSanitized).serviceSasToken}'
  }
}

resource kvSecretDemandOffersSasUrl 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = if (!deployRoleAssignments) {
  parent: keyVault
  name: 'blob-demand-offers-sas-url'
  properties: {
    value: '${blobEndpointBase}/demand-issued-worm-offers?${blobStorage.listServiceSas('2023-05-01', sasPropsDemandOffers).serviceSasToken}'
  }
}

// EXCLUSIVE to keyVaultCanaryHoldout (which ONLY idCanaryHoldout has AccessPolicy to read — Wall 5 Blind-Holdout Airlock (Q-SS-13 Fence 1) Intact!)
resource kvCanarySecretHoldoutReadSasUrl 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = if (!deployRoleAssignments) {
  parent: keyVaultCanaryHoldout
  name: 'blob-holdout-readonly-sas-url'
  properties: {
    value: '${blobEndpointBase}/eval-blind-holdout-vault?${blobStorage.listServiceSas('2023-05-01', sasPropsHoldoutReadOnly).serviceSasToken}'
  }
}

resource kvCanarySecretDev55ReadWriteSasUrl 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = if (!deployRoleAssignments) {
  parent: keyVaultCanaryHoldout
  name: 'blob-dev55-readwrite-sas-url'
  properties: {
    value: '${blobEndpointBase}/eval-dev55-vault?${blobStorage.listServiceSas('2023-05-01', sasPropsDev55ReadWrite).serviceSasToken}'
  }
}

resource kvCanarySecretTemplatesReadSasUrl 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = if (!deployRoleAssignments) {
  parent: keyVaultCanaryHoldout
  name: 'blob-templates-readonly-sas-url'
  properties: {
    value: '${blobEndpointBase}/supply-worm-templates?${blobStorage.listServiceSas('2023-05-01', sasPropsTemplatesReadOnly).serviceSasToken}'
  }
}

resource kvSecretAcrAdminPassword 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = if (!deployRoleAssignments) {
  parent: keyVault
  name: 'acr-admin-password'
  properties: {
    value: acr.listCredentials().passwords[0].value
  }
}

resource kvCanarySecretAcrAdminPassword 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = if (!deployRoleAssignments) {
  parent: keyVaultCanaryHoldout
  name: 'acr-admin-password'
  properties: {
    value: acr.listCredentials().passwords[0].value
  }
}

resource kvMigratorSecretAcrAdminPassword 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = if (!deployRoleAssignments) {
  parent: keyVaultMigrator
  name: 'acr-admin-password'
  properties: {
    value: acr.listCredentials().passwords[0].value
  }
}

// =============================================================================
// 7. CONTAINER APPS ENVIRONMENT + 1 WEB GATEWAY + 5 ACA JOBS
// =============================================================================
resource acaEnv 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: '${envName}-aca-env'
  location: location
  properties: {
    vnetConfiguration: isVnetPrivatePg ? {
      infrastructureSubnetId: '${acaPgVnet.id}/subnets/snet-aca-consumption'
      internal: false
    } : null
    workloadProfiles: isVnetPrivatePg ? [
      {
        name: 'Consumption'
        workloadProfileType: 'Consumption'
      }
    ] : null
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logAnalytics.properties.customerId
        sharedKey: logAnalytics.listKeys().primarySharedKey
      }
    }
  }
}

var blobEndpointHttps = 'https://${blobStorage.name}.blob.${environment().suffixes.storage}'

// Dual-Mode Registry & Secret Partition Arrays (deployRoleAssignments == false vs true)
var workbenchAcrRegistries = useCustomAcr ? [
  deployRoleAssignments ? {
    server: acr.properties.loginServer
    identity: idWorkbenchSupply.id
  } : {
    server: acr.properties.loginServer
    username: acr.listCredentials().username
    passwordSecretRef: 'acr-admin-pwd'
  }
] : []

var ingestionAcrRegistries = useCustomAcr ? [
  deployRoleAssignments ? {
    server: acr.properties.loginServer
    identity: idSupplyIngestion.id
  } : {
    server: acr.properties.loginServer
    username: acr.listCredentials().username
    passwordSecretRef: 'acr-admin-pwd'
  }
] : []

var compilerAcrRegistries = useCustomAcr ? [
  deployRoleAssignments ? {
    server: acr.properties.loginServer
    identity: idCompiler.id
  } : {
    server: acr.properties.loginServer
    username: acr.listCredentials().username
    passwordSecretRef: 'acr-admin-pwd'
  }
] : []

var canaryAcrRegistries = useCustomAcr ? [
  deployRoleAssignments ? {
    server: acr.properties.loginServer
    identity: idCanaryHoldout.id
  } : {
    server: acr.properties.loginServer
    username: acr.listCredentials().username
    passwordSecretRef: 'acr-admin-pwd'
  }
] : []

var demandRfqAcrRegistries = useCustomAcr ? [
  deployRoleAssignments ? {
    server: acr.properties.loginServer
    identity: idDemandRfq.id
  } : {
    server: acr.properties.loginServer
    username: acr.listCredentials().username
    passwordSecretRef: 'acr-admin-pwd'
  }
] : []

var migratorAcrRegistries = useCustomAcr ? [
  deployRoleAssignments ? {
    server: acr.properties.loginServer
    identity: idMigrator.id
  } : {
    server: acr.properties.loginServer
    username: acr.listCredentials().username
    passwordSecretRef: 'acr-admin-pwd'
  }
] : []

// Supply Vault secrets for workbenchGateway & supplyIngestionJob (ZERO holdout SAS!)
var workbenchContributorSecrets = deployRoleAssignments ? [] : [
  {
    name: 'acr-admin-pwd'
    keyVaultUrl: kvSecretAcrAdminPassword!.properties.secretUri
    identity: idWorkbenchSupply.id
  }
  {
    name: 'blob-quarantine-sas-url'
    keyVaultUrl: kvSecretQuarantineSasUrl!.properties.secretUri
    identity: idWorkbenchSupply.id
  }
  {
    name: 'blob-sanitized-sas-url'
    keyVaultUrl: kvSecretSanitizedSasUrl!.properties.secretUri
    identity: idWorkbenchSupply.id
  }
  {
    name: 'blob-cache-sas-url'
    keyVaultUrl: kvSecretCacheSasUrl!.properties.secretUri
    identity: idWorkbenchSupply.id
  }
  {
    name: 'blob-templates-sas-url'
    keyVaultUrl: kvSecretTemplatesSasUrl!.properties.secretUri
    identity: idWorkbenchSupply.id
  }
  {
    name: 'blob-dev55-readonly-sas-url'
    keyVaultUrl: kvSecretDev55ReadSasUrl!.properties.secretUri
    identity: idWorkbenchSupply.id
  }
  {
    name: 'doc-intel-key'
    keyVaultUrl: kvSecretDocIntelKey!.properties.secretUri
    identity: idWorkbenchSupply.id
  }
]

var workbenchContributorEnv = deployRoleAssignments ? [] : [
  { name: 'AZURE_STORAGE_QUARANTINE_SAS_URL', secretRef: 'blob-quarantine-sas-url' }
  { name: 'AZURE_STORAGE_SANITIZED_SAS_URL', secretRef: 'blob-sanitized-sas-url' }
  { name: 'AZURE_STORAGE_CACHE_SAS_URL', secretRef: 'blob-cache-sas-url' }
  { name: 'AZURE_STORAGE_TEMPLATES_SAS_URL', secretRef: 'blob-templates-sas-url' }
  { name: 'AZURE_STORAGE_DEV55_READONLY_SAS_URL', secretRef: 'blob-dev55-readonly-sas-url' }
  { name: 'AZURE_DOC_INTELLIGENCE_KEY', secretRef: 'doc-intel-key' }
]

// Minimal Contributor-mode secret for schemaMigratorJob (ACR pull only via idMigrator; ZERO Blob SAS or DI keys!)
var migratorContributorSecrets = deployRoleAssignments ? [] : [
  {
    name: 'acr-admin-pwd'
    keyVaultUrl: kvMigratorSecretAcrAdminPassword!.properties.secretUri
    identity: idMigrator.id
  }
]

// Supply Vault secrets for supplyIngestionJob via dedicated 4th identity idSupplyIngestion (ZERO holdout SAS!)
var ingestionContributorSecrets = deployRoleAssignments ? [] : [
  {
    name: 'acr-admin-pwd'
    keyVaultUrl: kvSecretAcrAdminPassword!.properties.secretUri
    identity: idSupplyIngestion.id
  }
  {
    name: 'blob-quarantine-sas-url'
    keyVaultUrl: kvSecretQuarantineSasUrl!.properties.secretUri
    identity: idSupplyIngestion.id
  }
  {
    name: 'blob-sanitized-sas-url'
    keyVaultUrl: kvSecretSanitizedSasUrl!.properties.secretUri
    identity: idSupplyIngestion.id
  }
  {
    name: 'blob-cache-sas-url'
    keyVaultUrl: kvSecretCacheSasUrl!.properties.secretUri
    identity: idSupplyIngestion.id
  }
  {
    name: 'blob-templates-sas-url'
    keyVaultUrl: kvSecretTemplatesSasUrl!.properties.secretUri
    identity: idSupplyIngestion.id
  }
  {
    name: 'blob-dev55-readonly-sas-url'
    keyVaultUrl: kvSecretDev55ReadSasUrl!.properties.secretUri
    identity: idSupplyIngestion.id
  }
  {
    name: 'doc-intel-key'
    keyVaultUrl: kvSecretDocIntelKey!.properties.secretUri
    identity: idSupplyIngestion.id
  }
]

var ingestionContributorEnv = deployRoleAssignments ? [] : [
  { name: 'AZURE_STORAGE_QUARANTINE_SAS_URL', secretRef: 'blob-quarantine-sas-url' }
  { name: 'AZURE_STORAGE_SANITIZED_SAS_URL', secretRef: 'blob-sanitized-sas-url' }
  { name: 'AZURE_STORAGE_CACHE_SAS_URL', secretRef: 'blob-cache-sas-url' }
  { name: 'AZURE_STORAGE_TEMPLATES_SAS_URL', secretRef: 'blob-templates-sas-url' }
  { name: 'AZURE_STORAGE_DEV55_READONLY_SAS_URL', secretRef: 'blob-dev55-readonly-sas-url' }
  { name: 'AZURE_DOC_INTELLIGENCE_KEY', secretRef: 'doc-intel-key' }
]

// Compiler Vault secrets (Sanitized, Cache, Templates ONLY — ZERO holdout SAS!)
var compilerContributorSecrets = deployRoleAssignments ? [] : [
  {
    name: 'acr-admin-pwd'
    keyVaultUrl: kvSecretAcrAdminPassword!.properties.secretUri
    identity: idCompiler.id
  }
  {
    name: 'blob-sanitized-sas-url'
    keyVaultUrl: kvSecretSanitizedSasUrl!.properties.secretUri
    identity: idCompiler.id
  }
  {
    name: 'blob-cache-sas-url'
    keyVaultUrl: kvSecretCacheSasUrl!.properties.secretUri
    identity: idCompiler.id
  }
  {
    name: 'blob-templates-sas-url'
    keyVaultUrl: kvSecretTemplatesSasUrl!.properties.secretUri
    identity: idCompiler.id
  }
]

var compilerContributorEnv = deployRoleAssignments ? [] : [
  { name: 'AZURE_STORAGE_SANITIZED_SAS_URL', secretRef: 'blob-sanitized-sas-url' }
  { name: 'AZURE_STORAGE_CACHE_SAS_URL', secretRef: 'blob-cache-sas-url' }
  { name: 'AZURE_STORAGE_TEMPLATES_SAS_URL', secretRef: 'blob-templates-sas-url' }
]

var demandRfqContributorSecrets = deployRoleAssignments ? [] : [
  {
    name: 'acr-admin-pwd'
    keyVaultUrl: kvSecretAcrAdminPassword!.properties.secretUri
    identity: idDemandRfq.id
  }
  {
    name: 'blob-demand-quarantine-sas-url'
    keyVaultUrl: kvSecretDemandQuarantineSasUrl!.properties.secretUri
    identity: idDemandRfq.id
  }
  {
    name: 'blob-demand-sanitized-sas-url'
    keyVaultUrl: kvSecretDemandSanitizedSasUrl!.properties.secretUri
    identity: idDemandRfq.id
  }
  {
    name: 'blob-demand-offers-sas-url'
    keyVaultUrl: kvSecretDemandOffersSasUrl!.properties.secretUri
    identity: idDemandRfq.id
  }
  {
    name: 'blob-sanitized-sas-url'
    keyVaultUrl: kvSecretSanitizedSasUrl!.properties.secretUri
    identity: idDemandRfq.id
  }
  {
    name: 'blob-templates-sas-url'
    keyVaultUrl: kvSecretTemplatesSasUrl!.properties.secretUri
    identity: idDemandRfq.id
  }
  {
    name: 'doc-intel-key'
    keyVaultUrl: kvSecretDocIntelKey!.properties.secretUri
    identity: idDemandRfq.id
  }
]

var demandRfqContributorEnv = deployRoleAssignments ? [] : [
  { name: 'AZURE_STORAGE_DEMAND_QUARANTINE_SAS_URL', secretRef: 'blob-demand-quarantine-sas-url' }
  { name: 'AZURE_STORAGE_DEMAND_SANITIZED_SAS_URL', secretRef: 'blob-demand-sanitized-sas-url' }
  { name: 'AZURE_STORAGE_DEMAND_OFFERS_SAS_URL', secretRef: 'blob-demand-offers-sas-url' }
  { name: 'AZURE_STORAGE_SANITIZED_SAS_URL', secretRef: 'blob-sanitized-sas-url' }
  { name: 'AZURE_STORAGE_TEMPLATES_SAS_URL', secretRef: 'blob-templates-sas-url' }
  { name: 'AZURE_DOC_INTELLIGENCE_KEY', secretRef: 'doc-intel-key' }
]

// Canary Holdout Vault secrets (EXCLUSIVE reader of keyVaultCanaryHoldout — Wall 5 Blind-Holdout Airlock (Q-SS-13 Fence 1) Intact!)
var canaryContributorSecrets = deployRoleAssignments ? [] : [
  {
    name: 'acr-admin-pwd'
    keyVaultUrl: kvCanarySecretAcrAdminPassword!.properties.secretUri
    identity: idCanaryHoldout.id
  }
  {
    name: 'blob-holdout-readonly-sas-url'
    keyVaultUrl: kvCanarySecretHoldoutReadSasUrl!.properties.secretUri
    identity: idCanaryHoldout.id
  }
  {
    name: 'blob-dev55-readwrite-sas-url'
    keyVaultUrl: kvCanarySecretDev55ReadWriteSasUrl!.properties.secretUri
    identity: idCanaryHoldout.id
  }
  {
    name: 'blob-templates-readonly-sas-url'
    keyVaultUrl: kvCanarySecretTemplatesReadSasUrl!.properties.secretUri
    identity: idCanaryHoldout.id
  }
]

var canaryContributorEnv = deployRoleAssignments ? [] : [
  { name: 'AZURE_STORAGE_HOLDOUT_READONLY_SAS_URL', secretRef: 'blob-holdout-readonly-sas-url' }
  { name: 'AZURE_STORAGE_DEV55_READWRITE_SAS_URL', secretRef: 'blob-dev55-readwrite-sas-url' }
  { name: 'AZURE_STORAGE_TEMPLATES_READONLY_SAS_URL', secretRef: 'blob-templates-readonly-sas-url' }
]

var canaryTargetTenantEnv = empty(canaryTargetTenantId) ? [] : [
  { name: 'CANARY_TARGET_TENANT_ID', value: canaryTargetTenantId }
]

var ingressIpRules = [for (cidr, idx) in allowedIngressCidrs: {
  name: 'allow-cidr-${idx}'
  action: 'Allow'
  ipAddressRange: cidr
}]

var workbenchDemandAdditiveEnv = [
  { name: 'AZURE_SUBSCRIPTION_ID', value: subscription().subscriptionId }
  { name: 'AZURE_DEMAND_RFQ_JOB_RESOURCE_ID', value: '${resourceGroup().id}/providers/Microsoft.App/jobs/${envName}-demand-rfq-job' }
  { name: 'AZURE_FOUNDRY_DEMAND_ENDPOINT', value: azureFoundryDemandEndpoint }
  { name: 'PG_POOL_MIN_SIZE', value: '1' }
  { name: 'PG_POOL_MAX_SIZE', value: '6' }
  { name: 'AZURE_BLOB_CONTAINER_DEMAND_QUARANTINE', value: cDemandQuarantine.name }
  { name: 'AZURE_BLOB_CONTAINER_DEMAND_SANITIZED', value: cDemandSanitized.name }
  { name: 'AZURE_BLOB_CONTAINER_DEMAND_OFFERS', value: cDemandIssuedWormOffers.name }
]

// 7A. Unified Workbench Gateway (0.5 vCPU, 1.0 GiB, HTTPS External Ingress, Zero Redundant Notary Sidecar!)
resource workbenchGateway 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${envName}-workbench'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${idWorkbenchSupply.id}': {}
    }
  }
  properties: {
    managedEnvironmentId: acaEnv.id
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: 8080
        transport: 'auto'
        allowInsecure: false
        ipSecurityRestrictions: ingressIpRules
      }
      registries: workbenchAcrRegistries
      secrets: concat(concat([
        {
          name: 'db-pool-dsn'
          keyVaultUrl: kvSecretPgPoolDsn.properties.secretUri
          identity: idWorkbenchSupply.id
        }
        {
          name: 'notary-seed-hex'
          keyVaultUrl: kvSecretNotarySeed.properties.secretUri
          identity: idWorkbenchSupply.id
        }
      ], !enableDeployTimeMigratorJob ? [
        {
          name: 'db-direct-dsn'
          keyVaultUrl: kvSecretPgDirectDsnLegacyInit!.properties.secretUri
          identity: idWorkbenchSupply.id
        }
      ] : []), workbenchContributorSecrets)
    }
    template: {
      initContainers: (useCustomAcr && !enableDeployTimeMigratorJob) ? [
        {
          name: 'db-schema-migrator'
          image: containerImage
          command: [
            '/usr/bin/tini'
            '--'
            'python'
            '-m'
            'src.adapters.driven.db.migrate'
          ]
          resources: {
            cpu: json('0.25')
            memory: '0.5Gi'
          }
          env: [
            { name: 'APP_ENV', value: 'stage2_azure' }
            { name: 'DATABASE_DIRECT_MIGRATION_DSN', secretRef: 'db-direct-dsn' }
          ]
        }
      ] : []
      containers: [
        {
          name: 'workbench-gateway'
          image: containerImage
          resources: {
            cpu: json('0.5')
            memory: '1Gi'
          }
          probes: [
            {
              type: 'Startup'
              httpGet: {
                path: '/api/v1/healthz'
                port: 8080
              }
              initialDelaySeconds: 2
              periodSeconds: 3
              failureThreshold: 12
            }
          ]
          env: concat(concat(concat([
            { name: 'APP_ENV', value: 'stage2_azure' }
            { name: 'BUILD_GIT_SHA', value: buildGitSha }
            { name: 'AZURE_CLIENT_ID', value: idWorkbenchSupply.properties.clientId }
            { name: 'ENTRA_TENANT_ID', value: entraTenantId }
            { name: 'ENTRA_CLIENT_ID', value: entraClientId }
            { name: 'ALLOWED_SPA_CORS_ORIGIN', value: allowedSpaCorsOrigin }
            { name: 'TRACE_XRAY_ALLOWED_OIDS', value: traceXrayAllowedOids }
            { name: 'DATABASE_POOL_DSN', secretRef: 'db-pool-dsn' }
            { name: 'NOTARY_ED25519_SEED_HEX', secretRef: 'notary-seed-hex' }
            { name: 'NOTARY_KEY_ROLE_SCOPE', value: 'WORKBENCH_GOVERNANCE' }
            { name: 'AZURE_CANARY_JOB_RESOURCE_ID', value: '${resourceGroup().id}/providers/Microsoft.App/jobs/${envName}-canary-job' }
            { name: 'AZURE_COMPILER_JOB_RESOURCE_ID', value: '${resourceGroup().id}/providers/Microsoft.App/jobs/${envName}-compiler-job' }
            { name: 'AZURE_INGESTION_JOB_RESOURCE_ID', value: '${resourceGroup().id}/providers/Microsoft.App/jobs/${envName}-ingestion-job' }
            { name: 'AZURE_STORAGE_INTERNAL_ENDPOINT', value: blobEndpointHttps }
            { name: 'AZURE_STORAGE_PUBLIC_SAS_ENDPOINT', value: blobEndpointHttps }
            { name: 'AZURE_DOC_INTELLIGENCE_ENDPOINT', value: docIntelligence.properties.endpoint }
            { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appInsights.properties.ConnectionString }
          ], workbenchDemandAdditiveEnv), !enableDeployTimeMigratorJob ? [
            { name: 'DATABASE_DIRECT_MIGRATION_DSN', secretRef: 'db-direct-dsn' }
          ] : []), workbenchContributorEnv)
        }
      ]
      scale: {
        minReplicas: gatewayMinReplicas
        maxReplicas: 3
        rules: [
          {
            name: 'http-concurrency'
            http: {
              metadata: {
                concurrentRequests: '50'
              }
            }
          }
        ]
      }
    }
  }
  dependsOn: [
    cQuarantine
    cSanitized
    cCache
    cTemplates
    cDev55
    acrPullWorkbench
    kvReadWorkbench
    rbacWbQuarantine
  ]
}

// 7A2. Dedicated Deploy-Time Schema Migrator Job (`μ M6-FS3 #1` + B2 — isolates BYPASSRLS migration identity!)
resource schemaMigratorJob 'Microsoft.App/jobs@2024-03-01' = if (enableDeployTimeMigratorJob) {
  name: '${envName}-migrator-job'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${idMigrator.id}': {}
    }
  }
  properties: {
    environmentId: acaEnv.id
    configuration: {
      triggerType: 'Manual'
      replicaTimeout: 600
      replicaRetryLimit: 0
      manualTriggerConfig: {
        parallelism: 1
        replicaCompletionCount: 1
      }
      registries: migratorAcrRegistries
      secrets: concat([
        {
          name: 'db-direct-dsn'
          keyVaultUrl: kvSecretPgDirectDsn.properties.secretUri
          identity: idMigrator.id
        }
      ], migratorContributorSecrets)
    }
    template: {
      containers: [
        {
          name: 'schema-migrator-runner'
          image: containerImage
          command: [
            '/usr/bin/tini'
            '--'
            'python'
            '-m'
            'src.adapters.driven.db.migrate'
          ]
          resources: {
            cpu: json('0.5')
            memory: '1Gi'
          }
          env: [
            { name: 'APP_ENV', value: 'stage2_azure' }
            { name: 'BUILD_GIT_SHA', value: buildGitSha }
            { name: 'DATABASE_DIRECT_MIGRATION_DSN', secretRef: 'db-direct-dsn' }
          ]
        }
      ]
    }
  }
  dependsOn: [
    postgresAppDb
    acrPullMigrator
    kvReadMigrator
  ]
}

// 7B. Supply Ingestion, seccomp PDFium & DEV_55 Miner Job (Dedicated idSupplyIngestion — 0 Read RBAC on eval-blind-holdout-vault!)
resource supplyIngestionJob 'Microsoft.App/jobs@2024-03-01' = {
  name: '${envName}-ingestion-job'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${idSupplyIngestion.id}': {}
    }
  }
  properties: {
    environmentId: acaEnv.id
    configuration: {
      triggerType: enableIngestionKedaScaler ? 'Event' : 'Manual'
      replicaTimeout: 1800
      replicaRetryLimit: 0
      manualTriggerConfig: enableIngestionKedaScaler ? null : {
        parallelism: 1
        replicaCompletionCount: 1
      }
      eventTriggerConfig: enableIngestionKedaScaler ? {
        parallelism: 1
        replicaCompletionCount: 1
        scale: {
          minExecutions: 0
          maxExecutions: 4
          pollingInterval: 30
          rules: [
            {
              name: 'pg16-supply-ingestion-keda'
              type: 'postgresql'
              metadata: {
                targetQueryValue: '5'
                activationTargetQueryValue: '0'
                query: 'SELECT public.count_runnable_ingestion_work_items();'
              }
              auth: [
                {
                  secretRef: 'db-pool-dsn'
                  triggerParameter: 'connection'
                }
              ]
            }
          ]
        }
      } : null
      registries: ingestionAcrRegistries
      secrets: concat([
        {
          name: 'db-pool-dsn'
          keyVaultUrl: kvSecretPgPoolDsn.properties.secretUri
          identity: idSupplyIngestion.id
        }
        {
          name: 'notary-seed-hex'
          keyVaultUrl: kvSecretNotarySeed.properties.secretUri
          identity: idSupplyIngestion.id
        }
      ], ingestionContributorSecrets)
    }
    template: {
      containers: [
        {
          name: 'supply-ingestion-worker'
          image: containerImage
          command: [
            '/usr/bin/tini'
            '--'
            'python'
            '-m'
            'src.adapters.driving.workers.catalog_ingestion_worker'
            '--drain-and-exit'
          ]
          resources: {
            cpu: json('1.0')
            memory: '2Gi'
          }
          env: concat([
            { name: 'APP_ENV', value: 'stage2_azure' }
            { name: 'BUILD_GIT_SHA', value: buildGitSha }
            { name: 'AZURE_CLIENT_ID', value: idSupplyIngestion.properties.clientId }
            { name: 'PG_POOL_MIN_SIZE', value: '0' }
            { name: 'PG_POOL_MAX_SIZE', value: '3' }
            { name: 'DATABASE_POOL_DSN', secretRef: 'db-pool-dsn' }
            { name: 'NOTARY_ED25519_SEED_HEX', secretRef: 'notary-seed-hex' }
            { name: 'NOTARY_KEY_ROLE_SCOPE', value: 'WORKBENCH_GOVERNANCE' }
            { name: 'AZURE_STORAGE_INTERNAL_ENDPOINT', value: blobEndpointHttps }
            { name: 'AZURE_DOC_INTELLIGENCE_ENDPOINT', value: docIntelligence.properties.endpoint }
            { name: 'AZURE_FOUNDRY_SUPPLY_ENDPOINT', value: azureFoundrySupplyEndpoint }
            { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appInsights.properties.ConnectionString }
          ], ingestionContributorEnv)
        }
      ]
    }
  }
  dependsOn: [
    cQuarantine
    cSanitized
    cCache
    cTemplates
    cDev55
    acrPullIngestion
    kvReadIngestion
    rbacIngQuarantine
  ]
}

// 7C. Two-Queue Salsa Domain Compiler & StaticCartridgeLinker Job (0 Read RBAC on eval-blind-holdout-vault!)
resource supplyCompilerJob 'Microsoft.App/jobs@2024-03-01' = {
  name: '${envName}-compiler-job'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${idCompiler.id}': {}
    }
  }
  properties: {
    environmentId: acaEnv.id
    configuration: {
      triggerType: enableCompilerKedaScaler ? 'Event' : 'Manual'
      replicaTimeout: 1800
      replicaRetryLimit: 0
      manualTriggerConfig: enableCompilerKedaScaler ? null : {
        parallelism: 1
        replicaCompletionCount: 1
      }
      eventTriggerConfig: enableCompilerKedaScaler ? {
        parallelism: 1
        replicaCompletionCount: 1
        scale: {
          minExecutions: 0
          maxExecutions: 4
          pollingInterval: 30
          rules: [
            {
              name: 'pg16-supply-compiler-keda'
              type: 'postgresql'
              metadata: {
                targetQueryValue: '5'
                activationTargetQueryValue: '0'
                query: 'SELECT public.count_runnable_compiler_outbox_events();'
              }
              auth: [
                {
                  secretRef: 'db-pool-dsn'
                  triggerParameter: 'connection'
                }
              ]
            }
          ]
        }
      } : null
      registries: compilerAcrRegistries
      secrets: concat([
        {
          name: 'db-pool-dsn'
          keyVaultUrl: kvSecretPgPoolDsn.properties.secretUri
          identity: idCompiler.id
        }
        {
          name: 'notary-seed-hex'
          keyVaultUrl: kvSecretNotarySeed.properties.secretUri
          identity: idCompiler.id
        }
      ], compilerContributorSecrets)
    }
    template: {
      containers: [
        {
          name: 'supply-compiler-worker'
          image: containerImage
          command: [
            '/usr/bin/tini'
            '--'
            'python'
            '-m'
            'src.adapters.driving.workers.catalog_compiler_worker'
            '--drain-and-exit'
          ]
          resources: {
            cpu: json('1.0')
            memory: '2Gi'
          }
          env: concat([
            { name: 'APP_ENV', value: 'stage2_azure' }
            { name: 'BUILD_GIT_SHA', value: buildGitSha }
            { name: 'AZURE_CLIENT_ID', value: idCompiler.properties.clientId }
            { name: 'PG_POOL_MIN_SIZE', value: '0' }
            { name: 'PG_POOL_MAX_SIZE', value: '3' }
            { name: 'DATABASE_POOL_DSN', secretRef: 'db-pool-dsn' }
            { name: 'NOTARY_ED25519_SEED_HEX', secretRef: 'notary-seed-hex' }
            { name: 'NOTARY_KEY_ROLE_SCOPE', value: 'WORKBENCH_GOVERNANCE' }
            { name: 'AZURE_STORAGE_INTERNAL_ENDPOINT', value: blobEndpointHttps }
            { name: 'AZURE_FOUNDRY_SUPPLY_ENDPOINT', value: azureFoundrySupplyEndpoint }
            { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appInsights.properties.ConnectionString }
          ], compilerContributorEnv)
        }
      ]
    }
  }
  dependsOn: [
    cSanitized
    cCache
    cTemplates
    acrPullCompiler
    kvReadCompiler
  ]
}

// 7C-2. Demand-Side RFQ Co-Pilot & Outbox Worker Job (1.0 vCPU / 2Gi, PG_POOL_MAX_SIZE=3, 0 Holdout RBAC!)
resource demandRfqJob 'Microsoft.App/jobs@2024-03-01' = {
  name: '${envName}-demand-rfq-job'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${idDemandRfq.id}': {}
    }
  }
  properties: {
    environmentId: acaEnv.id
    configuration: {
      triggerType: enableDemandRfqKedaScaler ? 'Event' : 'Manual'
      replicaTimeout: 1800
      replicaRetryLimit: 0
      manualTriggerConfig: enableDemandRfqKedaScaler ? null : {
        parallelism: 1
        replicaCompletionCount: 1
      }
      eventTriggerConfig: enableDemandRfqKedaScaler ? {
        parallelism: 1
        replicaCompletionCount: 1
        scale: {
          minExecutions: 0
          maxExecutions: 4
          pollingInterval: 30
          rules: [
            {
              name: 'pg16-demand-rfq-keda'
              type: 'postgresql'
              metadata: {
                targetQueryValue: '1'
                activationTargetQueryValue: '0'
                query: 'SELECT public.count_runnable_demand_rfq_work_items();'
              }
              auth: [
                {
                  secretRef: 'db-pool-dsn'
                  triggerParameter: 'connection'
                }
              ]
            }
          ]
        }
      } : null
      registries: demandRfqAcrRegistries
      secrets: concat([
        {
          name: 'db-pool-dsn'
          keyVaultUrl: kvSecretPgPoolDsn.properties.secretUri
          identity: idDemandRfq.id
        }
        {
          name: 'notary-seed-hex'
          keyVaultUrl: kvSecretNotarySeed.properties.secretUri
          identity: idDemandRfq.id
        }
      ], demandRfqContributorSecrets)
    }
    template: {
      containers: [
        {
          name: 'demand-rfq-worker'
          image: containerImage
          command: [
            '/usr/bin/tini'
            '--'
            'python'
            '-m'
            'src.adapters.driving.workers.demand_rfq_worker'
            '--drain-and-exit'
          ]
          resources: {
            cpu: json('1.0')
            memory: '2Gi'
          }
          env: concat([
            { name: 'APP_ENV', value: 'stage2_azure' }
            { name: 'BUILD_GIT_SHA', value: buildGitSha }
            { name: 'AZURE_CLIENT_ID', value: idDemandRfq.properties.clientId }
            { name: 'PG_POOL_MIN_SIZE', value: '0' }
            { name: 'PG_POOL_MAX_SIZE', value: '3' }
            { name: 'DATABASE_POOL_DSN', secretRef: 'db-pool-dsn' }
            { name: 'NOTARY_ED25519_SEED_HEX', secretRef: 'notary-seed-hex' }
            { name: 'NOTARY_KEY_ROLE_SCOPE', value: 'WORKBENCH_GOVERNANCE' }
            { name: 'AZURE_STORAGE_INTERNAL_ENDPOINT', value: blobEndpointHttps }
            { name: 'AZURE_DOC_INTELLIGENCE_ENDPOINT', value: docIntelligence.properties.endpoint }
            { name: 'AZURE_FOUNDRY_DEMAND_ENDPOINT', value: azureFoundryDemandEndpoint }
            { name: 'AZURE_BLOB_CONTAINER_DEMAND_QUARANTINE', value: cDemandQuarantine.name }
            { name: 'AZURE_BLOB_CONTAINER_DEMAND_SANITIZED', value: cDemandSanitized.name }
            { name: 'AZURE_BLOB_CONTAINER_DEMAND_OFFERS', value: cDemandIssuedWormOffers.name }
            { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appInsights.properties.ConnectionString }
          ], demandRfqContributorEnv)
        }
      ]
    }
  }
  dependsOn: [
    cSanitized
    cTemplates
    acrPullDemandRfq
    kvReadDemandRfq
    docIntelUserDemandRfq
    rbacDelegatorDemandRfq
    rbacDemandRfqQuarantine
    rbacDemandRfqSanitized
    rbacDemandRfqOffers
    rbacDemandRfqReadSupplySanitized
    rbacDemandRfqReadTemplates
  ]
}

// 7D. Airlocked Blind-Holdout Canary Job (Dedicated idCanaryHoldout Identity — Exclusive Holdout Reader!)
resource canaryEvalJob 'Microsoft.App/jobs@2024-03-01' = {
  name: '${envName}-canary-job'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${idCanaryHoldout.id}': {}
    }
  }
  properties: {
    environmentId: acaEnv.id
    configuration: {
      triggerType: 'Manual'
      replicaTimeout: 900
      replicaRetryLimit: 0
      manualTriggerConfig: {
        parallelism: 2
        replicaCompletionCount: 1
      }
      registries: canaryAcrRegistries
      secrets: concat([
        {
          name: 'db-pool-dsn'
          keyVaultUrl: kvCanarySecretPgPoolDsn.properties.secretUri
          identity: idCanaryHoldout.id
        }
        {
          name: 'canary-notary-seed-hex'
          keyVaultUrl: kvCanarySecretNotarySeed.properties.secretUri
          identity: idCanaryHoldout.id
        }
      ], canaryContributorSecrets)
    }
    template: {
      containers: [
        {
          name: 'canary-eval-worker'
          image: containerImage
          command: [
            '/usr/bin/tini'
            '--'
            'python'
            '-m'
            'src.adapters.driving.workers.canary_eval_worker'
            '--worker-mode'
            'all'
          ]
          resources: {
            cpu: json('1.0')
            memory: '2Gi'
          }
          env: concat([
            { name: 'APP_ENV', value: 'stage2_azure' }
            { name: 'BUILD_GIT_SHA', value: buildGitSha }
            { name: 'EVAL_EXECUTION_MODE', value: 'RELEASE_GATE' }
            { name: 'DEMAND_UAT_AIRLOCK_ENABLED', value: 'true' }
            { name: 'AZURE_CLIENT_ID', value: idCanaryHoldout.properties.clientId }
            { name: 'PG_POOL_MIN_SIZE', value: '0' }
            { name: 'PG_POOL_MAX_SIZE', value: '2' }
            { name: 'DATABASE_POOL_DSN', secretRef: 'db-pool-dsn' }
            { name: 'NOTARY_ED25519_SEED_HEX', secretRef: 'canary-notary-seed-hex' }
            { name: 'NOTARY_KEY_ROLE_SCOPE', value: 'CANARY_HOLDOUT_VERIFIER' }
            { name: 'AZURE_STORAGE_INTERNAL_ENDPOINT', value: blobEndpointHttps }
            { name: 'AZURE_FOUNDRY_SUPPLY_ENDPOINT', value: azureFoundrySupplyEndpoint }
            { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appInsights.properties.ConnectionString }
          ], canaryTargetTenantEnv, canaryContributorEnv)
        }
      ]
    }
  }
  dependsOn: [
    cBlindHoldout
    cDev55
    cTemplates
    acrPullCanary
    kvReadCanary
    rbacCanaryHoldout
    rbacCanaryDev55
  ]
}

// =============================================================================
// 7E. LEAST-PRIVILEGE DIRECT JOB-START WAKEUP RBAC (`Q-SS-37` SupplyJobStartOperator)
// =============================================================================
// Grants `idWorkbenchSupply` ONLY `Microsoft.App/jobs/start/action` on `supplyIngestionJob`, `supplyCompilerJob`, `canaryEvalJob` & `demandRfqJob`
// while explicitly denying `Microsoft.App/jobs/write` (zero container image / env / command tampering!).
resource supplyJobStartOperatorRole 'Microsoft.Authorization/roleDefinitions@2022-04-01' = if (deployRoleAssignments) {
  name: guid(resourceGroup().id, envName, 'SupplyJobStartOperator')
  scope: resourceGroup()
  properties: {
    roleName: '${envName}-SupplyJobStartOperator-${uniqueSuffix}'
    description: 'Least-privilege Q-SS-37 direct ACA job wakeup operator (start action only; jobs/write explicitly denied).'
    type: 'CustomRole'
    permissions: [
      {
        actions: [
          'Microsoft.App/jobs/start/action'
          'Microsoft.App/jobs/read'
        ]
        notActions: [
          'Microsoft.App/jobs/write'
          'Microsoft.App/jobs/delete'
        ]
        dataActions: []
        notDataActions: []
      }
    ]
    assignableScopes: [
      resourceGroup().id
    ]
  }
}

resource rbacWorkbenchStartIngestionJob 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(supplyIngestionJob.id, idWorkbenchSupply.id, 'SupplyJobStartOperator')
  scope: supplyIngestionJob
  properties: {
    roleDefinitionId: supplyJobStartOperatorRole.id
    principalId: idWorkbenchSupply.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacWorkbenchStartCompilerJob 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(supplyCompilerJob.id, idWorkbenchSupply.id, 'SupplyJobStartOperator')
  scope: supplyCompilerJob
  properties: {
    roleDefinitionId: supplyJobStartOperatorRole.id
    principalId: idWorkbenchSupply.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacWorkbenchStartCanaryJob 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(canaryEvalJob.id, idWorkbenchSupply.id, 'SupplyJobStartOperator')
  scope: canaryEvalJob
  properties: {
    roleDefinitionId: supplyJobStartOperatorRole.id
    principalId: idWorkbenchSupply.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource rbacWorkbenchStartDemandRfqJob 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(demandRfqJob.id, idWorkbenchSupply.id, 'SupplyJobStartOperator')
  scope: demandRfqJob
  properties: {
    roleDefinitionId: supplyJobStartOperatorRole.id
    principalId: idWorkbenchSupply.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// =============================================================================
// 8. OUTPUTS (Consumed by AZ-1 Setup Verification & GitHub OIDC CI/CD)
// =============================================================================
output recommendedHnswProductionPgSkuOut string = recommendedHnswProductionPgSku
output workbenchHttpsUrl string = 'https://${workbenchGateway.properties.configuration.ingress.fqdn}'
output acrName string = acr.name
output acrLoginServer string = acr.properties.loginServer
output postgresFqdn string = postgresServer.properties.fullyQualifiedDomainName
output blobAccountName string = blobStorage.name
output keyVaultUri string = keyVault.properties.vaultUri
output canaryKeyVaultUri string = keyVaultCanaryHoldout.properties.vaultUri
output migratorKeyVaultUri string = keyVaultMigrator.properties.vaultUri
output docIntelligenceEndpoint string = docIntelligence.properties.endpoint
output idWorkbenchSupplyPrincipalId string = idWorkbenchSupply.properties.principalId
output idSupplyIngestionPrincipalId string = idSupplyIngestion.properties.principalId
output idCompilerPrincipalId string = idCompiler.properties.principalId
output idCanaryHoldoutPrincipalId string = idCanaryHoldout.properties.principalId
output evalBlindHoldoutContainerResourceId string = cBlindHoldout.id
output idDemandRfqPrincipalId string = idDemandRfq.properties.principalId
output idDemandRfqClientId string = idDemandRfq.properties.clientId
output idMigratorPrincipalId string = idMigrator.properties.principalId
output demandRfqJobResourceId string = demandRfqJob.id
