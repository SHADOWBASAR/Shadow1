// Additive SHADOW Cloud Fabric for basar.ersin2@web.de (Subscription 61167f2b-f822-4b41-9d3e-c9f9efa99e4b, RG hk).
// Incremental brownfield deploy ONLY: never modifies or recreates existing shadowvm2, DevTest Lab 'shadow', KeyVault 'shadow5947', or Storage 'ashadow1116'.
// Free-Tier-First & Entra-ID-First: Cosmos DB Free Tier (1000 RU/s, 25 GB), AI Search Free Tier (Foundry IQ), Foundry AIServices (pay-per-token, $0 idle), Log Analytics (1 GB/day cap) + ShadowAcceptance_CL + OTLP DCE.
targetScope = 'resourceGroup'

@description('Primary Azure region for SHADOW Cloud Fabric (defaults to RG location: eastus).')
param location string = resourceGroup().location

@description('Entra ID Object ID (principalId) of the owner granted data-plane RBAC on Foundry, Cosmos DB, and AI Search.')
param ownerPrincipalId string

@description('Azure AI Foundry (AIServices) account name (globally unique).')
param foundryAccountName string = 'foundryshadowhk${uniqueString(resourceGroup().id)}'

@description('Azure AI Foundry default project name.')
param foundryProjectName string = 'shadow-hk-proj'

@description('Embedding deployment name for Foundry IQ vectorization.')
param embeddingDeploymentName string = 'text-embedding-3-small'

@description('Cosmos DB NoSQL account name (globally unique, lowercase).')
param cosmosAccountName string = 'cosmosshadowhk${uniqueString(resourceGroup().id)}'

@description('Azure AI Search (Foundry IQ) service name (globally unique, lowercase).')
param searchServiceName string = 'aisearchshadowhk${uniqueString(resourceGroup().id)}'

@allowed([
  'free'
  'basic'
  'standard'
])
@description('Azure AI Search SKU (default: free = $0/month; upgrade to basic when scaling > 50 MB / 3 indexes).')
param searchSku string = 'free'

@description('Log Analytics Workspace name.')
param logAnalyticsName string = 'log-shadow-hk-${uniqueString(resourceGroup().id)}'

@description('Application Insights component name.')
param appInsightsName string = 'appi-shadow-hk-${uniqueString(resourceGroup().id)}'

@description('Data Collection Endpoint name for direct OTLP ShadowAcceptance_CL ingestion.')
param dceName string = 'dce-shadow-hk-${uniqueString(resourceGroup().id)}'

@description('Common tags for cost tracking and governance.')
param tags object = {
  project: 'SHADOW'
  environment: 'cloud-fabric-hk'
  managedBy: 'Bicep'
  owner: 'basar.ersin2'
}

// 1. Azure AI Foundry (AIServices) + Project + Embedding Deployment
resource foundry 'Microsoft.CognitiveServices/accounts@2025-04-01-preview' = {
  name: toLower(foundryAccountName)
  location: location
  tags: tags
  sku: {
    name: 'S0'
  }
  kind: 'AIServices'
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    allowProjectManagement: true
    customSubDomainName: toLower(foundryAccountName)
    disableLocalAuth: true
    publicNetworkAccess: 'Enabled'
  }
}

resource foundryProject 'Microsoft.CognitiveServices/accounts/projects@2025-04-01-preview' = {
  parent: foundry
  name: foundryProjectName
  location: location
  tags: tags
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    displayName: 'SHADOW Unified AI Foundry Project (hk)'
    description: 'Code/docs indexing, Foundry IQ vector grounding, and SHADOW agent orchestration.'
  }
}

resource embeddingDeployment 'Microsoft.CognitiveServices/accounts/deployments@2025-04-01-preview' = {
  parent: foundry
  name: embeddingDeploymentName
  dependsOn: [
    foundryProject
  ]
  sku: {
    name: 'GlobalStandard'
    capacity: 50
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'text-embedding-3-small'
      version: '1'
    }
  }
}

// Cognitive Services OpenAI User + Azure AI User for owner
var foundryRoles = [
  '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'
  '53ca6127-db72-4b80-b1b0-d745d6d5456d'
]

resource foundryRoleAssignments 'Microsoft.Authorization/roleAssignments@2022-04-01' = [for roleId in foundryRoles: {
  scope: foundry
  name: guid(foundry.id, ownerPrincipalId, roleId)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleId)
    principalId: ownerPrincipalId
    principalType: 'User'
  }
}]

// 2. Azure Cosmos DB (Free Tier, Entra-only, NoSQL containers for SHADOW memory + code index)
resource cosmos 'Microsoft.DocumentDB/databaseAccounts@2024-11-15' = {
  name: toLower(cosmosAccountName)
  location: location
  tags: tags
  kind: 'GlobalDocumentDB'
  properties: {
    databaseAccountOfferType: 'Standard'
    enableFreeTier: true
    disableLocalAuth: true
    publicNetworkAccess: 'Enabled'
    locations: [
      {
        locationName: location
        failoverPriority: 0
      }
    ]
    consistencyPolicy: {
      defaultConsistencyLevel: 'Session'
    }
  }
}

resource cosmosDb 'Microsoft.DocumentDB/databaseAccounts/sqlDatabases@2024-11-15' = {
  parent: cosmos
  name: 'shadow-memory'
  properties: {
    resource: {
      id: 'shadow-memory'
    }
    options: {
      throughput: 400
    }
  }
}

var cosmosContainersSpec = [
  { name: 'progress', pk: '/project' }
  { name: 'sessions', pk: '/agentId' }
  { name: 'decisions', pk: '/project' }
  { name: 'code_symbols', pk: '/repo' }
  { name: 'verified_findings', pk: '/evidenceTier' }
]

resource cosmosContainers 'Microsoft.DocumentDB/databaseAccounts/sqlDatabases/containers@2024-11-15' = [for c in cosmosContainersSpec: {
  parent: cosmosDb
  name: c.name
  properties: {
    resource: {
      id: c.name
      partitionKey: {
        paths: [c.pk]
        kind: 'Hash'
      }
      defaultTtl: -1
    }
  }
}]

// Built-in Cosmos DB Data Contributor for owner
resource cosmosOwnerRole 'Microsoft.DocumentDB/databaseAccounts/sqlRoleAssignments@2024-11-15' = {
  parent: cosmos
  name: guid(cosmos.id, ownerPrincipalId, 'cosmos-data-contributor')
  properties: {
    roleDefinitionId: '${cosmos.id}/sqlRoleDefinitions/00000000-0000-0000-0000-000000000002'
    principalId: ownerPrincipalId
    scope: cosmos.id
  }
}

// 3. Azure AI Search (Foundry IQ — hybrid + vector + semantic search for Shadow1 docs/AST/code/patterns)
resource aiSearch 'Microsoft.Search/searchServices@2024-06-01-preview' = {
  name: toLower(searchServiceName)
  location: location
  tags: tags
  sku: {
    name: searchSku
  }
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    replicaCount: 1
    partitionCount: 1
    hostingMode: 'default'
    publicNetworkAccess: 'enabled'
    disableLocalAuth: true
  }
}

// Search Service Contributor + Search Index Data Contributor for owner & Foundry managed identity
var searchRoles = [
  '7ca78c08-252a-4471-8644-bb5ff32d4ba0'
  '8ebe5a00-799e-43f5-93ac-243d3dce84a7'
]

resource searchOwnerRoles 'Microsoft.Authorization/roleAssignments@2022-04-01' = [for roleId in searchRoles: {
  scope: aiSearch
  name: guid(aiSearch.id, ownerPrincipalId, roleId)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleId)
    principalId: ownerPrincipalId
    principalType: 'User'
  }
}]

resource searchFoundryRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: aiSearch
  name: guid(aiSearch.id, foundry.name, 'search-index-data-reader')
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '1407120a-92aa-4202-b7e9-c0e197c71c8f')
    principalId: foundry.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

// 4. Unified Telemetry (Log Analytics + App Insights + ShadowAcceptance_CL + OTLP DCE)
resource law 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: toLower(logAnalyticsName)
  location: location
  tags: tags
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: 30
    workspaceCapping: {
      dailyQuotaGb: 1
    }
  }
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: toLower(appInsightsName)
  location: location
  tags: tags
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: law.id
    DisableLocalAuth: true
  }
}

resource shadowAcceptanceTable 'Microsoft.OperationalInsights/workspaces/tables@2022-10-01' = {
  parent: law
  name: 'ShadowAcceptance_CL'
  properties: {
    schema: {
      name: 'ShadowAcceptance_CL'
      columns: [
        { name: 'TimeGenerated', type: 'datetime' }
        { name: 'NodeName', type: 'string' }
        { name: 'NodeRole', type: 'string' }
        { name: 'GitCommit', type: 'string' }
        { name: 'RunId', type: 'string' }
        { name: 'ContentDigest', type: 'string' }
        { name: 'HeartbeatAge', type: 'real' }
        { name: 'DataAge', type: 'real' }
        { name: 'ApplyLag', type: 'real' }
        { name: 'FailedUnits', type: 'int' }
        { name: 'SpectralRadiusHat', type: 'real' }
        { name: 'E2TechnicalCount', type: 'int' }
        { name: 'E3Count', type: 'int' }
        { name: 'EvidenceTier', type: 'string' }
      ]
    }
    retentionInDays: 30
  }
}

resource dce 'Microsoft.Insights/dataCollectionEndpoints@2023-03-11' = {
  name: toLower(dceName)
  location: location
  tags: tags
  properties: {
    networkAcls: {
      publicNetworkAccess: 'Enabled'
    }
  }
}

output foundryEndpoint string = foundry.properties.endpoint
output foundryProjectId string = foundryProject.id
output embeddingDeployment string = embeddingDeployment.name
output cosmosEndpoint string = cosmos.properties.documentEndpoint
output aiSearchEndpoint string = 'https://${aiSearch.name}.search.windows.net'
output logAnalyticsWorkspaceId string = law.id
output appInsightsId string = appInsights.id
output otlpDataCollectionEndpointUrl string = dce.properties.logsIngestion.endpoint
