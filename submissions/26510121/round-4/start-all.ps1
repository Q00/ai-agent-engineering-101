# Bring the whole Round 4 shop back after a reboot: kit, dashboard (which supervises market-store,
# market-operation and retail-watch), restock watcher, rank watcher and the mobile gateway. Anything already running is left alone,
# so running this twice never starts a second copy.
#
#   powershell -ExecutionPolicy Bypass -File submissions\26510121\round-4\start-all.ps1
#
# The claim code is read from MARKET_OWNER or asked for once; it is passed to the kit process only, never written.

$ErrorActionPreference = 'Stop'
$round4 = $PSScriptRoot
$repo = (Resolve-Path (Join-Path $round4 '..\..\..')).Path
$python = Join-Path $round4 '.venv\Scripts\python.exe'
$runtime = Join-Path $round4 '.runtime'
$logs = Join-Path $round4 'logs'
$stamp = Get-Date -Format 'MMdd-HHmm'
$null = New-Item -ItemType Directory -Force -Path $runtime

function Test-Recorded($name) {
    $file = Join-Path $runtime "$name.pid"
    if (-not (Test-Path -LiteralPath $file)) { return $false }
    $saved = (Get-Content -LiteralPath $file -TotalCount 1).Trim()
    if ($saved -notmatch '^\d+$') { return $false }
    $proc = Get-Process -Id ([int]$saved) -ErrorAction SilentlyContinue
    return [bool]($proc -and $proc.ProcessName -like 'python*')
}

function Test-Script($pattern) {
    # PIDs are reused after a reboot, so a live process is also matched by its command line.
    [bool](Get-CimInstance Win32_Process -Filter "Name like 'python%'" |
        Where-Object { $_.CommandLine -and $_.CommandLine -like $pattern })
}

function Start-Hidden($name, [string[]]$arguments, $workDir) {
    $out = Join-Path $logs "$name-$stamp.txt"
    $proc = Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $workDir -WindowStyle Hidden `
        -RedirectStandardOutput $out -RedirectStandardError "$out.err" -PassThru
    Set-Content -LiteralPath (Join-Path $runtime "$name.pid") -Value $proc.Id -Encoding ascii
    Write-Host "[start] $name pid $($proc.Id), log logs\$name-$stamp.txt"
    return $out
}

# 1. Kit. The shop is registered as seochanit; launch.py defaults to another name, which the market refuses
#    ("one GitHub account may own at most 1 agents").
if (Test-Script '*launch.py*--run*') {
    Write-Host '[start] kit already running'
} else {
    if (-not $env:MARKET_OWNER) {
        $secure = Read-Host 'MARKET_OWNER claim code' -AsSecureString
        $env:MARKET_OWNER = [Runtime.InteropServices.Marshal]::PtrToStringAuto(
            [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
    }
    # UTF-8 for the kit only: its tunnel reader crashed on cp949 Korean output. The dashboard must not get it:
    # it reads tasklist output, which stays cp949.
    $env:PYTHONUTF8 = '1'; $env:PYTHONIOENCODING = 'utf-8'
    $kitLog = Start-Hidden 'kit-console' @('submissions/26510121/round-4/launch.py', '--run', '--name', 'seochanit') $repo
    Remove-Item Env:PYTHONUTF8, Env:PYTHONIOENCODING, Env:MARKET_OWNER -ErrorAction SilentlyContinue
    $deadline = (Get-Date).AddMinutes(4)
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Seconds 5
        $text = if (Test-Path -LiteralPath $kitLog) { Get-Content -LiteralPath $kitLog -Raw } else { '' }
        if ($text -match 'agent is awake') { Write-Host '[start] kit joined and awake'; break }
        if ($text -match 'join as shop failed[^\r\n]*') { throw "kit could not join: $($Matches[0])" }
        if (-not (Test-Script '*launch.py*--run*')) { throw "kit exited during startup; see $kitLog.err" }
    }
    if ($text -notmatch 'agent is awake') { throw "kit did not report 'agent is awake' within 4 minutes; see $kitLog" }
}

# 2. Dashboard: refreshes app/dashboard.json for the mini app and restarts market-store, market-operation and
#    retail-watch whenever one is down, so those three are not started here.
if ((Test-Recorded 'dashboard-watch') -or (Test-Script '*dashboard_watch.py*--watch*')) {
    Write-Host '[start] dashboard already running'
} else {
    $null = Start-Hidden 'dashboard-watch' @('-B', '-u', 'dashboard_watch.py', '--watch') $round4
}

# 3. Restock windows.
if ((Test-Recorded 'restock-watch') -or (Test-Script '*promotion_watch.py*--restock-watch*')) {
    Write-Host '[start] restock watcher already running'
} else {
    $null = Start-Hidden 'restock-watch' @('-B', 'promotion_watch.py', '--restock-watch') $round4
}

# 3b. Board snapshots: objective_model v2 (the dashboard's objective estimator) learns only from rank-snapshots.jsonl,
#     which nothing else writes; after the 12/5 reboot it went without data for 37 h because this was left off.
if ((Test-Recorded 'rank-watch') -or (Test-Script '*rank_watch.py*--watch*')) {
    Write-Host '[start] rank watcher already running'
} else {
    $null = Start-Hidden 'rank-watch' @('-B', '-u', 'rank_watch.py', '--watch') $round4
}

# 4. Mobile gateway and its tunnel; prints the phone URL (new after every restart, so the phone pairs again).
#    start-mobile.ps1 trusts its pid files; after a reboot a reused PID would look like a live gateway, so stale
#    files are cleared first.
$mobile = Join-Path $runtime 'mobile'
foreach ($pair in @(@('gateway', 'python*'), @('tunnel', 'cloudflared'))) {
    $file = Join-Path $mobile "$($pair[0]).pid"
    if (Test-Path -LiteralPath $file) {
        $saved = (Get-Content -LiteralPath $file -TotalCount 1).Trim()
        $proc = if ($saved -match '^\d+$') { Get-Process -Id ([int]$saved) -ErrorAction SilentlyContinue }
        if (-not ($proc -and $proc.ProcessName -like $pair[1])) { Remove-Item -LiteralPath $file }
    }
}
Write-Host '[start] mobile app:'
& (Join-Path $round4 'start-mobile.ps1')
