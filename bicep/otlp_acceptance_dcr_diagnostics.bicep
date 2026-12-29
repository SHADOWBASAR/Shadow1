// PKG160-OTLP-V2-DIAGNOSTICS: dedicated additive diagnostic settings for otlp-acceptance-dcr-v2
// to capture the exact KQL transformation error in the DCRLogErrors table of the destination LAW.
// Resource-log category name is 'LogErrors' (read-only verified via diagnosticSettingsCategories).
// Exactly ONE new resource; DCR/DCE/LAW/VM/RBAC untouched.
targetScope = 'resourceGroup'

@description('Existing Data Collection Rule to diagnose (read-only reference).')
param dcrName string = 'otlp-acceptance-dcr-v2'

@description('Existing Log Analytics workspace receiving DCRLogErrors (read-only reference).')
param lawName string = 'log-shadow-hk-obqlgs7bi4sf2'

@description('Name of the dedicated diagnostic setting.')
param diagnosticSettingName string = 'dcrlogerrors-dcr-v2-to-law'

resource dcr 'Microsoft.Insights/dataCollectionRules@2023-03-11' existing = {
  name: dcrName
}

resource law 'Microsoft.OperationalInsights/workspaces@2023-09-01' existing = {
  name: lawName
}

// The ONE new resource: diagnostic settings scoped to the existing DCR.
resource diag 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  scope: dcr
  name: diagnosticSettingName
  properties: {
    workspaceId: law.id
    logs: [
      {
        category: 'LogErrors'
        enabled: true
      }
    ]
  }
}

output diagnosticSettingName string = diag.name
output diagnosedDcrResourceId string = dcr.id
output destinationWorkspaceId string = law.id
