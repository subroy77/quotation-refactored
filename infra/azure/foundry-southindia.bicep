// =============================================================================
// Split-India Azure AI Foundry Topology & 5-Identity Bulkhead
// (Q-SS-21 Branch 21C+ / CLASH-08 / SEC-05 / CL3-08)
// =============================================================================
// Geography & IAM Bulkhead Lock:
//   - Compute/DB/Blob stay in `centralindia` (`Pune`).
//   - Foundry accounts deploy in `southindia` (`Chennai`),
//     physically separating `75%` Live Demand & Steward Copilot TPM (`id-workbench-supply` ONLY)
//     from `25%` Background Supply Compilation TPM (`id-supply-ingestion`, `id-compiler`, `id-canary-holdout` ONLY —
//     ZERO cross-grant of `id-workbench-supply` onto the `25%` background pool!).
// Data residency (decided 2026-12-17: global processing is acceptable):
//   - The accounts are in India, but the GPT-4.1, GPT-4.1-mini and GPT-5-mini deployments use the
//     `GlobalStandard` SKU, so their prompts and completions may be processed outside India.
//   - Only the `Standard` deployments (gpt-4o critic, text-embedding-3-large) are processed in-region.
// =============================================================================

@description('Environment prefix matching centralindia container-apps.bicep')
param envName string = 'quotation-engine-v1'

@description('Foundry account location (Chennai). GlobalStandard deployments may process data outside this region.')
param foundryLocation string = 'southindia'

@description('Principal ID of id-workbench-supply (Demand Live & Copilot 75% Pool ONLY)')
param principalIdWorkbenchSupply string

@description('Principal ID of id-supply-ingestion provisioned by container-apps.bicep (Supply Batch 25% Pool ONLY)')
param principalIdSupplyIngestion string

@description('Principal ID of id-compiler (Supply Batch 25% Pool ONLY)')
param principalIdCompiler string

@description('Principal ID of id-canary-holdout (Supply Batch 25% Pool for Mode B2 lift)')
param principalIdCanaryHoldout string

@description('Principal ID of id-demand-rfq (Demand Live 75% Pool ONLY; ZERO access on foundrySupplyBatch)')
param principalIdDemandRfq string

@description('Standard TPM capacity (in thousands) for orthogonal Demand Live Critic deployment (gpt-4o)')
param demandCriticCapacity int = 45

@description('Whether to attach Cognitive Services OpenAI User RBAC assignments')
param deployRoleAssignments bool = true

var cognitiveServicesOpenAiUserGuid = '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'

// 2A. Demand-Live & Steward-Copilot 75% Quota Account (`southindia` account — ZERO background batch job access!)
resource foundryDemandLive 'Microsoft.CognitiveServices/accounts@2024-10-01' = {
  name: '${replace(envName, '-', '')}fdydemand75'
  location: foundryLocation
  kind: 'AIServices'
  sku: {
    name: 'S0'
  }
  properties: {
    customSubDomainName: '${envName}-foundry-demand-live'
    publicNetworkAccess: 'Enabled'
    disableLocalAuth: true
  }
}

resource depDemandLiveGpt41Mini 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: foundryDemandLive
  name: 'dep-demand-live-gpt41-mini-southindia'
  sku: {
    name: 'GlobalStandard'
    capacity: 150
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'gpt-4.1-mini'
      version: '2025-04-14'
    }
  }
}

resource depDemandLiveGpt41 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: foundryDemandLive
  name: 'dep-demand-live-gpt41-southindia'
  dependsOn: [depDemandLiveGpt41Mini]
  sku: {
    name: 'GlobalStandard'
    capacity: 90
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'gpt-4.1'
      version: '2025-04-14'
    }
  }
}

resource depDemandLiveEmbed3Large 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: foundryDemandLive
  name: 'dep-demand-live-embed3l-1536-southindia'
  dependsOn: [depDemandLiveGpt41]
  sku: {
    name: 'Standard'
    capacity: 225
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'text-embedding-3-large'
      version: '1'
    }
  }
}

resource depDemandLiveCritic 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: foundryDemandLive
  name: 'dep-demand-live-critic-southindia'
  sku: {
    name: 'Standard'
    capacity: demandCriticCapacity
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'gpt-4o'
      version: '2024-11-20'
    }
    raiPolicyName: 'Microsoft.DefaultV2'
  }
  dependsOn: [
    depDemandLiveEmbed3Large
  ]
}

// 2B. Supply-Batch 25% Quota Account (`southindia` account — Background Agents 1..6 ONLY; ZERO id-workbench-supply access!)
resource foundrySupplyBatch 'Microsoft.CognitiveServices/accounts@2024-10-01' = {
  name: '${replace(envName, '-', '')}fdysupply25'
  location: foundryLocation
  kind: 'AIServices'
  sku: {
    name: 'S0'
  }
  properties: {
    customSubDomainName: '${envName}-foundry-supply-batch'
    publicNetworkAccess: 'Enabled'
    disableLocalAuth: true
  }
}

resource depSupplyBatchGpt41Mini 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: foundrySupplyBatch
  name: 'dep-supply-batch-gpt41-mini-southindia'
  sku: {
    name: 'GlobalStandard'
    capacity: 50
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'gpt-4.1-mini'
      version: '2025-04-14'
    }
  }
}

resource depSupplyBatchGpt41 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: foundrySupplyBatch
  name: 'dep-supply-batch-gpt41-southindia'
  dependsOn: [depSupplyBatchGpt41Mini]
  sku: {
    name: 'GlobalStandard'
    capacity: 30
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'gpt-4.1'
      version: '2025-04-14'
    }
  }
}

// The deployment name says o4-mini for historical reasons; the model deployed is gpt-5-mini.
// The name is kept because the model router binds to it (`foundry_model_router_adapter.py`),
// and renaming a deployment deletes and recreates it.
resource depSupplyBatchO4Mini 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: foundrySupplyBatch
  name: 'dep-supply-batch-o4-mini-southindia'
  dependsOn: [depSupplyBatchGpt41]
  sku: {
    name: 'GlobalStandard'
    capacity: 25
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'gpt-5-mini'
      version: '2025-08-07'
    }
  }
}

resource depSupplyBatchCritic 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: foundrySupplyBatch
  name: 'dep-supply-batch-critic-southindia'
  dependsOn: [depSupplyBatchO4Mini]
  sku: {
    name: 'Standard'
    capacity: 25
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'gpt-4o'
      version: '2024-11-20'
    }
  }
}

resource depSupplyBatchEmbed3Large 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: foundrySupplyBatch
  name: 'dep-supply-batch-embed3l-1536-southindia'
  dependsOn: [depSupplyBatchCritic]
  sku: {
    name: 'Standard'
    capacity: 75
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'text-embedding-3-large'
      version: '1'
    }
  }
}

// 3. Strict 75% vs 25% Pool Least-Privilege RBAC Bulkheads (`SEC-05` / `CL3-08` #44, #115):
//    - id-workbench-supply is scoped EXCLUSIVELY to foundryDemandLive (75% Live Demand & Steward Copilot pool).
//    - Legacy rbacWorkbenchStewardCopilotSupplyBatch cross-grant retired: ZERO id-workbench-supply RBAC on foundrySupplyBatch!
//    - id-supply-ingestion, id-compiler, and id-canary-holdout are scoped EXCLUSIVELY to foundrySupplyBatch (25% background pool).
resource rbacWorkbenchDemandLive 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(foundryDemandLive.id, principalIdWorkbenchSupply, cognitiveServicesOpenAiUserGuid)
  scope: foundryDemandLive
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', cognitiveServicesOpenAiUserGuid)
    principalId: principalIdWorkbenchSupply
    principalType: 'ServicePrincipal'
  }
}

resource rbacDemandRfqDemandLive 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(foundryDemandLive.id, principalIdDemandRfq, cognitiveServicesOpenAiUserGuid)
  scope: foundryDemandLive
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', cognitiveServicesOpenAiUserGuid)
    principalId: principalIdDemandRfq
    principalType: 'ServicePrincipal'
  }
}

resource rbacIngestionSupplyBatch 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(foundrySupplyBatch.id, principalIdSupplyIngestion, cognitiveServicesOpenAiUserGuid)
  scope: foundrySupplyBatch
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', cognitiveServicesOpenAiUserGuid)
    principalId: principalIdSupplyIngestion
    principalType: 'ServicePrincipal'
  }
}

resource rbacCompilerSupplyBatch 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(foundrySupplyBatch.id, principalIdCompiler, cognitiveServicesOpenAiUserGuid)
  scope: foundrySupplyBatch
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', cognitiveServicesOpenAiUserGuid)
    principalId: principalIdCompiler
    principalType: 'ServicePrincipal'
  }
}

resource rbacCanarySupplyBatch 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployRoleAssignments) {
  name: guid(foundrySupplyBatch.id, principalIdCanaryHoldout, cognitiveServicesOpenAiUserGuid)
  scope: foundrySupplyBatch
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', cognitiveServicesOpenAiUserGuid)
    principalId: principalIdCanaryHoldout
    principalType: 'ServicePrincipal'
  }
}

output demandLiveFoundryEndpoint string = foundryDemandLive.properties.endpoint
output supplyBatchFoundryEndpoint string = foundrySupplyBatch.properties.endpoint
output demandLiveCriticDeploymentName string = depDemandLiveCritic.name
