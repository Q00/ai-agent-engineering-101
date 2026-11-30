param([ValidateSet('Check','Apply','Rollback')][string]$Mode='Check')
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$stage=$PSScriptRoot
$root='C:\ProgramData\AquariumMarketApproval'
$kit="$root\client-app\round4"
$project="$root\project"
$forge="$root\tool-forge\approved-forge"
$runtime="$forge\runtime"
$summary="$forge\shop-state"
$backup="$root\tool-forge\approved-forge-reservation-backup"
$shop='Aquarium Market Shop'
$worker='Aquarium Approved Forge Worker'
$sales='547313131a963fe5e112000ece61479ca2d766ec8d53436a42f7b891bef3af4c'
$module='approved_forge_reservation_summary.py'
$files=@(
    @("$kit\agent_kit.py",'agent_kit.py','B690454A17236008CE6284F1F628FB48ACFA7B41FC101F0CAD319744138F8CBF','shop'),
    @("$runtime\approved_forge_worker.py",'approved_forge_worker.py','1D16092183AB52EAC787CFC89B47353F6E1380747ECC453FD8397753A844602E','worker')
)
$manifest=Get-Content -LiteralPath "$stage\manifest.json" -Raw|ConvertFrom-Json
function Hash($p){(Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash}
function RequireHash($p,$h){if((Hash $p) -ne $h){throw "SHA mismatch: $p"}}
foreach($n in $manifest.PSObject.Properties){
    if($n.Name -notmatch '^[A-Za-z0-9_.-]+$'){throw 'Invalid manifest'}
    RequireHash "$stage\$($n.Name)" $n.Value
}
foreach($name in 'cutover.ps1','agent_kit.py','approved_forge_worker.py',$module){
    RequireHash "$stage\$name" $manifest.$name
}
function Sid($name){([Security.Principal.NTAccount]::new('NT TASK',$name)).Translate([Security.Principal.SecurityIdentifier])}
$shopSid=Sid $shop
$workerSid=Sid $worker
function NewAcl([bool]$shared){
    $acl=[Security.AccessControl.DirectorySecurity]::new()
    $acl.SetAccessRuleProtection($true,$false)
    $rights=@{'S-1-5-18'='FullControl';'S-1-5-32-544'='FullControl'}
    if($shared){$rights[$shopSid.Value]='Modify';$rights[$workerSid.Value]='ReadAndExecute'}
    foreach($id in $rights.Keys){
        $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
            [Security.Principal.SecurityIdentifier]::new($id),
            [Security.AccessControl.FileSystemRights]$rights[$id],'ContainerInherit,ObjectInherit','None','Allow'))
    }
    return $acl
}
function Baseline {
    foreach($item in $files){RequireHash $item[0] $item[2]}
    foreach($path in "$kit\$module","$runtime\$module",$summary){
        if(Test-Path -LiteralPath $path){throw "New path already exists: $path"}
    }
    $t=(Get-Content -LiteralPath "$project\logs\tool_registry.json" -Raw|ConvertFrom-Json).active.sales_handler
    if($t.version -ne 81 -or $t.sha -cne $sales){throw 'v81 pin changed'}
}
function PlanAcl {
    foreach($item in $files){
        $path=$item[0]
        if((Get-Item -LiteralPath $path).Attributes -band [IO.FileAttributes]::ReparsePoint){throw "Redirected file: $path"}
        $acl=Get-Acl -LiteralPath $path
        $tmp=[Security.AccessControl.FileSecurity]::new()
        $tmp.SetSecurityDescriptorBinaryForm($acl.GetSecurityDescriptorBinaryForm())
        if($tmp.Sddl -cne $acl.Sddl){throw "ACL cannot be preserved: $path"}
        "ACL plan preserve: $path"
    }
    foreach($pair in @(@($kit,$shopSid),@($runtime,$workerSid))){
        $acl=Get-Acl -LiteralPath $pair[0]
        $read=[Security.AccessControl.FileSystemRights]::Read
        $inherit=[Security.AccessControl.InheritanceFlags]::ObjectInherit
        $allow=@($acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier])|
            Where-Object {$_.IdentityReference.Value -eq $pair[1].Value -and $_.AccessControlType -eq 'Allow' -and
                ($_.FileSystemRights -band $read) -eq $read -and ($_.InheritanceFlags -band $inherit)})
        if($allow.Count -ne 1){throw "New module lacks inherited read: $($pair[0])"}
        "ACL plan inherited read: $($pair[0])\$module"
    }
    $acl=NewAcl $true
    if(-not $acl.AreAccessRulesProtected -or $acl.Access.Count -ne 4){throw 'ACL summary plan unexpected'}
    "ACL plan protected Shop write / worker read: $summary"
}
function Stopped {
    $sw=(Get-Content -LiteralPath "$forge\switch.json" -Raw|ConvertFrom-Json).enabled
    if($sw -isnot [bool] -or $sw -or (Get-ScheduledTask $worker).State -ne 'Disabled' -or
       (Get-CimInstance Win32_Process -Filter "Name='python.exe'"|Where-Object CommandLine -match 'approved_forge_worker\.py')){
        throw 'Switch must be OFF and worker Disabled and exited'
    }
    if((Get-ScheduledTask $shop).State -ne 'Ready' -or
       (Get-NetTCPConnection -LocalPort 8800 -State Listen -ErrorAction SilentlyContinue)){
        throw 'Shop must be separately approved and stopped'
    }
}
function Quarantine {
    $to="$backup\pycache-$Mode-$([guid]::NewGuid().ToString('N'))"
    [void][IO.Directory]::CreateDirectory($to)
    foreach($dir in $kit,$runtime){
        foreach($stem in 'agent_kit','approved_forge_worker','approved_forge_reservation_summary'){
            Get-ChildItem -LiteralPath "$dir\__pycache__" -File -Filter "$stem.*.pyc" -ErrorAction SilentlyContinue |
                ForEach-Object {[IO.File]::Move($_.FullName,(Join-Path $to $_.Name))}
        }
    }
}
function WriteBytes($target,[byte[]]$data,$mode){
    $f=[IO.File]::Open($target,$mode,'Write','None')
    try{$f.Write($data,0,$data.Length);$f.SetLength($data.Length);$f.Flush($true)}finally{$f.Dispose()}
}
function Replace($src,$dst,$before,$after,$sddl){
    Stopped
    RequireHash $src $after
    RequireHash $dst $before
    if((Get-Acl -LiteralPath $dst).Sddl -cne $sddl){throw "ACL drift: $dst"}
    $old=[IO.File]::ReadAllBytes($dst)
    try{
        WriteBytes $dst ([IO.File]::ReadAllBytes($src)) 'Open'
        RequireHash $dst $after
        if((Get-Acl -LiteralPath $dst).Sddl -cne $sddl){throw "ACL changed: $dst"}
    }catch{
        WriteBytes $dst $old 'Open'
        throw
    }
}
PlanAcl
if($Mode -eq 'Check'){
    Baseline
    & "$root\client-app\runtime\python.exe" -I -B -X utf8 -c "import runpy,sys; p=sys.argv.pop(1);sys.path.insert(0,p);runpy.run_path(p+'/verify_approved_forge.py',run_name='__main__')" `
        $stage --kit-dir $kit --supply "$stage\supply_batch" --supply-stock "$project\tools\supply_stock\logic.py" `
        --sales-project $project --sales-fixtures "$root\tool-forge\isolation\runtime" `
        --real-talk "$project\logs\talk.jsonl" --sales-version 81 --sales-sha $sales `
        --talk-cutoff 1796017730 --diagnostic-cutover --request-id-cutover --reservation-cutover `
        --replacement-pack "$stage\replacement"
    if($LASTEXITCODE -ne 0){throw 'Reservation summary validation failed'}
    Baseline
    'Reservation cutover Check passed; production unchanged'
    return
}
Stopped
if($Mode -eq 'Apply'){
    Baseline
    if((Test-Path -LiteralPath $backup) -or (Get-Content "$project\policy.json" -Raw|ConvertFrom-Json).allow_restock -ne $false){
        throw 'Existing backup or purchasing is not paused'
    }
    [void][IO.Directory]::CreateDirectory($backup,(NewAcl $false))
    $saved=@{}
    foreach($item in $files){
        Copy-Item -LiteralPath $item[0] -Destination "$backup\$($item[3]).py"
        RequireHash "$backup\$($item[3]).py" $item[2]
        $saved[$item[3]]=(Get-Acl -LiteralPath $item[0]).Sddl
    }
    [IO.File]::WriteAllText("$backup\acl.json",($saved|ConvertTo-Json))
    Quarantine
    [void][IO.Directory]::CreateDirectory($summary,(NewAcl $true))
    foreach($dir in $kit,$runtime){
        WriteBytes "$dir\$module" ([IO.File]::ReadAllBytes("$stage\$module")) 'CreateNew'
        RequireHash "$dir\$module" $manifest.$module
    }
    foreach($item in $files){Replace "$stage\$($item[1])" $item[0] $item[2] $manifest.($item[1]) $saved[$item[3]]}
    'Reservation handoff installed; Shop and worker remain stopped'
}else{
    $saved=Get-Content -LiteralPath "$backup\acl.json" -Raw|ConvertFrom-Json
    foreach($item in $files){
        RequireHash "$backup\$($item[3]).py" $item[2]
        if((Hash $item[0]) -notin @($item[2],$manifest.($item[1]))){throw "Unexpected rollback hash: $($item[0])"}
    }
    foreach($dir in $kit,$runtime){if(Test-Path "$dir\$module"){RequireHash "$dir\$module" $manifest.$module}}
    Quarantine
    foreach($item in $files){
        if((Hash $item[0]) -ne $item[2]){
            Replace "$backup\$($item[3]).py" $item[0] $manifest.($item[1]) $item[2] $saved.($item[3])
        }
    }
    foreach($pair in @(@($kit,'shop'),@($runtime,'worker'))){
        if(Test-Path "$($pair[0])\$module"){[IO.File]::Move("$($pair[0])\$module","$backup\$($pair[1])-summary.py")}
    }
    if(Test-Path -LiteralPath $summary){[IO.Directory]::Move($summary,"$backup\retired-shop-state")}
    'Reservation handoff rolled back; no services started'
}
