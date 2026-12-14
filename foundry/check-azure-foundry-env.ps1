# Offline environment contract check for SHADOW Foundry wiring.
# Default behavior is dry-run/local-only. It does not call Azure, Foundry, Cosmos,
# OpenClaw, graph databases or local services. It prints variable names and status only.
[CmdletBinding()]
param(
    [ValidateSet('dev','staging','prod-ro')]
    [string]$Profile = 'dev',
    [switch]$Strict
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$expectedRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if ($root -ne $expectedRoot) {
    throw 'WORKSPACE_ROOT_STATUS unexpected'
}

function Get-EnvStatus {
    param([Parameter(Mandatory=$true)][string]$Name)
    $value = [Environment]::GetEnvironmentVariable($Name, 'Process')
    if ([string]::IsNullOrWhiteSpace($value)) { return 'MISSING' }
    return 'SET'
}

function Write-StatusLine {
    param(
        [Parameter(Mandatory=$true)][string]$Name,
        [Parameter(Mandatory=$true)][string]$Status
    )
    Write-Output ("{0}={1}" -f $Name, $Status)
}

$profilePrefix = switch ($Profile) {
    'dev' { 'FOUNDRY_DEV' }
    'staging' { 'FOUNDRY_STAGING' }
    'prod-ro' { 'FOUNDRY_PROD_RO' }
}

$required = @(
    'COSMOS_ENDPOINT',
    'COSMOS_DATABASE',
    'COSMOS_CONTAINER',
    "$profilePrefix`_PROJECT_ENDPOINT",
    "$profilePrefix`_SUBSCRIPTION_ID",
    "$profilePrefix`_SEARCH_CONNECTION_ID",
    "$profilePrefix`_WIKI_INDEX",
    "$profilePrefix`_SECURITY_ADRS_INDEX",
    "$profilePrefix`_ELASTIC_CONNECTION_ID"
)

if ($Profile -ne 'prod-ro') {
    $required += @(
        "$profilePrefix`_A2A_CONNECTION_ID",
        "$profilePrefix`_OPENCLAW_A2A_ORIGIN"
    )
}

$optional = @(
    'OPENCLAW_A2A_ORIGIN',
    'OPENCLAW_COORDINATOR_ID',
    'OPENCLAW_A2A_CALLER_TOKEN',
    'FOUNDRY_TOOLBOX_DEV_URL',
    'FOUNDRY_TOOLBOX_DEV_TOKEN',
    'FOUNDRY_TOOLBOX_PROD_RO_URL',
    'FOUNDRY_TOOLBOX_PROD_RO_TOKEN',
    'ELASTIC_KIBANA_URL',
    'ELASTIC_MCP_API_KEY',
    'AZURE_FOUNDRY_ENDPOINT',
    'AZURE_FOUNDRY_MODEL',
    'AZURE_FOUNDRY_API_KEY',
    'KUSTO_TOKEN_RESOURCE'
)
$optional += @(Get-ChildItem Env: | Where-Object Name -Match '^(AZURE_FOUNDRY_|ELASTIC_|KUSTO_)' | ForEach-Object Name)

Write-Output 'MODE=DRY_RUN_OFFLINE'
Write-Output ("PROFILE={0}" -f $Profile)
Write-Output 'WORKSPACE_ROOT_STATUS=ACTIVE'
Write-Output 'SERVICE_ALTERATION=NONE'
Write-Output 'CLOUD_CALLS=NONE'
Write-Output 'LOCAL_GRAPH_DB_WRITES=NONE'
Write-Output 'GATEWAY_LISTENER_CHECK=NOT_PERFORMED_OFFLINE'

$missing = New-Object System.Collections.Generic.List[string]
foreach ($name in ($required | Sort-Object -Unique)) {
    $status = Get-EnvStatus -Name $name
    if ($status -eq 'MISSING') { $missing.Add($name) }
    Write-StatusLine -Name $name -Status $status
}
foreach ($name in ($optional | Sort-Object -Unique)) {
    Write-StatusLine -Name $name -Status (Get-EnvStatus -Name $name)
}

if ($missing.Count -gt 0) {
    Write-Output 'RESULT=INCOMPLETE_ENV'
    if ($Strict) { exit 1 }
    exit 0
}

Write-Output 'RESULT=ENV_PRESENT'
exit 0
