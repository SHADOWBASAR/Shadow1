// PKG160-OTLP-TABLE-SCHEMA-ISOLATION: dedicated additive test table with EXACTLY the
// same 14-column schema as ShadowAcceptance_CL in the existing LAW, to isolate the
// schema-match hypothesis against the production table. Existing table/DCR untouched.
targetScope = 'resourceGroup'

@description('Existing Log Analytics workspace (read-only reference).')
param workspaceName string = 'log-shadow-hk-obqlgs7bi4sf2'

@description('Name of the new test table.')
param testTableName string = 'ShadowAcceptanceTest_CL'

resource law 'Microsoft.OperationalInsights/workspaces@2023-09-01' existing = {
  name: workspaceName
}

// The ONE new resource: test table with the production table's exact schema.
resource testTable 'Microsoft.OperationalInsights/workspaces/tables@2022-10-01' = {
  parent: law
  name: testTableName
  properties: {
    schema: {
      name: testTableName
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
    retentionInDays: 7
  }
}

output testTableId string = testTable.id
output testTableName string = testTable.name
