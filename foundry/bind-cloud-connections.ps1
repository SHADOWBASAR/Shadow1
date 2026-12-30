[CmdletBinding(DefaultParameterSetName = 'DryRun')]
param(
    [ValidateSet('dev', 'staging', 'prod-ro', 'prod')]
    [string]$Profile = 'dev',
    [Parameter(ParameterSetName = 'DryRun')]
    [switch]$DryRun,
    [Parameter(ParameterSetName = 'Render', Mandatory)]
    [switch]$Render,
    [Parameter(ParameterSetName = 'RegistrationPlan', Mandatory)]
    [switch]$RegistrationPlan,
    [Parameter(ParameterSetName = 'Readback', Mandatory)]
    [switch]$Readback,
    [Parameter(ParameterSetName = 'Apply', Mandatory)]
    [switch]$Apply,
    [Parameter(ParameterSetName = 'Apply')]
    [switch]$RegisterMissingIdentityConnections
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$mode = switch ($PSCmdlet.ParameterSetName) {
    'Render' { '--render' }
    'RegistrationPlan' { '--registration-plan' }
    'Readback' { '--readback' }
    'Apply' { '--apply' }
    default { '--dry-run' }
}
$bash = Get-Command bash -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if ($env:OS -eq 'Windows_NT') {
    $git = Get-Command git -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($git) {
        $gitBash = Join-Path (Split-Path (Split-Path $git.Source)) 'bin/bash.exe'
        if (Test-Path -LiteralPath $gitBash -PathType Leaf) {
            $bash = Get-Command $gitBash -CommandType Application
        }
    }
}
if (-not $bash) {
    throw 'Bash is required. On Windows use Git Bash.'
}
$script = (Join-Path $PSScriptRoot 'deploy-foundry-stack.sh').Replace('\', '/')
$hadPython = Test-Path Env:PYTHON
$originalPython = $env:PYTHON
try {
    if ($env:OS -eq 'Windows_NT' -and -not $hadPython) {
        $env:PYTHON = 'python'
    }
    $cliArguments = @($script, $Profile, $mode)
    if ($RegisterMissingIdentityConnections) {
        $cliArguments += '--register-missing-identity-connections'
    }
    & $bash.Source @cliArguments
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
} finally {
    $env:PYTHON = $originalPython
}
