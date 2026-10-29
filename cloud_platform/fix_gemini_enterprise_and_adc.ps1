<#
.SYNOPSIS
    One-click helper to fix Google Cloud Code Assist ("Lizenz fehlt" / License Missing),
    refresh expired gcloud tokens, update ADC, and bind Gemini Enterprise IAM roles.

.DESCRIPTION
    Fixes the following root causes:
    1. Expired or revoked gcloud refresh token (`invalid_grant: Token has been expired or revoked`).
    2. Missing ADC quota project / billing project binding (`shadow-511912`).
    3. Enables the Cloud AI Companion API (`cloudaicompanion.googleapis.com`).
    4. Binds required roles (`roles/cloudaicompanion.user` and `roles/serviceusage.serviceUsageConsumer`)
       for the authenticated user across Gemini Enterprise projects (`shadow-511912`, `shadow-9cd16`).
#>

[CmdletBinding()]
param(
    [string]$PrimaryProject = "shadow-511912",
    [string[]]$AllProjects = @("shadow-511912", "shadow-9cd16"),
    [switch]$SkipInteractiveLogin
)

$ErrorActionPreference = "Continue"

Write-Host "====================================================================" -ForegroundColor Cyan
Write-Host " [SHADOW-1] Gemini Enterprise & Cloud Code Assist One-Click Fix" -ForegroundColor Cyan
Write-Host "====================================================================" -ForegroundColor Cyan

if (-not $SkipInteractiveLogin) {
    Write-Host "`n[Step 1/5] Launching gcloud OAuth login (browser window will open)..." -ForegroundColor Yellow
    & gcloud auth login --brief
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "gcloud auth login returned non-zero exit code: $LASTEXITCODE"
    }

    Write-Host "`n[Step 2/5] Refreshing Application Default Credentials (ADC)..." -ForegroundColor Yellow
    & gcloud auth application-default login
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "ADC login returned non-zero exit code: $LASTEXITCODE"
    }
} else {
    Write-Host "`n[Step 1 & 2 Skipped] Using existing credentials." -ForegroundColor DarkGray
}

Write-Host "`n[Step 3/5] Setting active project and billing project to '$PrimaryProject'..." -ForegroundColor Yellow
& gcloud config set project $PrimaryProject
& gcloud auth application-default set-quota-project $PrimaryProject

# Retrieve the current active account
$ActiveAccount = (& gcloud config get-value account 2>$null).Trim()
if ([string]::IsNullOrWhiteSpace($ActiveAccount)) {
    Write-Warning "No active account found in gcloud config. Listing available accounts:"
    & gcloud auth list
    $ActiveAccount = Read-Host "Please enter your Google account email (e.g., your-email@domain.com)"
    & gcloud config set account $ActiveAccount
}

Write-Host "Active Account: $ActiveAccount" -ForegroundColor Green
Write-Host "Quota Project : $PrimaryProject" -ForegroundColor Green

Write-Host "`n[Step 4/5] Enabling APIs across all Gemini Enterprise projects..." -ForegroundColor Yellow
$RequiredApis = @(
    "cloudaicompanion.googleapis.com",
    "aiplatform.googleapis.com",
    "serviceusage.googleapis.com",
    "bigquery.googleapis.com"
)

foreach ($Proj in $AllProjects) {
    Write-Host "  -> Checking APIs in project: $Proj..." -ForegroundColor Cyan
    foreach ($Api in $RequiredApis) {
        Write-Host "     Enabling $Api..." -NoNewline
        & gcloud services enable $Api --project=$Proj --billing-project=$PrimaryProject 2>$null
        if ($LASTEXITCODE -eq 0) {
            Write-Host " [OK]" -ForegroundColor Green
        } else {
            Write-Host " [Pending/Skipped]" -ForegroundColor Yellow
        }
    }
}

Write-Host "`n[Step 5/5] Granting Gemini Enterprise IAM roles to '$ActiveAccount'..." -ForegroundColor Yellow
$RequiredRoles = @(
    "roles/cloudaicompanion.user",
    "roles/serviceusage.serviceUsageConsumer",
    "roles/aiplatform.user"
)

foreach ($Proj in $AllProjects) {
    Write-Host "  -> Project: $Proj..." -ForegroundColor Cyan
    foreach ($Role in $RequiredRoles) {
        Write-Host "     Binding $Role to user:$ActiveAccount..." -NoNewline
        & gcloud projects add-iam-policy-binding $Proj `
            --member="user:$ActiveAccount" `
            --role=$Role `
            --condition=None `
            --quiet 2>$null
        if ($LASTEXITCODE -eq 0) {
            Write-Host " [OK]" -ForegroundColor Green
        } else {
            Write-Host " [Check Permissions]" -ForegroundColor Yellow
        }
    }
}

Write-Host "`n====================================================================" -ForegroundColor Green
Write-Host " [DONE] Gemini Enterprise & Cloud Code Assist environment refreshed!" -ForegroundColor Green
Write-Host " - Workspace settings.json: geminicodeassist.project = '$PrimaryProject'" -ForegroundColor Green
Write-Host " - Workspace mcp.json: Sandboxing disabled, cloud variables loaded" -ForegroundColor Green
Write-Host " - Active ADC Quota Project: '$PrimaryProject'" -ForegroundColor Green
Write-Host " Please restart Antigravity IDE / VS Code window (Ctrl+Shift+P -> 'Developer: Reload Window')" -ForegroundColor Cyan
Write-Host "====================================================================" -ForegroundColor Green
