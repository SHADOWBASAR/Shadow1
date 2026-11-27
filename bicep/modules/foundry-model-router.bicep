@description('Location for Azure AI Foundry Model Router')
param location string = resourceGroup().location

@description('Azure AI Foundry account name')
param accountName string = 'shadow-ai-foundry-${uniqueString(resourceGroup().id)}'

@description('Model deployment name for the 500k TPM Model Router')
param routerDeploymentName string = 'model-router'

@description('TPM capacity allocated to the Model Router deployment')
param routerCapacity int = 500

@allowed([
  'Disabled'
  'Enabled'
])
// Default remains 'Enabled' with parameterized networkAcls so existing callers without a Private Endpoint (e.g. bicep/main.bicep) do not break; pass 'Disabled' or 'Deny' + explicit ACLs in hardened deployments.
@description('Public network access setting (Enabled by default for backward compatibility with callers without Private Endpoints; set Disabled or restrict via networkAcls in hardened deployments)')
param publicNetworkAccess string = 'Enabled'

@allowed([
  'Deny'
  'Allow'
])
@description('Default network ACL action (Allow by default for callers without Private Endpoints; set Deny with allowedIpRules/allowedVirtualNetworkRules in hardened deployments)')
param networkAclDefaultAction string = 'Allow'

@description('Optional CIDR IP rules allowed when networkAcls.defaultAction is Deny')
param allowedIpRules array = []

@description('Optional VNet subnet resource IDs allowed when networkAcls.defaultAction is Deny')
param allowedVirtualNetworkRules array = []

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
    publicNetworkAccess: publicNetworkAccess
    networkAcls: {
      defaultAction: networkAclDefaultAction
      ipRules: allowedIpRules
      virtualNetworkRules: allowedVirtualNetworkRules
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
