# Run on Aquarium as operator. Register only this observer; never touch the shop task.
param([Parameter(Mandatory=$true)][string]$ScriptBase64,[Parameter(Mandatory=$true)][string]$Sha)
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$base='C:\ProgramData\AquariumMarketApproval\shop-availability-v1'
$logs=Join-Path $base 'records'
$path=Join-Path $base 'observe.ps1'
$task='Aquarium Shop Availability'
$raw=[Convert]::FromBase64String($ScriptBase64)
$digest=([BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($raw))).Replace('-','').ToLowerInvariant()
if($digest -cne $Sha){throw 'source digest mismatch'}
if(Test-Path -LiteralPath $base){throw 'observer path already exists'}
if(Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue){throw 'observer task already exists'}
[void][IO.Directory]::CreateDirectory($base)
function Rights([string[]]$items){ & "$env:SystemRoot\System32\icacls.exe" @items | Out-Null;if($LASTEXITCODE){throw 'observer ACL update failed'} }
Rights @($base,'/inheritance:r','/grant:r','*S-1-5-18:(OI)(CI)F','*S-1-5-32-544:(OI)(CI)F')
[IO.File]::WriteAllBytes($path,$raw)
[void][IO.Directory]::CreateDirectory($logs)
$action=New-ScheduledTaskAction -Execute "$PSHOME\powershell.exe" -Argument "-NoLogo -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File `"$path`"" -WorkingDirectory $base
$principal=New-ScheduledTaskPrincipal -UserId 'S-1-5-19' -LogonType ServiceAccount -RunLevel Limited -ProcessTokenSidType Unrestricted
$settings=New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([timespan]::Zero) -MultipleInstances IgnoreNew -RestartCount 8 -RestartInterval (New-TimeSpan -Minutes 1) -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$trigger=New-ScheduledTaskTrigger -AtStartup
[void](Register-ScheduledTask -TaskName $task -Action $action -Principal $principal -Trigger $trigger -Settings $settings -Description 'Local port 8800 availability evidence only; no service control or customer data.')
# Grant the observer task SID only, not every LocalService process.
$sid=(New-Object Security.Principal.NTAccount("NT TASK\$task")).Translate([Security.Principal.SecurityIdentifier]).Value
Rights @($base,'/grant',("*"+$sid+':(OI)(CI)RX'))
Rights @($logs,'/grant',("*"+$sid+':(OI)(CI)M'))
Start-ScheduledTask -TaskName $task
"registered=$task sha256=$digest"
