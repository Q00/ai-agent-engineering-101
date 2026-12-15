# Read only the local listener table and the lifetime of its owning process.
param([switch]$SelfTest)
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$folder=Join-Path $PSScriptRoot 'records'
$file=Join-Path $folder 'availability.jsonl'
$script:handle=[IntPtr]::Zero
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class ShopExit {
  [DllImport("kernel32.dll")] public static extern IntPtr OpenProcess(uint access, bool inherit, int pid);
  [DllImport("kernel32.dll")] public static extern uint WaitForSingleObject(IntPtr handle,uint milliseconds);
  [DllImport("kernel32.dll")] public static extern bool GetExitCodeProcess(IntPtr handle,out uint code);
  [DllImport("kernel32.dll")] public static extern bool CloseHandle(IntPtr handle);
}
'@
function HeldExit {
    if($script:handle -ne [IntPtr]::Zero -and [ShopExit]::WaitForSingleObject($script:handle,0) -eq 0){
        [uint32]$code=0
        if([ShopExit]::GetExitCodeProcess($script:handle,[ref]$code)){return [long]$code}
    }
    return $null
}
function Release {
    if($script:handle -ne [IntPtr]::Zero){[void][ShopExit]::CloseHandle($script:handle);$script:handle=[IntPtr]::Zero}
}
function Change($old,$new){
    if($old -eq -1){return 'initial_state'}
    if($old -eq $new){return $null}
    if($new -eq 0){return 'listener_closed'}
    if($old -eq 0){return 'listener_opened'}
    return 'listener_replaced'
}
function Record($kind,$old,$new,$code){
    if([IO.File]::Exists($file) -and (Get-Item -LiteralPath $file).Length -ge 2MB){
        $dest=Join-Path $folder ('availability-'+[datetime]::UtcNow.ToString('yyyyMMdd-HHmmssffff')+'.jsonl')
        [IO.File]::Move($file,$dest)
        Get-ChildItem -LiteralPath $folder -File -Filter 'availability-*.jsonl' |
            Sort-Object Name -Descending | Select-Object -Skip 8 | Remove-Item
    }
    $row=[ordered]@{at=[datetimeoffset]::Now.ToString('o');event=$kind;port=8800;previous_pid=$old;listener_pid=$new;observed_exit_code=$code}
    [IO.File]::AppendAllText($file,(ConvertTo-Json $row -Compress)+[Environment]::NewLine,(New-Object Text.UTF8Encoding($false)))
}
if($SelfTest){
    if((Change 912 0) -ne 'listener_closed' -or (Change 0 333) -ne 'listener_opened' -or
       (Change 912 333) -ne 'listener_replaced' -or (Change 912 912)){throw 'transition test failed'}
    $child=Start-Process -FilePath "$PSHOME\powershell.exe" -ArgumentList '-NoProfile','-NonInteractive','-Command','Start-Sleep -Milliseconds 700; exit 7' -PassThru -WindowStyle Hidden
    $script:handle=[ShopExit]::OpenProcess(0x101000,$false,$child.Id)
    $child.WaitForExit()
    if((HeldExit) -ne 7){throw 'exit-code test failed'}
    Release
    'PASS transitions and child exit code 7';exit 0
}
$prev=-1;$lastBeat=[datetime]::MinValue;$readFailed=$false
Record 'observer_started' $null $null $null
while($true){
    try {
        # Query all listening sockets: an empty filtered result is not a CIM error.
        $all=Get-NetTCPConnection -State Listen -ErrorAction Stop
        $owner=@($all | Where-Object {$_.LocalPort -eq 8800 -and $_.LocalAddress -eq '127.0.0.1'} | Select-Object -ExpandProperty OwningProcess -Unique)
        if($owner.Count -gt 1){throw 'ambiguous listener'}
        $next=if($owner.Count){[int]$owner[0]}else{0}
    } catch {
        if(!$readFailed){Record 'sample_failed' $prev $null $null;$readFailed=$true}
        Start-Sleep -Seconds 3;continue
    }
    if($readFailed){Record 'sampling_resumed' $prev $next $null;$readFailed=$false}
    $kind=Change $prev $next
    if($kind){
        # If the port closes slightly before process exit, allow at most 1s for its exit code.
        if($script:handle -ne [IntPtr]::Zero){[void][ShopExit]::WaitForSingleObject($script:handle,1000)}
        $rc=HeldExit
        Record $kind $prev $next $rc
        Release
        if($next -gt 0){$script:handle=[ShopExit]::OpenProcess(0x101000,$false,$next)}
        $prev=$next
    }
    if(([datetime]::UtcNow-$lastBeat).TotalMinutes -ge 5){
        Record 'observer_alive' $null $next $null;$lastBeat=[datetime]::UtcNow
    }
    Start-Sleep -Seconds 3
}
