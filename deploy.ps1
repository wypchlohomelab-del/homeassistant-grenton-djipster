# Run manually from PowerShell: .\deploy.ps1
param(
    [string]$HaIp    = "",   # production HA; from .env HA_PROD_HOST when not given
    [string]$HaPort  = "8123",
    [string]$User    = "hassio",
    [string]$Key     = "$env:USERPROFILE\.ssh\id_ed25519",
    [string]$Src     = "$PSScriptRoot\custom_components\homeassistant_grenton",
    [string]$Dst     = "/config/custom_components/grenton",
    [string]$HaToken = ""
)

# Load token from param -> .env -> environment
function Resolve-HaToken([string]$Provided, [string]$EnvFile) {
    if ($Provided) { return $Provided }
    if (Test-Path $EnvFile) {
        foreach ($line in Get-Content $EnvFile) {
            if ($line -match "^\s*HA_TOKEN\s*=\s*(.+)$") { return $Matches[1].Trim() }
        }
    }
    return $env:HA_TOKEN
}
if (-not $HaIp) {
    $envFile = Join-Path $PSScriptRoot ".env"
    if (Test-Path $envFile) {
        foreach ($line in Get-Content $envFile) {
            if ($line -match "^\s*HA_PROD_HOST\s*=\s*(.+)$") { $HaIp = $Matches[1].Trim() }
        }
    }
    if (-not $HaIp) { Write-Host "ERROR: give -HaIp or set HA_PROD_HOST in .env." -ForegroundColor Red; exit 1 }
}
$HaToken = Resolve-HaToken -Provided $HaToken -EnvFile (Join-Path $PSScriptRoot ".env")
if (-not $HaToken) {
    Write-Host "ERROR: No HA_TOKEN found in .env or environment." -ForegroundColor Red
    exit 1
}

$HaUrl   = "http://${HaIp}:${HaPort}"
$ssh     = "ssh -i `"$Key`" -o StrictHostKeyChecking=no ${User}@${HaIp}"
$headers = @{ Authorization = "Bearer $HaToken"; "Content-Type" = "application/json" }

# --- Ensure target directory exists ---
Write-Host "==> Ensuring target directory exists..."
& cmd /c "$ssh `"sudo mkdir -p $Dst`"" 2>&1
if ($LASTEXITCODE -ne 0) { Write-Host "ERROR: Could not create $Dst" -ForegroundColor Red; exit 1 }

# --- Deploy ---
Write-Host "==> Deploying files..."
$tmp = [System.IO.Path]::GetTempFileName() + ".tar.gz"
try {
    & tar -czf $tmp -C $Src .
    if ($LASTEXITCODE -ne 0) { throw "tar failed" }

    $remote = "sudo tar -xzf - -C $Dst && sudo find $Dst -name '*.pyc' -delete && sudo find $Dst -name __pycache__ -type d -delete && echo OK"
    $result = & cmd /c "$ssh `"$remote`" < `"$tmp`"" 2>&1

    if ($LASTEXITCODE -ne 0 -or "$result" -notmatch "OK") { throw "Transfer failed: $result" }
} catch {
    Write-Host "ERROR: $_" -ForegroundColor Red
    exit 1
} finally {
    Remove-Item $tmp -Force -ErrorAction SilentlyContinue
}
Write-Host "Files deployed." -ForegroundColor Cyan

# --- Restart ---
Write-Host "==> Restarting Home Assistant..."
try {
    Invoke-RestMethod -Uri "$HaUrl/api/services/homeassistant/restart" -Method Post -Headers $headers -Body "{}" | Out-Null
} catch { }

# --- Wait ---
Write-Host "==> Waiting for Home Assistant to come back up..."
$timeout = 180
$elapsed = 0
$up = $false
while ($elapsed -lt $timeout) {
    Start-Sleep -Seconds 5
    $elapsed += 5
    try {
        $resp = Invoke-WebRequest -Uri "$HaUrl/api/" -Headers $headers -TimeoutSec 3 -ErrorAction Stop
        if ($resp.StatusCode -in 200, 401) { $up = $true; break }
    } catch { }
}

if (-not $up) {
    Write-Host "ERROR: HA did not come back within ${timeout}s." -ForegroundColor Red
    exit 1
}

# --- Check HACS registration ---
$HacsRepo   = "djipster/homeassistant-grenton-djipster"
$HacsDomain = "grenton"
Write-Host "==> Checking HACS registration..."
$hacsCheck = & cmd /c "$ssh `"python3 -c \`"import json; data=json.load(open('/config/.storage/hacs.repositories')); found=any(r.get('domain')=='$HacsDomain' for r in data['data'].values()); print('yes' if found else 'no')\`"`"" 2>&1
if ("$hacsCheck" -match "yes") {
    Write-Host "==> HACS: grenton is registered." -ForegroundColor Cyan
} else {
    Write-Host ""
    Write-Host "WARNING: grenton is not registered in HACS." -ForegroundColor Yellow
    Write-Host "Add it manually in the HA UI:" -ForegroundColor Yellow
    Write-Host "  HACS -> 3-dot menu -> Custom repositories" -ForegroundColor Yellow
    Write-Host "  Repository: $HacsRepo" -ForegroundColor Yellow
    Write-Host "  Category:   Integration" -ForegroundColor Yellow
    Write-Host ""
}

Write-Host "==> Done. Home Assistant is back up." -ForegroundColor Green
