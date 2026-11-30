# Starts the Dawai Saathi backend (and optionally Expo) as standalone processes that keep
# running after the terminal or editor session closes. Safe to run again: it restarts them.
#   powershell -ExecutionPolicy Bypass -File .\start-dev.ps1          # backend only
#   powershell -ExecutionPolicy Bypass -File .\start-dev.ps1 -Expo    # backend + Expo Go server
param([switch]$Expo)

$root = $PSScriptRoot
$logs = Join-Path $root "output\logs"
New-Item -ItemType Directory -Force $logs | Out-Null

# This computer's Wi-Fi address: the phone reaches both servers through it.
$ip = (Get-NetIPAddress -AddressFamily IPv4 -InterfaceAlias "Wi-Fi*" -ErrorAction SilentlyContinue |
       Where-Object { $_.PrefixOrigin -eq "Dhcp" -or $_.PrefixOrigin -eq "Manual" } | Select-Object -First 1).IPAddress
if (-not $ip) { $ip = "127.0.0.1" }

function Stop-Port($port) {
  Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
    ForEach-Object { try { Stop-Process -Id $_.OwningProcess -Force -Confirm:$false -ErrorAction Stop } catch {} }
}

Stop-Port 8000
$env:DAWAI_DEMO = "1"
$env:DAWAI_SECURE_COOKIE = "0"
Start-Process -FilePath (Join-Path $root ".venv\Scripts\python.exe") `
  -ArgumentList "-m","uvicorn","dawai.server:app","--host","0.0.0.0","--port","8000" `
  -WorkingDirectory $root -WindowStyle Hidden `
  -RedirectStandardOutput (Join-Path $logs "backend.out.log") -RedirectStandardError (Join-Path $logs "backend.log")

$ok = $false
foreach ($i in 1..30) {
  Start-Sleep -Milliseconds 500
  try { Invoke-RestMethod "http://127.0.0.1:8000/api/health" -TimeoutSec 2 | Out-Null; $ok = $true; break } catch {}
}
if ($ok) { Write-Host "Backend running: http://${ip}:8000  (log: output\logs\backend.log)" }
else { Write-Host "Backend did not start. See output\logs\backend.log" -ForegroundColor Red; exit 1 }

if ($Expo) {
  Stop-Port 8081
  $env:REACT_NATIVE_PACKAGER_HOSTNAME = $ip
  Remove-Item Env:EXPO_PUBLIC_API_URL -ErrorAction SilentlyContinue  # the app derives the API address from this host
  Start-Process -FilePath "cmd.exe" -ArgumentList "/c","npx expo start --go --lan --port 8081" `
    -WorkingDirectory (Join-Path $root "mobile") -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $logs "expo.log") -RedirectStandardError (Join-Path $logs "expo.err.log")
  Write-Host "Expo starting: exp://${ip}:8081  (log: output\logs\expo.log)"
}
