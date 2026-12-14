# Local, opt-in copy of reviewed SKILL.md files. No cloud or Gateway changes.
[CmdletBinding(SupportsShouldProcess=$true)]
param(
    [ValidateSet('Plan','Apply')][string]$Mode = 'Plan',
    [switch]$DryRun,
    [ValidateSet('OpenClaw','Repository')][string]$Target = 'OpenClaw'
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

# Hashes cover UTF-8 text with LF newlines (platform-neutral; change only after review).
$approved = [ordered]@{
    'cosmos-memory-state-ops' = 'D0A617B045C9E5049CE02530926B6AD78266BF4D3AE5A0072EAF6886A7541B67'
    'cosmosdb-dual-memory' = '2EE7C75EED429FFEA647937E530CFC9CB942244BE1FB50326CE5B1AC6588B08B'
    'foundry-agent-verify-routine' = '3783FC658F66C0F99FBCDA58FD2B1A67138799FEDEBBF21FA2FDB70AFC591A31'
    'foundry-iq-domain-grounding' = '05184BC45F3C0501CB1BFC4D86223999E1EE7B62655F3AC3E3F61E5F69C77C2D'
    'foundry-toolbox-lifecycle' = 'CA3A370F6E3A3452938FE2143CD3949451381441A7E01ECE9497672570F37882'
}
$source = Join-Path $PSScriptRoot 'skills'
$dest = if ($Target -eq 'OpenClaw') {
    Join-Path $HOME '.openclaw\workspaces\shadow-coordinator\skills'
} else {
    Join-Path (Split-Path -Parent $PSScriptRoot) '.agents\skills'
}
$apply = $Mode -eq 'Apply' -and -not $DryRun
$utf8 = [Text.UTF8Encoding]::new($false, $true)
$sha = [Security.Cryptography.SHA256]::Create()

function Assert-SafePath([string]$path) {
    $cursor = [IO.Path]::GetFullPath($path)
    while ($cursor) {
        $entry = Get-Item -LiteralPath $cursor -Force -ErrorAction SilentlyContinue
        if ($entry -and ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'PATH_STATUS=REJECTED_REPARSE_POINT'
        }
        $cursor = Split-Path -LiteralPath $cursor
    }
}
Assert-SafePath $source
Assert-SafePath $dest
$ready = [ordered]@{}
$rejected = $false
try {
    foreach ($skill in Get-ChildItem -LiteralPath $source -Directory -Force | Sort-Object Name) {
        $name = $skill.Name
        $src = Join-Path $skill.FullName 'SKILL.md'
        $dst = Join-Path $dest "$name\SKILL.md"
        if (-not $approved.Contains($name) -or -not (Test-Path -LiteralPath $src -PathType Leaf)) {
            "SKILL_${name}=REJECTED_UNREVIEWED"
            $rejected = $true
            continue
        }
        Assert-SafePath $src
        Assert-SafePath $dst
        $text = [IO.File]::ReadAllText($src, $utf8).Replace("`r`n", "`n").Replace("`r", "`n")
        $bytes = $utf8.GetBytes($text)
        $digest = [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-', '')
        if ($digest -cne $approved[$name]) {
            "SKILL_${name}=REJECTED_CHANGED"
            $rejected = $true
            continue
        }
        if (Test-Path -LiteralPath $dst) { "SKILL_${name}=SKIP_EXISTS"; continue }
        "SKILL_${name}=READY"
        $ready.Add($name, $bytes)
    }
} finally { $sha.Dispose() }
if (-not $apply) { 'RESULT=PLAN_ONLY'; if ($rejected) { exit 2 }; exit 0 }
if ($rejected) { 'RESULT=BLOCKED_REJECTED_SKILLS'; exit 2 }
foreach ($name in $ready.Keys) {
    $file = Join-Path $dest "$name\SKILL.md"
    if ($PSCmdlet.ShouldProcess($file, 'Install reviewed skill locally without overwrite')) {
        Assert-SafePath $file
        [void][IO.Directory]::CreateDirectory((Split-Path -Parent $file))
        $stream = [IO.File]::Open($file, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
        try { $stream.Write($ready[$name], 0, $ready[$name].Length) } finally { $stream.Dispose() }
        "SKILL_${name}=COPIED"
    }
}
'RESULT=APPLY_LOCAL_ONLY_COMPLETE'
