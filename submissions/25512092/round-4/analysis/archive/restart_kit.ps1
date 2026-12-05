# Restart the agent kit with the same command line it runs with now (nothing secret is printed).
$repo = 'c:\Users\108\Desktop\AX\ai-agent-engineering-101'
$kit = Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -like '*agent_kit.py run*' } | Select-Object -First 1
if (-not $kit) { 'no running kit found'; exit 2 }
$cmd = $kit.CommandLine
$argsPart = $cmd.Substring($cmd.IndexOf('scripts\round4\agent_kit.py'))
$children = Get-CimInstance Win32_Process | Where-Object { $_.ParentProcessId -eq $kit.ProcessId }
Stop-Process -Id $kit.ProcessId -Force
foreach ($c in $children) { try { Stop-Process -Id $c.ProcessId -Force -ErrorAction Stop } catch {} }
'stopped kit ' + $kit.ProcessId + ' and ' + @($children).Count + ' child(ren)'
Start-Sleep -Seconds 3
$p = Start-Process -FilePath 'python' -ArgumentList $argsPart -WorkingDirectory $repo -WindowStyle Minimized -PassThru
'started kit ' + $p.Id
'NEXT: tell the owner to refresh the 8800 mini app tab NOW (page tools are gone until then); wait for app_owner_memo/app_ref_code in /api/state'
