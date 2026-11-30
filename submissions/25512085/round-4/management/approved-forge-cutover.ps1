param(
    [ValidateSet('Check','Apply','Rollback')][string]$Mode='Check',
    [string]$ExpectedAgentSha,
    [switch]$StageDisabledOnly,
    [string]$CloneRoot
)
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$stage=$PSScriptRoot
$a='C:\ProgramData\AquariumMarketApproval'
$isClone=[bool]$CloneRoot
if($isClone){
    $dir=Get-Item -LiteralPath $CloneRoot
    if($dir.Name -notmatch '^approved-cutover-fixture-[a-f0-9]{32}$' -or
       ($dir.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
       -not (Test-Path -LiteralPath "$($dir.FullName)\.fixture")){
        throw 'Not an isolated cutover fixture'
    }
    $a=$dir.FullName
}
$kit="$a\client-app\round4"
$project="$a\project"
$agent="$project\agent.json"
$kitFile="$kit\agent_kit.py"
$module="$kit\approved_forge.py"
$manifest=Get-Content -LiteralPath "$stage\manifest.json" -Raw | ConvertFrom-Json
$baseline='95CF7ADEF0631D2B855E1A429AC529BE4509477A2D4FA8311DA2D2ADF0646D91'
$disabledBaseline='96C43D6B009A59DE4284528BCD00BF255164261523906F6A1F15A5E817301581'
function Hash($p){ (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash }
function RequireHash($p,$expected){
    if((Hash $p) -ne $expected){throw "File fingerprint changed: $p"}
}
foreach($p in $manifest.PSObject.Properties){
    if($p.Name -notmatch '^[A-Za-z0-9_.-]+$'){throw 'Bad manifest filename'}
    RequireHash "$stage\$($p.Name)" $p.Value
}
$beforeHash=Hash "$stage\agent_kit.before.py"
$phase2=$beforeHash -eq $disabledBaseline
if(-not $phase2){RequireHash "$stage\agent_kit.before.py" $baseline}
if($phase2 -and $Mode -ne 'Check'){throw 'Phase 2 writes remain locked: worker and idle/ACL handoff not accepted'}

if($Mode -eq 'Check'){
    if($isClone){throw 'Check requires the real runtime (it only uses disposable fixtures)'}
    RequireHash $kitFile $beforeHash
    $verifyArgs=@($stage,'--kit-dir',$kit,'--supply',"$stage\supply_batch",
        '--supply-stock',"$project\tools\supply_stock\logic.py")
    $previousKernelStage=$env:AQ_APPROVED_FORGE_KERNEL_STAGE
    try{
        if($phase2){
            $verifyArgs+=@('--sales-project',$project,'--sales-fixtures',"$a\tool-forge\isolation\runtime")
            $env:AQ_APPROVED_FORGE_KERNEL_STAGE=$stage
        }
        & "$a\client-app\runtime\python.exe" -I -B -X utf8 -c "import runpy,sys; p=sys.argv.pop(1);sys.path.insert(0,p);runpy.run_path(p+'/verify_approved_forge.py',run_name='__main__')" @verifyArgs
        if($LASTEXITCODE -ne 0){throw 'Acceptance failed'}
        RequireHash $kitFile $beforeHash
    }finally{
        $env:AQ_APPROVED_FORGE_KERNEL_STAGE=$previousKernelStage
    }
    'Check passed; no production files or bytecode changed'
    return
}

function RequireStopped(){
    if(-not $isClone -and ((Get-ScheduledTask -TaskName 'Aquarium Market Shop').State -ne 'Ready' -or
       (Get-NetTCPConnection -LocalPort 8800 -State Listen -ErrorAction SilentlyContinue))){
        throw 'Main must separately approve and stop Shop before file cutover'
    }
}
function Quarantine($vault){
    $q="$vault\pycache-$Mode-$([guid]::NewGuid().ToString('N'))"
    [void][IO.Directory]::CreateDirectory($q)
    foreach($n in 'agent_kit','approved_forge'){
        Get-ChildItem -LiteralPath "$kit\__pycache__" -File -Filter "$n.*.pyc" -ErrorAction SilentlyContinue |
            ForEach-Object{[IO.File]::Move($_.FullName,(Join-Path $q $_.Name))}
    }
}
function ReplaceVerified($src,$dst,$old,$new,$vault){
    RequireStopped
    RequireHash $src $new
    RequireHash $dst $old
    $acl=Get-Acl -LiteralPath $dst
    $tmp="$vault\pending-$([guid]::NewGuid().ToString('N'))"
    [IO.File]::Copy($src,$tmp,$false)
    [IO.File]::SetLastWriteTimeUtc($tmp,[DateTime]::UtcNow)
    RequireHash $dst $old
    [IO.File]::Replace($tmp,$dst,"$vault\displaced-$([guid]::NewGuid().ToString('N'))")
    Set-Acl -LiteralPath $dst -AclObject $acl
    RequireHash $dst $new
    if((Get-Acl -LiteralPath $dst).Sddl -ne $acl.Sddl){throw 'Destination ACL mismatch'}
}
RequireStopped
$vault="$a\tool-forge\approved-forge-cutover-backup"
$record="$vault\cutover.json"
if($Mode -eq 'Apply'){
    if(-not $StageDisabledOnly){throw 'Apply requires -StageDisabledOnly: no live broker is armed'}
    if($ExpectedAgentSha -notmatch '^[a-fA-F0-9]{64}$'){throw 'Supply the reviewed agent.json SHA'}
    RequireHash $agent $ExpectedAgentSha
    RequireHash $kitFile $baseline
    if((Test-Path -LiteralPath $vault) -or (Test-Path -LiteralPath $module)){throw 'Existing cutover state'}
    $vaultAcl=[Security.AccessControl.DirectorySecurity]::new()
    $vaultAcl.SetAccessRuleProtection($true,$false)
    foreach($id in 'S-1-5-18','S-1-5-32-544'){
        $vaultAcl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
            [Security.Principal.SecurityIdentifier]::new($id),'FullControl','ContainerInherit,ObjectInherit','None','Allow'))
    }
    [void][IO.Directory]::CreateDirectory($vault,$vaultAcl)
    $acl=Get-Acl -LiteralPath $vault
    if(-not $acl.AreAccessRulesProtected -or $acl.Access.Count -ne 2){throw 'Backup ACL mismatch'}
    Copy-Item -LiteralPath $agent -Destination "$vault\agent.before.json"
    Copy-Item -LiteralPath $kitFile -Destination "$vault\kit.before.py"
    RequireHash "$vault\agent.before.json" $ExpectedAgentSha
    RequireHash "$vault\kit.before.py" $baseline
    $doc=[IO.File]::ReadAllText("$vault\agent.before.json")|ConvertFrom-Json
    if($doc.goal -isnot [string]){throw 'Invalid agent goal'}
    $guidance=[IO.File]::ReadAllText("$stage\agent.goal.append.txt")
    if(-not $doc.goal.Contains($guidance)){$doc.goal=$doc.goal.TrimEnd()+"`n"+$guidance}
    $encoded=$doc|ConvertTo-Json -Depth 64
    $null=$encoded|ConvertFrom-Json
    [IO.File]::WriteAllText("$vault\agent.after.json",$encoded,[Text.UTF8Encoding]::new($false))
    $nextAgent=Hash "$vault\agent.after.json"
    [IO.File]::WriteAllText($record,(@{agentBefore=$ExpectedAgentSha;agentAfter=$nextAgent;
        kitBefore=$baseline;kitAfter=$manifest.'agent_kit.py';module=$manifest.'approved_forge.py'}|ConvertTo-Json))
    Quarantine $vault
    [IO.File]::Copy("$stage\approved_forge.py",$module,$false)
    RequireHash $module $manifest.'approved_forge.py'
    ReplaceVerified "$stage\agent_kit.py" $kitFile $baseline $manifest.'agent_kit.py' $vault
    ReplaceVerified "$vault\agent.after.json" $agent $ExpectedAgentSha $nextAgent $vault
    'Applied disabled scaffold only; Shop remains stopped'
}else{
    $r=Get-Content -LiteralPath $record -Raw|ConvertFrom-Json
    RequireHash "$vault\kit.before.py" $r.kitBefore
    RequireHash "$vault\agent.before.json" $r.agentBefore
    RequireHash $kitFile $r.kitAfter
    RequireHash $agent $r.agentAfter
    RequireHash $module $r.module
    Quarantine $vault
    ReplaceVerified "$vault\kit.before.py" $kitFile $r.kitAfter $r.kitBefore $vault
    ReplaceVerified "$vault\agent.before.json" $agent $r.agentAfter $r.agentBefore $vault
    RequireHash $module $r.module
    [IO.File]::Move($module,"$vault\approved_forge.disabled.py")
    'Rollback verified; Shop remains stopped'
}
