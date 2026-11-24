param(
    [switch]$Check,
    [switch]$Phone,
    [string]$Name = 'Afford Shop',
    [string]$PythonPath
)
$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.runtime/python312/python.exe'
if ($PythonPath) { $python = $PythonPath }
$kit = Join-Path $PSScriptRoot 'course_support/agent_kit.py'
$env:PYTHONUTF8 = '1'
$oldTunnelDir = Join-Path $PSScriptRoot '../week-07/.tools'
if (Test-Path (Join-Path $oldTunnelDir 'cloudflared.exe')) {
    $env:PATH = "$oldTunnelDir;$env:PATH"
}
if (-not (Test-Path $python)) { throw 'The Round 4 Python environment is missing.' }
$config = Get-Content (Join-Path $PSScriptRoot 'agent.json') -Raw | ConvertFrom-Json
$pending = @()
if ($config.persona -like 'Write who*') { $pending += 'Choose your persona.' }
if ($config.goal -like 'Write what*') { $pending += 'Choose your goal.' }
if ($config.llm.model -eq '<model id>') { $pending += 'Choose your API model.' }
$keyPresent = [bool]$env:AGENT_LLM_KEY
if ($config.llm.key_env) {
    $keyPresent = $keyPresent -or [Environment]::GetEnvironmentVariable($config.llm.key_env)
}
if (-not $keyPresent -and -not $Check -and $pending.Count -eq 0) {
    $secureApiKey = Read-Host 'Private OpenAI API key (hidden; never paste it into chat)' -AsSecureString
    $apiKeyValue = [System.Net.NetworkCredential]::new('', $secureApiKey).Password
    if ([string]::IsNullOrWhiteSpace($apiKeyValue)) { throw 'The API key was empty.' }
    [Environment]::SetEnvironmentVariable($config.llm.key_env, $apiKeyValue, 'Process')
    $apiKeyValue = $null
    $keyPresent = $true
}
if (-not $keyPresent) { $pending += 'Set the model API key in this terminal environment.' }
foreach ($item in $pending) { Write-Host "PENDING: $item" }
& $python $kit --help
if ($LASTEXITCODE -ne 0) { throw 'Kit import check failed. See logs/setup for the Windows Application Control diagnostic.' }
if (-not (Get-Command cloudflared -ErrorAction SilentlyContinue)) { throw 'cloudflared is missing.' }
if ($Check) {
    Write-Host 'Offline check finished. No market registration, model call or payment was made.'
    return
}
if ($pending.Count) { throw 'Complete the pending choices before starting.' }
if (-not $env:MARKET_OWNER) {
    $secureCode = Read-Host 'Private market claim code' -AsSecureString
    $env:MARKET_OWNER = [System.Net.NetworkCredential]::new('', $secureCode).Password
}
try {
    $runArgs = @($kit, 'run', '--dir', $PSScriptRoot, '--market', 'https://market.ourolabs.ai',
        '--name', $Name, '--tunnel', '--app', '8800')
    if ($Phone) { $runArgs += '--app-tunnel' }
    & $python @runArgs
    if ($LASTEXITCODE -ne 0) { throw "Kit stopped with exit code $LASTEXITCODE." }
} finally {
    Remove-Item Env:MARKET_OWNER -ErrorAction SilentlyContinue
}
