@description('Location for Azure AI Foundry Model Router')
param location string = resourceGroup().location

@description('Azure AI Foundry account name')
param accountName string = 'shadow-ai-foundry-${uniqueString(resourceGroup().id)}'

@description('Model deployment name for the 500k TPM Model Router')
param routerDeploymentName string = 'model-router'

@description('TPM capacity allocated to the Model Router deployment')
param routerCapacity int = 500

resource aiAccount 'Microsoft.CognitiveServices/accounts@2024-10-01' = {
  name: accountName
  location: location
  sku: {
    name: 'S0'
  }
  kind: 'AIServices'
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    customSubDomainName: toLower(accountName)
    publicNetworkAccess: 'Enabled'
    networkAcls: {
      defaultAction: 'Allow'
    }
  }
}

resource modelRouterDeployment 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: aiAccount
  name: routerDeploymentName
  sku: {
    name: 'Standard'
    capacity: routerCapacity
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'gpt-4o'
      version: '2024-08-06'
    }
    versionUpgradeOption: 'OnceNewDefaultVersionAvailable'
  }
}

output accountId string = aiAccount.id
output endpoint string = aiAccount.properties.endpoint
output modelRouterName string = modelRouterDeployment.name
