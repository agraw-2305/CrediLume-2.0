Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

Set-Location -Path $PSScriptRoot

$env:PORT = if ($env:PORT) { $env:PORT } else { '5000' }

Write-Host "Starting CrediLume Flask server on http://127.0.0.1:$($env:PORT)" -ForegroundColor Cyan

function Stop-ProcessOnPort([int]$Port) {
  $lines = netstat -ano | Select-String ":$Port\s" -ErrorAction SilentlyContinue
  if (-not $lines) { return }

  $processIds = @()
  foreach ($line in $lines) {
    # netstat output ends with PID
    $parts = ($line.Line -split "\s+") | Where-Object { $_ -ne '' }
    if ($parts.Count -ge 5) {
      $processIdText = $parts[-1]
      if ($processIdText -match '^[0-9]+$') { $processIds += [int]$processIdText }
    }
  }

  $processIds = $processIds | Sort-Object -Unique
  foreach ($processId in $processIds) {
    if ($processId -and $processId -ne $PID) {
      try {
        Write-Host "Stopping process PID $processId on port $Port..." -ForegroundColor Yellow
        Stop-Process -Id $processId -Force -ErrorAction Stop
      } catch {
        Write-Warning "Could not stop PID ${processId}: $($_.Exception.Message)"
      }
    }
  }
}

Stop-ProcessOnPort -Port ([int]$env:PORT)

$venvPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (Test-Path $venvPython) {
  $env:FLASK_DEBUG = if ($env:FLASK_DEBUG) { $env:FLASK_DEBUG } else { '1' }
  $env:FLASK_RELOADER = if ($env:FLASK_RELOADER) { $env:FLASK_RELOADER } else { '1' }
  & $venvPython app.py
} else {
  Write-Warning '.venv not found. Falling back to system Python.'
  $env:FLASK_DEBUG = if ($env:FLASK_DEBUG) { $env:FLASK_DEBUG } else { '1' }
  $env:FLASK_RELOADER = if ($env:FLASK_RELOADER) { $env:FLASK_RELOADER } else { '1' }
  python app.py
}
