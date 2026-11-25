# One PowerShell session owns both sides. No VM upload or changes to live_market.json.
param([Parameter(Mandatory=$true)][ValidatePattern('^[0-9]{8}T[0-9]{6}KST$')][string]$RunId)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$dir = Join-Path $root ".kit/mj_window_runs/$RunId"
if (Test-Path -LiteralPath $dir) { throw 'Use a new run ID; existing observations are never overwritten.' }
[void][IO.Directory]::CreateDirectory($dir)
$py = (Get-Command python.exe -ErrorAction Stop).Source
$raw = [IO.File]::ReadAllBytes((Join-Path $PSScriptRoot 'read_radar.py'))
$encoded = [IO.MemoryStream]::new()
$gz = [IO.Compression.GZipStream]::new($encoded, [IO.Compression.CompressionLevel]::Optimal, $true)
$gz.Write($raw, 0, $raw.Length)
$gz.Dispose()
$cmd = 'echo '+[Convert]::ToBase64String($encoded.ToArray())+' | base64 -d | gzip -dc | python3 -B -u -'
$encoded.Dispose()
$script:collector = $null
try {
    $writer = [IO.StreamWriter]::new((Join-Path $dir 'radar.jsonl'), $false, [Text.UTF8Encoding]::new($false))
    $writer.AutoFlush = $true
    gcloud compute ssh comalswjd@market-agent --project=studious-plate-458511-a1 --zone=us-central1-a --tunnel-through-iap --quiet --strict-host-key-checking=yes --ssh-flag=-batch --command=$cmd | ForEach-Object {
        if ($_ -like '{*') {
            $v = $_ | ConvertFrom-Json
            $writer.WriteLine([string]$_)
            if ($null -eq $script:collector -and $v.shop_match -eq $true -and $null -eq $v.error -and $null -ne $v.ts -and [Math]::Abs($v.read_at-$v.ts) -le 120) {
                Write-Output "Confirmed radar at epoch=$($v.ts); starting public collection; run=$dir"
                $capture = Join-Path $PSScriptRoot live_capture.py
                $script:collector = Start-Process -PassThru -NoNewWindow -FilePath $py -ArgumentList @('-B','-X','utf8','-u',"`"$capture`"","`"$dir`"") -RedirectStandardOutput (Join-Path $dir capture.log) -RedirectStandardError (Join-Path $dir capture.err.log)
            }
        }
    }
    $sshExit = $LASTEXITCODE
}
finally {
    if ($writer) { $writer.Dispose() }
}
if ($null -eq $script:collector) { throw 'No valid radar read: public collection was not started.' }
$script:collector.WaitForExit()
$res = @($script:collector.ExitCode,$sshExit)
Write-Output "Exit codes (public, radar): $res"
$report = Join-Path $root "logs/mj-window-pairs-$RunId.json"
& $py -B -X utf8 (Join-Path $PSScriptRoot compare_windows.py) $dir --output $report
if ($LASTEXITCODE -ne 0 -or $res[0] -ne 0 -or $res[1] -ne 0) { exit 1 }
