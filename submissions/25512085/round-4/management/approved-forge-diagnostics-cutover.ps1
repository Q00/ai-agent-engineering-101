param([ValidateSet('Check','Apply','Rollback')][string]$Mode='Check')
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$stage=$PSScriptRoot
$root='C:\ProgramData\AquariumMarketApproval'
$kit="$root\client-app\round4"
$project="$root\project"
$broker="$root\tool-forge\approved-forge"
$backup="$root\tool-forge\approved-forge-diagnostics-backup"
$shop='Aquarium Market Shop'
$worker='Aquarium Approved Forge Worker'
$before=@{
    'agent_kit.py'='98E75E81DAA34E7A8C836DB8A1AB3D0959F0E76AF6805DCB9E710936A1BD14BE'
    'approved_forge.py'='D228A45D8198435B73F7603158CE57AD67D0BFCD8DBFB6CADAA8899B8A43AF61'
    'approved_forge_broker.py'='1851981E0E206A7E77553DECA0040ECCB3B85BC5F38BD91D4910D8E825172006'
}
$names=@('approved_forge_broker.py','approved_forge.py','agent_kit.py')
$sales='3a47752eb538de9b5caae7fe3dbfb61aa37632d25e463dc7149bc2aa1a7a587c'
$manifest=Get-Content -LiteralPath "$stage\manifest.json" -Raw|ConvertFrom-Json
function Hash($p){(Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash}
function RequireHash($p,$h){if((Hash $p) -ne $h){throw "Hash mismatch: $p"}}
foreach($entry in $manifest.PSObject.Properties){
    if($entry.Name -notmatch '^[A-Za-z0-9_.-]+$'){throw 'Invalid manifest entry'}
    RequireHash "$stage\$($entry.Name)" $entry.Value
}
foreach($name in $names){RequireHash "$stage\$name" $manifest.$name}
RequireHash "$stage\agent_kit.before.py" $before.'agent_kit.py'
RequireHash "$stage\cutover.ps1" $manifest.'cutover.ps1'
function AssertOff {
    $state=Get-Content -LiteralPath "$broker\switch.json" -Raw|ConvertFrom-Json
    if($state.enabled -isnot [bool] -or $state.enabled -or (Get-ScheduledTask -TaskName $worker).State -ne 'Disabled'){
        throw 'Approved forge must stay off and worker disabled'
    }
}
function AssertSales {
    $r=(Get-Content -LiteralPath "$project\logs\tool_registry.json" -Raw|ConvertFrom-Json).active.sales_handler
    if($r.version -ne 80 -or $r.sha -cne $sales){throw 'v80 pin changed; revalidate before cutover'}
}
function Stopped {
    AssertOff
    if((Get-ScheduledTask -TaskName $shop).State -ne 'Ready' -or
       (Get-NetTCPConnection -LocalPort 8800 -State Listen -ErrorAction SilentlyContinue)){
        throw 'Shop must be separately approved and stopped'
    }
}
function PlanAcl {
    $sid=([Security.Principal.NTAccount]::new('NT TASK',$shop)).Translate([Security.Principal.SecurityIdentifier]).Value
    foreach($name in $names){
        $path="$kit\$name"
        if((Get-Item -LiteralPath $path).Attributes -band [IO.FileAttributes]::ReparsePoint){throw "Redirected: $path"}
        $acl=Get-Acl -LiteralPath $path
        $copy=[Security.AccessControl.FileSecurity]::new()
        $copy.SetSecurityDescriptorBinaryForm($acl.GetSecurityDescriptorBinaryForm())
        $rules=@($acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier])|
            Where-Object {$_.IdentityReference.Value -eq $sid})
        $read=[Security.AccessControl.FileSystemRights]::Read
        $write=[Security.AccessControl.FileSystemRights]::Write
        if($copy.Sddl -cne $acl.Sddl -or $rules.Count -ne 1 -or $rules[0].AccessControlType -ne 'Allow' -or
           ($rules[0].FileSystemRights -band $read) -ne $read -or ($rules[0].FileSystemRights -band $write) -ne 0){
            throw "Kit file ACL changed: $path"
        }
        "ACL dry run: $path (write bytes only; preserve descriptor)"
    }
}
function Quarantine {
    $to="$backup\pycache-$Mode-$([guid]::NewGuid().ToString('N'))"
    [void][IO.Directory]::CreateDirectory($to)
    foreach($name in $names){
        $stem=[IO.Path]::GetFileNameWithoutExtension($name)
        Get-ChildItem -LiteralPath "$kit\__pycache__" -File -Filter "$stem.*.pyc" -ErrorAction SilentlyContinue|
            ForEach-Object {[IO.File]::Move($_.FullName,(Join-Path $to $_.Name))}
    }
}
function Swap($source,$dst,$old,$next,$expectedAcl){
    Stopped
    RequireHash $source $next
    RequireHash $dst $old
    if((Get-Acl -LiteralPath $dst).Sddl -cne $expectedAcl){throw "ACL drift: $dst"}
    $bytes=[IO.File]::ReadAllBytes($source)
    $file=[IO.File]::Open($dst,'Open','ReadWrite','None')
    try{
        $sha=[Security.Cryptography.SHA256]::Create()
        try{
            if([BitConverter]::ToString($sha.ComputeHash($file)).Replace('-','') -ne $old -or
               [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-','') -ne $next){throw 'Locked hash mismatch'}
        }finally{$sha.Dispose()}
        $file.Position=0
        $file.Write($bytes,0,$bytes.Length)
        $file.SetLength($bytes.Length)
        $file.Flush($true)
    }finally{$file.Dispose()}
    RequireHash $dst $next
    if((Get-Acl -LiteralPath $dst).Sddl -cne $expectedAcl){throw "ACL changed: $dst"}
}
AssertOff
PlanAcl
if($Mode -eq 'Check'){
    foreach($name in $names){RequireHash "$kit\$name" $before.$name}
    AssertSales
    & "$root\client-app\runtime\python.exe" -I -B -X utf8 -c "import runpy,sys; p=sys.argv.pop(1);sys.path.insert(0,p);runpy.run_path(p+'/verify_approved_forge.py',run_name='__main__')" `
        $stage --kit-dir $kit --supply "$stage\supply_batch" --supply-stock "$project\tools\supply_stock\logic.py" `
        --sales-project $project --sales-fixtures "$root\tool-forge\isolation\runtime" `
        --real-talk "$project\logs\talk.jsonl" --sales-version 80 --sales-sha $sales --diagnostic-cutover
    if($LASTEXITCODE -ne 0){throw 'Diagnostic cutover check failed'}
    foreach($name in $names){RequireHash "$kit\$name" $before.$name}
    AssertSales
    AssertOff
    'Diagnostic cutover Check passed; operating files unchanged'
    return
}
Stopped
if($Mode -eq 'Apply'){
    AssertSales
    foreach($name in $names){RequireHash "$kit\$name" $before.$name}
    if(Test-Path -LiteralPath $backup){throw 'Existing diagnostic cutover backup'}
    $acl=[Security.AccessControl.DirectorySecurity]::new()
    $acl.SetAccessRuleProtection($true,$false)
    foreach($sid in 'S-1-5-18','S-1-5-32-544'){
        $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
            [Security.Principal.SecurityIdentifier]::new($sid),'FullControl','ContainerInherit,ObjectInherit','None','Allow'))
    }
    [void][IO.Directory]::CreateDirectory($backup,$acl)
    $sddls=@{}
    foreach($name in $names){
        Copy-Item -LiteralPath "$kit\$name" -Destination "$backup\$name"
        RequireHash "$backup\$name" $before.$name
        $sddls[$name]=(Get-Acl -LiteralPath "$kit\$name").Sddl
    }
    [IO.File]::WriteAllText("$backup\original-acl.json",($sddls|ConvertTo-Json))
    Quarantine
    foreach($name in $names){Swap "$stage\$name" "$kit\$name" $before.$name $manifest.$name $sddls[$name]}
    'Diagnostics installed; Shop and worker not started'
}else{
    $sddls=Get-Content -LiteralPath "$backup\original-acl.json" -Raw|ConvertFrom-Json
    foreach($name in $names){
        RequireHash "$backup\$name" $before.$name
        if((Hash "$kit\$name") -notin @($before.$name,$manifest.$name) -or
           (Get-Acl -LiteralPath "$kit\$name").Sddl -cne $sddls.$name){throw "Unexpected rollback baseline: $name"}
    }
    Quarantine
    foreach($name in $names){
        if((Hash "$kit\$name") -ne $before.$name){Swap "$backup\$name" "$kit\$name" $manifest.$name $before.$name $sddls.$name}
    }
    'Diagnostics rolled back; Shop and worker not started'
}
