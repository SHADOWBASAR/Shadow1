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
    'azure-devops-ops' = 'A37E675552C0E3FDBD38FEFD935F9816DFFB6ECC8ED8014411E5B073B04A31CA'
    'cosmos-memory-state-ops' = 'D0A617B045C9E5049CE02530926B6AD78266BF4D3AE5A0072EAF6886A7541B67'
    'cosmosdb-dual-memory' = '13189BA5F3DEE03C32AA09C893EE77A6D65E4539EA74D93D48DBD94D34532F24'
    'elastic-code-search' = '2945755B9384A8495B54A7D96405920EBF14D6CB4B42E3B88D762DB58B465C31'
    'foundry-agent-verify-routine' = '3783FC658F66C0F99FBCDA58FD2B1A67138799FEDEBBF21FA2FDB70AFC591A31'
    'foundry-iq-domain-grounding' = '98FA053EA5D7E0C372EF8BD16CE3D132D4A65F104F249FA5935EDF5C760573C2'
    'foundry-toolbox-lifecycle' = 'CA3A370F6E3A3452938FE2143CD3949451381441A7E01ECE9497672570F37882'
    'github-worktree-sync' = '7378D9D91B5CF67CDFF88F3D8A3FB3176FB4140D7B8104BA58F303DA2A63344D'
    'kusto-kql-analyst' = '3F52BD2FB83422846D64B4D6024EB8E343B2551D0D7F612624981778A9781F44'
}
$agentBindings = @{
    'cosmosdb-dual-memory' = 'shadow-db-cosmos'
    'foundry-iq-domain-grounding' = 'shadow-db-foundry-iq'
    'azure-devops-ops' = 'shadow-azure-devops'
    'github-worktree-sync' = 'shadow-lead-dev'
    'kusto-kql-analyst' = 'shadow-db-kusto'
    'elastic-code-search' = 'shadow-db-elastic'
}
$legacySkills = @(
    'cosmos-memory-state-ops'
    'cosmosdb-dual-memory'
    'foundry-agent-verify-routine'
    'foundry-iq-domain-grounding'
    'foundry-toolbox-lifecycle'
)

$repo = Split-Path -Parent $PSScriptRoot
$source = Join-Path $PSScriptRoot 'skills'
$workspaces = Join-Path $HOME '.openclaw\workspaces'
$catalog = Join-Path $repo 'skills-catalog'
$legacyDestination = if ($Target -eq 'OpenClaw') {
    Join-Path $workspaces 'shadow-coordinator\skills'
} else {
    Join-Path $repo '.agents\skills'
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

function Read-SkillBytes([string]$path) {
    $text = [IO.File]::ReadAllText($path, $utf8).Replace("`r`n", "`n").Replace("`r", "`n")
    return ,($utf8.GetBytes($text))
}

Assert-SafePath $source
$ready = [ordered]@{}
$rejected = $false
try {
    foreach ($directory in Get-ChildItem -LiteralPath $source -Directory -Force) {
        if (-not $approved.Contains($directory.Name)) {
            "SKILL_$($directory.Name)=REJECTED_UNREVIEWED"
            $rejected = $true
        }
    }
    foreach ($name in $approved.Keys) {
        $src = Join-Path $source "$name\SKILL.md"
        Assert-SafePath $src
        if (-not (Test-Path -LiteralPath $src -PathType Leaf)) {
            "SKILL_${name}=REJECTED_MISSING"
            $rejected = $true
            continue
        }
        $bytes = Read-SkillBytes $src
        $digest = [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-', '')
        if ($digest -cne $approved[$name]) {
            "SKILL_${name}=REJECTED_CHANGED"
            $rejected = $true
            continue
        }

        $destinations = [ordered]@{}
        if ($name -in $legacySkills) {
            $destinations.Add('LEGACY', $legacyDestination)
        }
        if ($Target -eq 'OpenClaw' -and $agentBindings.ContainsKey($name)) {
            $agent = $agentBindings[$name]
            $destinations.Add('CATALOG', $catalog)
            $destinations.Add($agent, (Join-Path $workspaces "$agent\skills"))
        }
        foreach ($label in $destinations.Keys) {
            $dst = Join-Path $destinations[$label] "$name\SKILL.md"
            Assert-SafePath $dst
            if (Test-Path -LiteralPath $dst) {
                if ($label -eq 'LEGACY') {
                    "SKILL_${name}=SKIP_EXISTS"
                    continue
                }
                if ((Test-Path -LiteralPath $dst -PathType Leaf) -and
                    [BitConverter]::ToString($sha.ComputeHash((Read-SkillBytes $dst))).Replace('-', '') -ceq $digest) {
                    "SKILL_${name}[${label}]=VERIFIED $dst"
                    continue
                }
                "SKILL_${name}[${label}]=CONFLICT_EXISTS $dst"
                $rejected = $true
                continue
            }
            if ($label -eq 'LEGACY') { "SKILL_${name}=READY" }
            else { "SKILL_${name}[${label}]=READY $dst" }
            $ready.Add($dst, @{ Name = $name; Label = $label; Bytes = $bytes })
        }
    }
} finally { $sha.Dispose() }

if (-not $apply) { 'RESULT=PLAN_ONLY'; if ($rejected) { exit 2 }; exit 0 }
if ($rejected) { 'RESULT=BLOCKED_REJECTED_SKILLS'; exit 2 }

foreach ($file in $ready.Keys) {
    if ($PSCmdlet.ShouldProcess($file, 'Install reviewed skill locally without overwrite')) {
        Assert-SafePath $file
        [void][IO.Directory]::CreateDirectory((Split-Path -Parent $file))
        $entry = $ready[$file]
        $stream = [IO.File]::Open($file, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
        try { $stream.Write($entry.Bytes, 0, $entry.Bytes.Length) } finally { $stream.Dispose() }
        if ($entry.Label -eq 'LEGACY') { "SKILL_$($entry.Name)=COPIED" }
        else { "SKILL_$($entry.Name)[$($entry.Label)]=COPIED $file" }
    }
}
'RESULT=APPLY_LOCAL_ONLY_COMPLETE'
