param([ValidateSet('Check','Apply','Rollback')][string]$Mode='Check')
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$stage=$PSScriptRoot
$root='C:\ProgramData\AquariumMarketApproval'
$kit="$root\client-app\round4"
$project="$root\project"
$forge="$root\tool-forge\approved-forge"
$runtime="$forge\runtime"
$shop='Aquarium Market Shop'
$worker='Aquarium Approved Forge Worker'
$backup="$root\tool-forge\approved-forge-multitool-backup"
$sales='547313131a963fe5e112000ece61479ca2d766ec8d53436a42f7b891bef3af4c'
$kitSha='B690454A17236008CE6284F1F628FB48ACFA7B41FC101F0CAD319744138F8CBF'
$readerSha='B7DDE812CFF099690A63848F41C44A5F8126D83EF8835F06F6BD0DE004759336'
$reader="$runtime\tool_versions.py"
$versions="$project\tools\.versions\supply_stock"
$legacy="$project\tools\supply_stock"
$legacyPaths=@($legacy,"$legacy\forge.json","$legacy\permission.yml","$legacy\logic.py","$legacy\test.py")
$manifest=Get-Content -LiteralPath "$stage\manifest.json" -Raw|ConvertFrom-Json
$files=@(
    @('shop-forge',"$kit\approved_forge.py",'approved_forge.py','ABD91B9FA7654314DB72F1E0712F08D1AF924518E6665F196F81E13641DDD9BD'),
    @('shop-broker',"$kit\approved_forge_broker.py",'approved_forge_broker.py','6B91BA0AA1BF4FCB618FFCDCC18D6679D803D74721CF5A3F8EC5FD87EE667724'),
    @('worker-forge',"$runtime\approved_forge.py",'approved_forge.py','D228A45D8198435B73F7603158CE57AD67D0BFCD8DBFB6CADAA8899B8A43AF61'),
    @('worker-broker',"$runtime\approved_forge_broker.py",'approved_forge_broker.py','D7211F67FCAB071B4292DE44D47143AFF10D14391F69D31D149CE364A783331D'),
    @('worker-main',"$runtime\approved_forge_worker.py",'approved_forge_worker.py','B9E23B20FB914DB507043677DEC7DF43AF170B4C654C314F6773FE2E3D943592'),
    @('worker-runner',"$runtime\approved_forge_fixture_runner.py",'approved_forge_fixture_runner.py','91CAF7E49EA8612E8371AF90354B68286BB6BA2D0D89C0F59E2D60D9D1D1949E')
)
function Hash($p){(Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash}
function RequireHash($p,$h){if((Hash $p) -ne $h){throw "SHA mismatch: $p"}}
foreach($entry in $manifest.PSObject.Properties){
    if($entry.Name -notmatch '^[A-Za-z0-9_.-]+$'){throw 'Invalid manifest path'}
    RequireHash "$stage\$($entry.Name)" $entry.Value
}
foreach($item in $files){RequireHash "$stage\$($item[2])" $manifest.($item[2])}
function AssertSales {
    $r=(Get-Content -LiteralPath "$project\logs\tool_registry.json" -Raw|ConvertFrom-Json).active.sales_handler
    if($r.version -ne 81 -or $r.sha -cne $sales){throw 'v81 sales_handler pin changed'}
}
function Baseline {
    RequireHash "$kit\agent_kit.py" $kitSha
    RequireHash "$kit\tool_versions.py" $readerSha
    foreach($item in $files){RequireHash $item[1] $item[3]}
    if(Test-Path -LiteralPath "$runtime\tool_versions.py"){throw 'Runtime version reader already exists'}
    $reg=(Get-Content -LiteralPath "$project\logs\tool_registry.json" -Raw|ConvertFrom-Json).active
    if($reg.supply_stock.version -ne 7 -or $reg.supply_stock.bundle_sha -ne '46a79f968271b4c84d0f741f836d9ad741e1a60125e42e02ed290c24cf6d3dbb' -or
       $reg.supply_batch.version -ne 1 -or $reg.supply_batch.bundle_sha -ne '3e58d61762e260e17f40c9b678dd623dc61d37d98948ff8284a0bedbbc625c45'){
        throw 'Approved replacement base changed'
    }
}
function PlanAcl {
    $sid=([Security.Principal.NTAccount]::new('NT TASK',$worker)).Translate([Security.Principal.SecurityIdentifier]).Value
    $shopSid=([Security.Principal.NTAccount]::new('NT TASK',$shop)).Translate([Security.Principal.SecurityIdentifier]).Value
    foreach($item in $files){
        $path=$item[1]
        if((Get-Item -LiteralPath $path).Attributes -band [IO.FileAttributes]::ReparsePoint){throw "Redirected path: $path"}
        $acl=Get-Acl -LiteralPath $path
        $copy=[Security.AccessControl.FileSecurity]::new()
        $copy.SetSecurityDescriptorBinaryForm($acl.GetSecurityDescriptorBinaryForm())
        if($copy.Sddl -cne $acl.Sddl){throw "ACL roundtrip mismatch: $path"}
        "ACL plan preserve: $path"
    }
    "ACL plan inherit: $runtime\tool_versions.py"
    $v=Get-Acl -LiteralPath (Split-Path -Parent $versions)
    $rx=[Security.AccessControl.FileSystemRights]::ReadAndExecute
    $oici=[Security.AccessControl.InheritanceFlags]'ContainerInherit,ObjectInherit'
    $rules=@($v.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]))
    if(-not ($rules|Where-Object {$_.IdentityReference.Value -eq $shopSid -and $_.AccessControlType -eq 'Allow' -and
        ($_.InheritanceFlags -band $oici) -eq $oici -and ($_.FileSystemRights -band $rx) -eq $rx})){
        throw 'Shop read permissions would not inherit into the version subtree'
    }
    foreach($path in $legacyPaths){
        if((Get-Item -LiteralPath $path).Attributes -band [IO.FileAttributes]::ReparsePoint){throw "Redirected legacy source: $path"}
        $sec=Get-Acl -LiteralPath $path
        $rights=if($path -eq $legacy){'ReadAttributes'}else{'Read'}
        if($Mode -ne 'Rollback' -and ($sec.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]) |
                Where-Object {$_.IdentityReference.Value -eq $sid})){
            throw "Unexpected pre-existing worker ACE: $path"
        }
        $sec.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
            [Security.Principal.SecurityIdentifier]::new($sid),
            [Security.AccessControl.FileSystemRights]$rights,'Allow'))
        "ACL plan ($rights only): $path"
    }
    "ACL plan exact worker subtree: $versions"
}
PlanAcl
if($Mode -eq 'Check'){
    Baseline
    AssertSales
    & "$root\client-app\runtime\python.exe" -I -B -X utf8 -c "import runpy,sys; p=sys.argv.pop(1);sys.path.insert(0,p);runpy.run_path(p+'/verify_approved_forge.py',run_name='__main__')" `
        $stage --kit-dir $kit --supply "$stage\supply_batch" --supply-stock "$project\tools\supply_stock\logic.py" `
        --sales-project $project --sales-fixtures "$root\tool-forge\isolation\runtime" `
        --real-talk "$project\logs\talk.jsonl" --sales-version 81 --sales-sha $sales `
        --talk-cutoff 1796017730 --diagnostic-cutover --request-id-cutover --replacement-pack "$stage\replacement"
    if($LASTEXITCODE -ne 0){throw 'Multi-tool Check failed'}
    foreach($name in 'supply_stock','supply_batch'){
        & powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "$stage\check-approved-forge-kernel.ps1" `
            -Stage $stage -ReplacementTool $name
        if($LASTEXITCODE -ne 0){throw "Exact package AppContainer failed: $name"}
    }
    Baseline
    AssertSales
    'Multi-tool Check passed; operating files unchanged'
    return
}
function Stopped {
    $sw=Get-Content -LiteralPath "$forge\switch.json" -Raw|ConvertFrom-Json
    if($sw.enabled -isnot [bool] -or $sw.enabled -or (Get-ScheduledTask -TaskName $worker).State -ne 'Disabled' -or
       (Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object CommandLine -match 'approved_forge_worker\.py')){
        throw 'Approved forge must be OFF and its worker stopped'
    }
    if((Get-ScheduledTask -TaskName $shop).State -ne 'Ready' -or
       (Get-NetTCPConnection -LocalPort 8800 -State Listen -ErrorAction SilentlyContinue)){
        throw 'Shop must be separately approved and stopped'
    }
}
function Quarantine {
    foreach($dir in $kit,$runtime){
        $to="$backup\pycache-$Mode-$([guid]::NewGuid().ToString('N'))"
        [void][IO.Directory]::CreateDirectory($to)
        $stems=@('approved_forge','approved_forge_broker')
        if($dir -eq $runtime){$stems+=@('approved_forge_worker','approved_forge_fixture_runner','tool_versions')}
        foreach($stem in $stems){
            Get-ChildItem -LiteralPath "$dir\__pycache__" -File -Filter "$stem.*.pyc" -ErrorAction SilentlyContinue |
                ForEach-Object {[IO.File]::Move($_.FullName,(Join-Path $to $_.Name))}
        }
    }
}
function Swap($src,$dst,$old,$next,$sddl){
    Stopped
    RequireHash $src $next
    RequireHash $dst $old
    if((Get-Acl -LiteralPath $dst).Sddl -cne $sddl){throw "ACL drift: $dst"}
    $bytes=[IO.File]::ReadAllBytes($src)
    $previous=[IO.File]::ReadAllBytes($dst)
    $f=[IO.File]::Open($dst,'Open','ReadWrite','None')
    try{
        $sha=[Security.Cryptography.SHA256]::Create()
        try{
            if([BitConverter]::ToString($sha.ComputeHash($f)).Replace('-','') -ne $old -or
               [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-','') -ne $next -or
               [BitConverter]::ToString($sha.ComputeHash($previous)).Replace('-','') -ne $old){
                throw "Locked hash mismatch: $dst"
            }
        }finally{$sha.Dispose()}
        try{
            $f.Position=0
            $f.Write($bytes,0,$bytes.Length)
            $f.SetLength($bytes.Length)
            $f.Flush($true)
        }catch{
            $f.Position=0
            $f.Write($previous,0,$previous.Length)
            $f.SetLength($previous.Length)
            $f.Flush($true)
            throw
        }
    }finally{$f.Dispose()}
    RequireHash $dst $next
    if((Get-Acl -LiteralPath $dst).Sddl -cne $sddl){throw "ACL changed: $dst"}
}
function Grant($path,$sid,$rights){
    & icacls.exe $path /grant "*${sid}:$rights" /q|Out-Null
    if($LASTEXITCODE -ne 0){throw "ACL update failed: $path"}
}
Stopped
if($Mode -eq 'Apply'){
    Baseline
    AssertSales
    if((Test-Path -LiteralPath $backup) -or (Test-Path -LiteralPath $versions)){throw 'Previous cutover artifacts exist'}
    if((Get-Content -LiteralPath "$project\policy.json" -Raw|ConvertFrom-Json).allow_restock -ne $false){
        throw 'Purchasing must stay paused'
    }
    $acl=[Security.AccessControl.DirectorySecurity]::new()
    $acl.SetAccessRuleProtection($true,$false)
    foreach($who in 'S-1-5-18','S-1-5-32-544'){
        $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
            [Security.Principal.SecurityIdentifier]::new($who),'FullControl','ContainerInherit,ObjectInherit','None','Allow'))
    }
    [void][IO.Directory]::CreateDirectory($backup,$acl)
    $saved=@{}
    foreach($item in $files){
        Copy-Item -LiteralPath $item[1] -Destination "$backup\$($item[0]).py"
        RequireHash "$backup\$($item[0]).py" $item[3]
        $saved[$item[1]]=(Get-Acl -LiteralPath $item[1]).Sddl
    }
    foreach($path in $legacyPaths){$saved[$path]=(Get-Acl -LiteralPath $path).Sddl}
    [IO.File]::WriteAllText("$backup\acl.before.json",($saved|ConvertTo-Json))
    Quarantine
    $stream=[IO.File]::Open($reader,'CreateNew','Write','None')
    try{
        $bytes=[IO.File]::ReadAllBytes("$kit\tool_versions.py")
        $stream.Write($bytes,0,$bytes.Length)
        $stream.Flush($true)
    }finally{$stream.Dispose()}
    RequireHash $reader $readerSha
    $sid=([Security.Principal.NTAccount]::new('NT TASK',$worker)).Translate([Security.Principal.SecurityIdentifier]).Value
    foreach($path in $legacyPaths){Grant $path $sid $(if($path -eq $legacy){'(RA)'}else{'(R)'})}
    [void][IO.Directory]::CreateDirectory($versions)
    Grant $versions $sid '(OI)(CI)(M)'
    foreach($item in $files){Swap "$stage\$($item[2])" $item[1] $item[3] $manifest.($item[2]) $saved[$item[1]]}
    'Multi-tool policy installed; Shop and worker remain stopped'
}else{
    if((Test-Path -LiteralPath "$project\tools\.active\supply_stock.json") -or
       (Get-Content -LiteralPath "$project\tools\.active\supply_batch.json" -Raw|ConvertFrom-Json).bundle_sha -ne
       '3e58d61762e260e17f40c9b678dd623dc61d37d98948ff8284a0bedbbc625c45'){
        throw 'Restore published pointers before file rollback'
    }
    $saved=Get-Content -LiteralPath "$backup\acl.before.json" -Raw|ConvertFrom-Json
    foreach($item in $files){
        RequireHash "$backup\$($item[0]).py" $item[3]
        if((Hash $item[1]) -notin @($item[3],$manifest.($item[2]))){throw "Rollback hash drift: $($item[1])"}
    }
    if(Test-Path -LiteralPath $reader){RequireHash $reader $readerSha}
    Quarantine
    foreach($item in $files){
        if((Hash $item[1]) -ne $item[3]){
            Swap "$backup\$($item[0]).py" $item[1] $manifest.($item[2]) $item[3] $saved.($item[1])
        }
    }
    $sid=([Security.Principal.NTAccount]::new('NT TASK',$worker)).Translate([Security.Principal.SecurityIdentifier]).Value
    foreach($path in @($legacyPaths)+@($versions)){
        if(Test-Path -LiteralPath $path){
            & icacls.exe $path /remove:g "*$sid" /q|Out-Null
            if($LASTEXITCODE -ne 0){throw "ACL removal failed: $path"}
        }
    }
    if(Test-Path -LiteralPath $reader){[IO.File]::Move($reader,"$backup\retired-tool_versions.py")}
    'Multi-tool policy rolled back; Shop and worker remain stopped'
}
