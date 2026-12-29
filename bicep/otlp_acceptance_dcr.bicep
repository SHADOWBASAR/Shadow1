// PKG159-OTLP-DCR-CREATE: dedicated additive Data Collection Rule for ShadowAcceptance_CL
// Logs Ingestion (DCE + DCR immutableId + stream, api-version 2023-01-01).
// References EXISTING DCE and Log Analytics workspace; creates exactly ONE new DCR.
// Stream declaration covers all record fields actually sent by
// scripts/monitoring/shadow_otlp_acceptance_exporter.py; the transform projects away
// the four exporter-only metadata fields (Table, Workspace, TelemetryMode, Status)
// so the output matches the existing LAW table schema exactly.
targetScope = 'resourceGroup'

@description('Azure region of the DCR (must match DCE/LAW region).')
param location string = 'eastus'

@description('Name of the dedicated Data Collection Rule. ACTIVE default is v2 (created WITH the DCE association from creation time). Legacy otlp-acceptance-dcr is kept untouched as rollback reference (F-28).')
param dcrName string = 'otlp-acceptance-dcr-v2'

@description('Existing Data Collection Endpoint (logsIngestion base for the exporter).')
param dataCollectionEndpointName string = 'dce-shadow-hk-obqlgs7bi4sf2'

@description('Existing Log Analytics workspace that owns the ShadowAcceptance_CL table.')
param logAnalyticsWorkspaceName string = 'log-shadow-hk-obqlgs7bi4sf2'

@description('Stream name used in the Logs Ingestion URI (must equal the declaration key below).')
param streamName string = 'Custom-ShadowAcceptance_CL'

@description('Destination stream (Custom-[tableName]) in the Log Analytics workspace; verified via MS Learn: custom tables use Custom-<table>, preflight rejected Microsoft-<table>.')
param outputStream string = 'Custom-ShadowAcceptance_CL'

// Existing DCE (read-only reference; never modified by this deployment).
resource dce 'Microsoft.Insights/dataCollectionEndpoints@2023-03-11' existing = {
  name: dataCollectionEndpointName
}

// Existing Log Analytics workspace (read-only reference; never modified by this deployment).
resource law 'Microsoft.OperationalInsights/workspaces@2023-09-01' existing = {
  name: logAnalyticsWorkspaceName
}

// The ONE new resource of this deployment.
resource dcr 'Microsoft.Insights/dataCollectionRules@2023-03-11' = {
  name: dcrName
  location: location
  properties: {
    // Required association for DCE-based Logs Ingestion (proven by live HTTP 403 on 2026-12-28):
    // the DCR must reference the DCE resource id it is used with.
    dataCollectionEndpointId: dce.id
    streamDeclarations: {
      'Custom-ShadowAcceptance_CL': {
        columns: [
          { name: 'TimeGenerated', type: 'datetime' }
          { name: 'Table', type: 'string' }
          { name: 'Workspace', type: 'string' }
          { name: 'TelemetryMode', type: 'string' }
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
          { name: 'Status', type: 'string' }
        ]
      }
    }
    destinations: {
      logAnalytics: [
        {
          workspaceResourceId: law.id
          name: 'shadow-acceptance-law'
        }
      ]
    }
    dataFlows: [
      {
        streams: [ streamName ]
        destinations: [ 'shadow-acceptance-law' ]
        transformKql: 'source | project TimeGenerated=todatetime(TimeGenerated), NodeName=tostring(NodeName), NodeRole=tostring(NodeRole), GitCommit=tostring(GitCommit), RunId=tostring(RunId), ContentDigest=tostring(ContentDigest), HeartbeatAge=todouble(HeartbeatAge), DataAge=todouble(DataAge), ApplyLag=todouble(ApplyLag), SpectralRadiusHat=todouble(SpectralRadiusHat), FailedUnits=toint(FailedUnits), E2TechnicalCount=toint(E2TechnicalCount), E3Count=toint(E3Count), EvidenceTier=tostring(EvidenceTier)'
        outputStream: outputStream
      }
    ]
  }
}

output dcrName string = dcr.name
output dcrResourceId string = dcr.id
output dcrImmutableId string = dcr.properties.immutableId
output streamName string = streamName
output logsIngestionUri string = dce.properties.logsIngestion.endpoint
output destinationWorkspaceId string = law.id
