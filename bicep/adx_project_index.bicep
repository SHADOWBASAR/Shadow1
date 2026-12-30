// SHADOW project index: Azure Data Explorer cluster and ReadWrite database.
// Deployment is reserved for an authorized infrastructure owner; this file performs no action by itself.
targetScope = 'resourceGroup'

param location string = resourceGroup().location

@minLength(3)
@maxLength(22)
param clusterName string = 'shadow${uniqueString(resourceGroup().id)}'

param databaseName string = 'shadow_project_index'

@allowed([
  'Dev(No SLA)_Standard_E2a_v4'
  'Standard_E2a_v4'
  'Standard_E4a_v4'
  'Standard_E2ads_v5'
  'Standard_E4ads_v5'
])
param skuName string = 'Dev(No SLA)_Standard_E2a_v4'

@allowed([
  'Basic'
  'Standard'
])
param skuTier string = 'Basic'

@minValue(1)
@maxValue(10)
param capacity int = 1

param enableAutoStop bool = true

@allowed([
  'Enabled'
  'Disabled'
])
param publicNetworkAccess string = 'Enabled'

param allowedIpRangeList array = []
param softDeletePeriod string = 'P30D'
param hotCachePeriod string = 'P7D'

param tags object = {
  project: 'SHADOW'
  component: 'adx-project-index'
  managedBy: 'Bicep'
}

resource cluster 'Microsoft.Kusto/clusters@2024-04-13' = {
  name: toLower(clusterName)
  location: location
  tags: tags
  identity: {
    type: 'SystemAssigned'
  }
  sku: {
    name: skuName
    tier: skuTier
    capacity: capacity
  }
  properties: {
    enableAutoStop: enableAutoStop
    enableDiskEncryption: true
    enablePurge: false
    enableStreamingIngest: false
    publicNetworkAccess: publicNetworkAccess
    allowedIpRangeList: allowedIpRangeList
  }
}

resource database 'Microsoft.Kusto/clusters/databases@2024-04-13' = {
  parent: cluster
  name: databaseName
  location: location
  kind: 'ReadWrite'
  properties: {
    softDeletePeriod: softDeletePeriod
    hotCachePeriod: hotCachePeriod
  }
}

output clusterName string = cluster.name
output clusterUri string = cluster.properties.uri
output ingestionUri string = cluster.properties.dataIngestionUri
output clusterPrincipalId string = cluster.identity.principalId
output databaseName string = database.name
output databaseResourceId string = database.id
