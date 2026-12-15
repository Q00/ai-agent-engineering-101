# Starts the Round 4 agent. The claim code is read from the MARKET_OWNER user variable, never written here.
$env:MARKET_OWNER = ([Environment]::GetEnvironmentVariable('MARKET_OWNER', 'User') -replace '[<>"''\s]', '')
if (-not $env:MARKET_OWNER) { Write-Error "set the MARKET_OWNER user variable to the claim code first"; exit 1 }
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
$repo = Resolve-Path "$PSScriptRoot\..\..\.."
Set-Location $repo
& C:\AgenticAI\.venv\Scripts\python.exe scripts/round4/agent_kit.py run --dir submissions/26510130/round-4 `
    --market https://market.ourolabs.ai --name kingsssik --tunnel --app 8800
# --app-tunnel dropped on 11-30: the second quick tunnel kept timing out and took the whole kit down.
