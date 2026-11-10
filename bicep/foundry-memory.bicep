// Persistent agent memory for Foundry: Cosmos DB (state) + AI Search (Foundry IQ knowledge) + embeddings.
// Free tiers, Entra-only auth (no keys).
targetScope = 'resourceGroup'

param location string = 'swedencentral'
param foundryAccountName string = 'shadow1-resource'
param principalId string
param cosmosName string = 'shadow-memory-cosmos'
param searchName string = 'shadow-memory-search'
param embeddingDeployment string = 'text-embedding-3-small'

resource foundry 'Microsoft.CognitiveServices/accounts@2024-10-01' existing = {
  name: foundryAccountName
}

resource embedding 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: foundry
  name: embeddingDeployment
  sku: {
    name: 'GlobalStandard'
    capacity: 50
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'text-embedding-3-small'
    }
  }
}

resource cosmos 'Microsoft.DocumentDB/databaseAccounts@2024-11-15' = {
  name: cosmosName
  location: location
  kind: 'GlobalDocumentDB'
  properties: {
    databaseAccountOfferType: 'Standard'
    enableFreeTier: true
    disableLocalAuth: true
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

resource db 'Microsoft.DocumentDB/databaseAccounts/sqlDatabases@2024-11-15' = {
  parent: cosmos
  name: 'agent-memory'
  properties: {
    resource: {
      id: 'agent-memory'
    }
    options: {
      throughput: 400
    }
  }
}

var containers = [
  { name: 'progress', pk: '/project' }
  { name: 'sessions', pk: '/agentId' }
  { name: 'decisions', pk: '/project' }
]

resource cosmosContainers 'Microsoft.DocumentDB/databaseAccounts/sqlDatabases/containers@2024-11-15' = [for c in containers: {
  parent: db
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

// Built-in "Cosmos DB Built-in Data Contributor"
resource cosmosRole 'Microsoft.DocumentDB/databaseAccounts/sqlRoleAssignments@2024-11-15' = {
  parent: cosmos
  name: guid(cosmos.id, principalId, 'data-contributor')
  properties: {
    roleDefinitionId: '${cosmos.id}/sqlRoleDefinitions/00000000-0000-0000-0000-000000000002'
    principalId: principalId
    scope: cosmos.id
  }
}

resource search 'Microsoft.Search/searchServices@2024-06-01-preview' = {
  name: searchName
  location: location
  sku: {
    name: 'free'
  }
  properties: {
    replicaCount: 1
    partitionCount: 1
    hostingMode: 'default'
    disableLocalAuth: false
    authOptions: {
      aadOrApiKey: {
        aadAuthFailureMode: 'http401WithBearerChallenge'
      }
    }
  }
}

// Search Service Contributor + Search Index Data Contributor
var searchRoles = [
  '7ca78c08-252a-4471-8644-bb5ff32d4ba0'
  '8ebe5a00-799e-43f5-93ac-243d3dce84a7'
]

resource searchRoleAssignments 'Microsoft.Authorization/roleAssignments@2022-04-01' = [for r in searchRoles: {
  scope: search
  name: guid(search.id, principalId, r)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', r)
    principalId: principalId
    principalType: 'User'
  }
}]

output cosmosEndpoint string = cosmos.properties.documentEndpoint
output searchEndpoint string = 'https://${search.name}.search.windows.net'
output embeddingDeployment string = embedding.name
