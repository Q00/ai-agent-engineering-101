$ErrorActionPreference='Stop'
$AQ='C:\ProgramData\AquariumMarketApproval'
$Forge="$AQ\tool-forge\approved-forge"
$Project="$AQ\project"
$Worker='Aquarium Approved Forge Worker'
$Shop='Aquarium Market Shop'
$Switch="$Forge\switch.json"
$Runtime="$Forge\runtime"
function TaskSid($name){
    ([Security.Principal.NTAccount]::new('NT TASK',$name)).Translate([Security.Principal.SecurityIdentifier])
}
function SwitchState {
    $raw=[IO.File]::ReadAllText($Switch)
    if($raw -cmatch '^\s*\{\s*"enabled"\s*:\s*(true|false)\s*\}\s*$'){
        return $Matches[1] -ceq 'true'
    }
    throw 'Invalid switch'
}
function AssertSwitchRead {
    $sid=(TaskSid $Shop).Value
    $aces=@((Get-Acl -LiteralPath $Switch).GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]) |
        Where-Object {$_.IdentityReference.Value -eq $sid})
    $read=[Security.AccessControl.FileSystemRights]::Read
    if($aces.Count -ne 1 -or $aces[0].AccessControlType -ne 'Allow' -or
       ($aces[0].FileSystemRights -band $read) -ne $read -or
       ($aces[0].FileSystemRights -band [Security.AccessControl.FileSystemRights]::Write)){
        throw 'Shop switch read-only ACL mismatch'
    }
}
function WriteSwitch([bool]$enabled){
    AssertSwitchRead
    $lock="$Forge\results\.publisher.lock"
    $handle=[IO.File]::Open($lock,'CreateNew','Write','None')
    $tmp="$Forge\.switch-$([guid]::NewGuid().ToString('N'))"
    $backup="$tmp.before"
    $replaced=$false
    try{
        $acl=(Get-Acl -LiteralPath $Switch).Sddl
        $value=if($enabled){'true'}else{'false'}
        [IO.File]::WriteAllText($tmp,('{"enabled":'+$value+'}'))
        [IO.File]::Replace($tmp,$Switch,$backup)
        $replaced=$true
        if((Get-Acl -LiteralPath $Switch).Sddl -ne $acl){throw 'Switch ACL changed during replace'}
        AssertSwitchRead
        if((SwitchState) -ne $enabled){throw 'Switch state mismatch'}
        [IO.File]::Delete($backup)
    }catch{
        if($replaced -and (Test-Path -LiteralPath $backup)){
            [IO.File]::Replace($backup,$Switch,"$tmp.rejected")
            [IO.File]::Delete("$tmp.rejected")
        }
        throw
    }finally{
        $handle.Dispose()
        [IO.File]::Delete($lock)
        [IO.File]::Delete($tmp)
    }
}
function InvokeLivePython($code,[string[]]$arguments){
    & "$Runtime\python.exe" -I -B -X utf8 -c $code @arguments
    if($LASTEXITCODE -ne 0){throw "Approved Forge command failed: $LASTEXITCODE"}
}
