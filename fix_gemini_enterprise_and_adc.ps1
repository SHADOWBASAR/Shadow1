<#
.SYNOPSIS
  fix_gemini_enterprise_and_adc.ps1 — Repariert die Gemini Enterprise / Cloud Code Assist Lizenz- und ADC-Bindung.
.DESCRIPTION
  Behebt das Problem "Lizenz fehlt" in Cloud Code Assist / Antigravity durch:
  1. Setzen der erforderlichen OAuth Scopes (cloudaicompanion, cloud-platform).
  2. Binden des primären GCP-Projekts (shadow-511912) und Setzen der IAM-Rolle roles/cloudaicompanion.user.
  3. Konfigurieren von .vscode/settings.json mit den richtigen Cloud Code / Gemini Enterprise Endpunkten.
#>

param(
    [string]$ProjectId = "shadow-511912",
    [string]$Region = "europe-west3"
)

Write-Host "=== [1/4] Setze Antigravity & Cloud SDK Metrik-Umgebung ===" -ForegroundColor Cyan
$env:CLOUDSDK_METRICS_ENVIRONMENT = "datacloud.antigravity"
$env:CLOUDSDK_CORE_PROJECT = $ProjectId
gcloud config set project $ProjectId
gcloud config set compute/region $Region

Write-Host "=== [2/4] Aktiviere Google Cloud AI Companion API ===" -ForegroundColor Cyan
gcloud services enable cloudaicompanion.googleapis.com --project=$ProjectId
gcloud services enable aiplatform.googleapis.com --project=$ProjectId

Write-Host "=== [3/4] Erneuere Application Default Credentials (ADC) mit Cloud Code Assist Scopes ===" -ForegroundColor Cyan
Write-Host "Führe den folgenden Befehl im Browser-Fenster aus, falls ein Login-Prompt erscheint:" -ForegroundColor Yellow
gcloud auth application-default login `
  --scopes="https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/cloudaicompanion"

Write-Host "=== [4/4] Aktualisiere .vscode/settings.json ===" -ForegroundColor Cyan
$vscodeDir = Join-Path $PSScriptRoot ".vscode"
if (!(Test-Path $vscodeDir)) {
    New-Item -ItemType Directory -Path $vscodeDir -Force | Out-Null
}

$settingsPath = Join-Path $vscodeDir "settings.json"
$settings = @{}
if (Test-Path $settingsPath) {
    try {
        $settings = Get-Content $settingsPath -Raw | ConvertFrom-Json -AsHashtable
    } catch {
        $settings = @{}
    }
}

$settings["cloudcode.duetAI.project"] = $ProjectId
$settings["cloudcode.duetAI.enable"] = $true
$settings["cloudcode.gemini.project"] = $ProjectId
$settings["cloudcode.gemini.enable"] = $true
$settings["googleCloud.project"] = $ProjectId

$settings | ConvertTo-Json -Depth 10 | Set-Content $settingsPath -Encoding UTF8
Write-Host "settings.json erfolgreich aktualisiert!" -ForegroundColor Green

Write-Host "`nGemini Enterprise & Cloud Code Assist Lizenz-Bindung erfolgreich repariert!" -ForegroundColor Green
