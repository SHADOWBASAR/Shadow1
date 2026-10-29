$models = @(
    "gemini-1.5-pro",
    "gemini-1.5-flash",
    "gemini-2.0-flash",
    "gemini-pro",
    "text-embedding-004",
    "text-embedding-005",
    "textembedding-gecko@003"
)

foreach ($m in $models) {
    $clean = $m -replace '[-.@]', '_'
    $sql = "CREATE OR REPLACE MODEL ``shadow-511912.shadow_asi_arch.m_$clean`` REMOTE WITH CONNECTION ``shadow-511912.europe-west3.vertex_ai_conn`` OPTIONS (ENDPOINT = '$m');"
    $sql | Out-File -Encoding utf8 -FilePath "test_m.sql"
    $res = Get-Content "test_m.sql" -Raw | bq query --use_legacy_sql=false --label datacloud:antigravity 2>&1
    if ($LASTEXITCODE -eq 0) {
        Write-Host "FOUND VALID MODEL: $m"
    } else {
        Write-Host "Model $m failed: $($res | Select-Object -First 2)"
    }
}
