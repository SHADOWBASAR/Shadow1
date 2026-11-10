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

output appInsightsId string = appi.id
output appInsightsConnectionString string = appi.properties.ConnectionString
