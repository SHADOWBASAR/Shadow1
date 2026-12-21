// Telemetry for CI/CD runs and agents: Log Analytics + Application Insights (workspace-based, Entra auth).
targetScope = 'resourceGroup'

param location string = 'swedencentral'
param workspaceName string = 'shadow-telemetry-law'
param appInsightsName string = 'shadow-telemetry-ai'

resource law 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: workspaceName
  location: location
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

resource appi 'Microsoft.Insights/components@2020-02-02' = {
  name: appInsightsName
  location: location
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
  name: 'shadow-telemetry-dce'
  location: location
  properties: {
    networkAcls: {
      publicNetworkAccess: 'Enabled'
    }
  }
}

output appInsightsId string = appi.id
output appInsightsConnectionString string = appi.properties.ConnectionString
output shadowAcceptanceTableId string = shadowAcceptanceTable.id
output otlpDataCollectionEndpointUrl string = dce.properties.logsIngestion.endpoint
