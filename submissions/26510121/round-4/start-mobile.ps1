$ErrorActionPreference = 'Stop'
$round4 = $PSScriptRoot
$python = Join-Path $round4 '.venv\Scripts\python.exe'
$private = Join-Path $round4 '.runtime\mobile'
$null = New-Item -ItemType Directory -Force -Path $private
$null = Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 'http://127.0.0.1:8800/'

function Get-MobileProcess($name) {
    $pidFile = Join-Path $private "$name.pid"
    if (Test-Path -LiteralPath $pidFile) {
        $savedId = Get-Content -LiteralPath $pidFile -TotalCount 1
        if ($savedId -match '^\d+$') {
            Get-Process -Id ([int]$savedId) -ErrorAction SilentlyContinue
        }
    }
}

$web = Get-MobileProcess 'gateway'
$tunnel = Get-MobileProcess 'tunnel'
if ($web -and $tunnel) {
    Get-Content -LiteralPath (Join-Path $private 'origin.txt')
    exit 0
}
if ($web) {
    throw 'Mobile gateway is already running. Stop its recorded process before creating a new URL.'
}

$workDir = Get-Location
try {
    Set-Location -LiteralPath $round4
    $cloudflared = & $python -B -c 'from launch import cloudflared_path; print(cloudflared_path())'
    if ($LASTEXITCODE -ne 0 -or -not $cloudflared -or $cloudflared -eq 'None') {
        throw 'The Round 4 cloudflared executable is unavailable.'
    }
    & $python -B -c 'import pywebpush, starlette, uvicorn, httpx'
    if ($LASTEXITCODE -ne 0) {
        throw 'Install requirements-mobile.txt in the Round 4 virtual environment first.'
    }
} finally {
    Set-Location -LiteralPath $workDir
}

$tunnelLog = Join-Path $private 'tunnel-errors.log'
$startedTunnel = $false
try {
    if (-not $tunnel) {
        $tunnel = Start-Process -WindowStyle Hidden -PassThru -FilePath $cloudflared -WorkingDirectory $round4 `
            -ArgumentList @('tunnel', '--no-autoupdate', '--url', 'http://127.0.0.1:8801') `
            -RedirectStandardOutput (Join-Path $private 'tunnel-output.log') -RedirectStandardError $tunnelLog
        $startedTunnel = $true
        Set-Content -LiteralPath (Join-Path $private 'tunnel.pid') -Value $tunnel.Id -Encoding ascii
    }
    $origin = $null
    $deadline = [DateTime]::UtcNow.AddSeconds(40)
    while ([DateTime]::UtcNow -lt $deadline) {
        $tunnel.Refresh()
        if ($tunnel.HasExited) { break }
        if (Test-Path -LiteralPath $tunnelLog) {
            $tunnelText = Get-Content -LiteralPath $tunnelLog -Raw
            if ($tunnelText -match 'https://[a-z0-9-]+\.trycloudflare\.com') {
                $origin = $Matches[0]
                break
            }
        }
        Start-Sleep -Milliseconds 500
    }
    if (-not $origin) { throw "Cloudflare did not return a mobile URL. Check $tunnelLog." }

    $web = Start-Process -WindowStyle Hidden -PassThru -FilePath $python -WorkingDirectory $round4 `
        -ArgumentList @('-B', 'mobile_app.py', '--origin', $origin) `
        -RedirectStandardOutput (Join-Path $private 'gateway-output.log') `
        -RedirectStandardError (Join-Path $private 'gateway-errors.log')
    Set-Content -LiteralPath (Join-Path $private 'gateway.pid') -Value $web.Id -Encoding ascii
    $deadline = [DateTime]::UtcNow.AddSeconds(15)
    do {
        $web.Refresh()
        if ($web.HasExited) { throw 'Mobile gateway exited during startup. Check gateway-errors.log.' }
        try {
            $page = Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 'http://127.0.0.1:8801/'
            if ($page.StatusCode -eq 200 -and $page.Content.Contains('/mobile/pair')) {
                Set-Content -LiteralPath (Join-Path $private 'origin.txt') -Value $origin -Encoding ascii
                $origin
                exit 0
            }
        } catch [System.Net.WebException] {
            Start-Sleep -Milliseconds 400
        }
    } while ([DateTime]::UtcNow -lt $deadline)
    throw 'Mobile gateway did not become ready.'
} catch {
    if ($web -and -not $web.HasExited) { Stop-Process -Id $web.Id -ErrorAction SilentlyContinue }
    if ($startedTunnel -and -not $tunnel.HasExited) { Stop-Process -Id $tunnel.Id -ErrorAction SilentlyContinue }
    throw
}
