param(
    [ValidateSet('Check','Apply','Rollback')][string]$Mode='Check',
    [string]$ExpectedAgentSha,
    [switch]$StageDisabledOnly,
    [string]$CloneRoot
)
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$stage=$PSScriptRoot
trap {
    $failure=$_
    if($Mode -eq 'Apply'){
        try{[IO.File]::AppendAllText("$stage\apply.log",
            "$([DateTimeOffset]::Now.ToString('o')) STDERR $($_.Exception.Message) | $($_.ScriptStackTrace)`r`n")}catch{}
    }
    throw $failure
}
$a='C:\ProgramData\AquariumMarketApproval'
$live=$a
$isClone=[bool]$CloneRoot
if($isClone){
    $dir=Get-Item -LiteralPath $CloneRoot
    if($dir.Name -notmatch '^approved-cutover-fixture-[a-f0-9]{32}$' -or
       $dir.Parent.FullName -ne (Get-Item -LiteralPath 'C:\Users\Aquarium\AppData\Local\Temp').FullName -or
       ($dir.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
       -not (Test-Path -LiteralPath "$($dir.FullName)\.fixture")){
        throw 'Not an isolated cutover fixture'
    }
    $a=$dir.FullName
    if(Get-ChildItem -LiteralPath $a -Force -Recurse -Attributes ReparsePoint){throw 'Redirected fixture member'}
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
function GetAclPlan($directory,$files){
    $parent=Get-Acl -LiteralPath $directory
    $raw=[Security.AccessControl.RawSecurityDescriptor]::new($parent.Sddl)
    if($null -eq $raw.DiscretionaryAcl){throw 'Missing kit parent DACL'}
    $expected=@()
    foreach($ace in $raw.DiscretionaryAcl){
        if((([int]$ace.AceFlags) -band ([int][Security.AccessControl.AceFlags]::ObjectInherit)) -eq 0){continue}
        if($ace -isnot [Security.AccessControl.CommonAce] -or $ace.IsCallback -or
           $ace.SecurityIdentifier.Value -in 'S-1-3-0','S-1-3-1'){
            throw 'Unsupported file inheritance rule; review before cutover'
        }
        $expected+= "$($ace.AceQualifier)|$($ace.SecurityIdentifier.Value)|$($ace.AccessMask)|Inherited"
    }
    $shopSid=(TaskSid $Shop).Value
    if("AccessAllowed|$shopSid|1179817|Inherited" -notin $expected -or
       'AccessAllowed|S-1-5-32-544|2032127|Inherited' -notin $expected -or
       'AccessAllowed|S-1-5-18|2032127|Inherited' -notin $expected -or $expected.Count -ne 4 -or
       'AccessAllowed|S-1-3-4|1179648|Inherited' -notin $expected){
        throw 'Kit parent does not project the reviewed Shop/Admin/SYSTEM/OWNER RIGHTS access'
    }
    foreach($file in $files){
        $acl=Get-Acl -LiteralPath $file
        $roundTrip=[Security.AccessControl.FileSecurity]::new()
        $roundTrip.SetSecurityDescriptorBinaryForm($acl.GetSecurityDescriptorBinaryForm())
        if($roundTrip.Sddl -cne $acl.Sddl){throw "Cannot preserve existing descriptor: $file"}
        Write-Host "ACL dry run: $file -> preserve original owner/group/DACL and inheritance"
    }
    Write-Host "ACL dry run: $directory\approved_forge_broker.py -> inherit verified parent file ACEs, never copy sibling ACL"
    return ($expected -join ';')
}
function AssertInheritedFileAcl($file,$plan){
    $acl=Get-Acl -LiteralPath $file
    $raw=[Security.AccessControl.RawSecurityDescriptor]::new($acl.Sddl)
    if($acl.AreAccessRulesProtected -or $null -eq $raw.DiscretionaryAcl){throw "New file is not inheriting: $file"}
    $actual=@(foreach($ace in $raw.DiscretionaryAcl){
        if($ace -isnot [Security.AccessControl.CommonAce] -or $ace.IsCallback -or
           $ace.AceFlags -ne [Security.AccessControl.AceFlags]::Inherited){throw "Unexpected new file ACE: $file"}
        "$($ace.AceQualifier)|$($ace.SecurityIdentifier.Value)|$($ace.AccessMask)|Inherited"
    })
    if((($actual|Sort-Object) -join ';') -cne ((($plan -split ';')|Sort-Object) -join ';')){
        throw "New file inherited ACL mismatch: $file"
    }
}
foreach($p in $manifest.PSObject.Properties){
    if($p.Name -notmatch '^[A-Za-z0-9_.-]+$'){throw 'Bad manifest filename'}
    RequireHash "$stage\$($p.Name)" $p.Value
}
$beforeHash=Hash "$stage\agent_kit.before.py"
$phase2=$beforeHash -eq $disabledBaseline
if(-not $phase2){RequireHash "$stage\agent_kit.before.py" $baseline}
if($phase2){
    $psFiles=@('cutover.ps1','approved-forge-install.ps1','approved-forge-ops.ps1','switch-on.ps1',
        'switch-off.ps1','restore-pointer.ps1','dryrun.ps1')
    foreach($file in $psFiles){
        RequireHash "$stage\$file" $manifest.$file
        $tokens=$null;$err=$null
        [void][Management.Automation.Language.Parser]::ParseFile("$stage\$file",[ref]$tokens,[ref]$err)
        if($err.Count){throw "PowerShell syntax error ($file): $($err[0].Message)"}
    }
    . "$stage\approved-forge-ops.ps1"
    . "$stage\approved-forge-install.ps1"
    if($isClone){
        $AQ=$a
        $Project="$a\project"
        $Forge="$a\tool-forge\approved-forge"
        $Switch="$Forge\switch.json"
        $Runtime="$Forge\runtime"
        $Worker="AQ Forge $($dir.Name)"
    }
    if($Forge -cne "$a\tool-forge\approved-forge" -or $Project -cne "$a\project" -or
       $Switch -cne "$Forge\switch.json" -or $Runtime -cne "$Forge\runtime"){
        throw 'Phase 2 path contract mismatch'
    }
    $moduleBefore='5AF2D432B8DF70E5997AC19FA500FAB9BA070EE43FC9EE77A38752523D296DBE'
    $runnerHash='0302B77C85EFA223302B4C0CEB6192C9BF1CDDC50F1A3F332E07D814BA4A6002'
    $isolationHash='D094183704566362588C77D25104EAD2033D120483ECA87927F20E2DD2D7DF10'
    $stockHash='C0393EFD82BCC8BB5D8FB16DC205862D3D8CF5E9A99B67D5EF3FB844D3095FCD'
    RequireHash "$kit\forge_runner.py" $runnerHash
    RequireHash "$live\tool-forge\isolation\runtime\isolated_run.py" $isolationHash
    RequireHash "$project\tools\supply_stock\logic.py" $stockHash
    $settingsCmd=Get-Command New-ScheduledTaskSettingsSet
    foreach($parameter in 'Disable','RestartCount','RestartInterval','ExecutionTimeLimit'){
        if(-not $settingsCmd.Parameters.ContainsKey($parameter)){throw "Scheduled task flag missing: $parameter"}
    }
    $pins=@{
        'permission.yml'='45152095d1b7999219473f347fba24c129ef97a419b20f4c3e846425f5dc18f5'
        'logic.py'='025a5c5f013696ebddbd3c26b38394e7a6a533b5f5b1ca5f5e0e63c5cf0cc394'
        'test.py'='1d5d74f65f11426393f4d98ed7e905d0a7f2f78826c7b98a508dac60ab40b3d8'
    }
    foreach($name in $pins.Keys){RequireHash "$stage\supply_batch\$name" $pins[$name]}
    if($Mode -ne 'Rollback'){RequireHash $module $moduleBefore}
    foreach($file in "$project\logs\talk.jsonl","$project\logs\forge.jsonl","$project\reserved_units.json","$project\policy.json",
        "$project\tools\.active","$project\tools\.versions"){
        $item=Get-Item -LiteralPath $file
        if($item.Attributes -band [IO.FileAttributes]::ReparsePoint){throw "Redirected input: $file"}
    }
    if($Mode -ne 'Rollback'){$aclPlan=GetAclPlan $kit @($kitFile,$module)}
}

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
            if((Test-Path -LiteralPath $Forge) -or (Get-ScheduledTask -TaskName $Worker -ErrorAction SilentlyContinue) -or
               (Test-Path -LiteralPath "$project\tools\.active\supply_batch.json")){
                throw 'Unexpected pre-Apply pilot state'
            }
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
    foreach($n in 'agent_kit','approved_forge','approved_forge_broker'){
        Get-ChildItem -LiteralPath "$kit\__pycache__" -File -Filter "$n.*.pyc" -ErrorAction SilentlyContinue |
            ForEach-Object{[IO.File]::Move($_.FullName,(Join-Path $q $_.Name))}
    }
}
function ReplaceVerified($src,$dst,$old,$new,$vault){
    RequireStopped
    RequireHash $src $new
    RequireHash $dst $old
    $acl=Get-Acl -LiteralPath $dst
    if($phase2){
        # Preserve the original NTFS file object and descriptor. Neither a rename
        # nor a Set-Acl call can normalize the ACL in this data-only replacement.
        $newBytes=[IO.File]::ReadAllBytes($src)
        $oldBytes=[IO.File]::ReadAllBytes($dst)
        RequireStopped
        RequireHash $dst $old
        if((Get-Acl -LiteralPath $dst).Sddl -cne $acl.Sddl){throw "ACL changed before write: $dst"}
        $file=[IO.File]::Open($dst,'Open','ReadWrite','None')
        try{
            $sha=[Security.Cryptography.SHA256]::Create()
            try{
                $current=[BitConverter]::ToString($sha.ComputeHash($file)).Replace('-','')
                if($current -ne $old -or [BitConverter]::ToString($sha.ComputeHash($oldBytes)).Replace('-','') -ne $old -or
                   [BitConverter]::ToString($sha.ComputeHash($newBytes)).Replace('-','') -ne $new){throw 'Locked file hash changed'}
                try{
                    $file.Position=0
                    $file.Write($newBytes,0,$newBytes.Length)
                    $file.SetLength($newBytes.Length)
                    $file.Flush($true)
                }catch{
                    $file.Position=0
                    $file.Write($oldBytes,0,$oldBytes.Length)
                    $file.SetLength($oldBytes.Length)
                    $file.Flush($true)
                    throw
                }
            }finally{$sha.Dispose()}
        }finally{$file.Dispose()}
        RequireHash $dst $new
        if((Get-Acl -LiteralPath $dst).Sddl -cne $acl.Sddl){throw "Exact destination ACL mismatch: $dst"}
        return
    }
    $tmp="$vault\pending-$([guid]::NewGuid().ToString('N'))"
    [IO.File]::Copy($src,$tmp,$false)
    [IO.File]::SetLastWriteTimeUtc($tmp,[DateTime]::UtcNow)
    RequireHash $dst $old
    [IO.File]::Replace($tmp,$dst,"$vault\displaced-$([guid]::NewGuid().ToString('N'))")
    Set-Acl -LiteralPath $dst -AclObject $acl
    RequireHash $dst $new
    if((Get-Acl -LiteralPath $dst).Sddl -ne $acl.Sddl){throw 'Destination ACL mismatch'}
}
function SetExactFileAcl($path,$acl){
    # Set-Acl normalizes inherited ACEs against the parent. SetFileSecurity
    # preserves the original owner/group/DACL bytes, including inheritance.
    if(-not ('AqCutoverFileSecurity' -as [type])){
        Add-Type -TypeDefinition @'
using System.Runtime.InteropServices;
public static class AqCutoverFileSecurity {
    [DllImport("advapi32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
    public static extern bool SetFileSecurity(string path, uint info, byte[] acl);
}
'@
    }
    if((Get-Acl -LiteralPath $path).Sddl -ceq $acl.Sddl){return}
    $info=[uint32]7
    if($acl.AreAccessRulesProtected){$info=[uint32]2147483655}
    if(-not [AqCutoverFileSecurity]::SetFileSecurity($path,$info,$acl.GetSecurityDescriptorBinaryForm())){
        throw [ComponentModel.Win32Exception]::new([Runtime.InteropServices.Marshal]::GetLastWin32Error())
    }
    if((Get-Acl -LiteralPath $path).Sddl -cne $acl.Sddl){throw "Exact file ACL mismatch: $path"}
}
function ApplyLog($message){
    [IO.File]::AppendAllText("$stage\apply.log",("$([DateTimeOffset]::Now.ToString('o')) $message`r`n"))
}
RequireStopped
if($phase2){
    $vault="$a\tool-forge\approved-forge-phase2-backup-r3"
    $brokerModule="$kit\approved_forge_broker.py"
    $aclTargets=@($project,"$project\tools\.active","$project\tools\.versions","$project\tools","$project\logs",
        "$project\logs\talk.jsonl","$project\reserved_units.json","$project\policy.json","$project\logs\forge.jsonl")
    if($Mode -eq 'Apply'){
      $step='baseline'
      try{
        ApplyLog "Apply start: $a"
        if((Test-Path -LiteralPath $vault) -or (Test-Path -LiteralPath $brokerModule) -or
           (Test-Path -LiteralPath $Forge) -or (Get-ScheduledTask -TaskName $Worker -ErrorAction SilentlyContinue) -or
           (Test-Path -LiteralPath "$project\tools\.active\supply_batch.json") -or
           (Test-Path -LiteralPath "$project\tools\.versions\supply_batch") -or
           (Test-Path -LiteralPath "$project\tools\supply_batch")){
            throw 'Phase 2 baseline changed'
        }
        RequireHash $kitFile $beforeHash
        $vaultAcl=[Security.AccessControl.DirectorySecurity]::new()
        $vaultAcl.SetAccessRuleProtection($true,$false)
        foreach($sid in 'S-1-5-18','S-1-5-32-544'){
            $vaultAcl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
                [Security.Principal.SecurityIdentifier]::new($sid),'FullControl','ContainerInherit,ObjectInherit','None','Allow'))
        }
        [void][IO.Directory]::CreateDirectory($vault,$vaultAcl)
        Copy-Item -LiteralPath $kitFile -Destination "$vault\agent_kit.py"
        Copy-Item -LiteralPath $module -Destination "$vault\approved_forge.py"
        foreach($name in 'agent_kit.py','approved_forge.py'){
            [IO.File]::WriteAllBytes("$vault\$name.acl",(Get-Acl -LiteralPath "$kit\$name").GetSecurityDescriptorBinaryForm())
        }
        RequireHash "$vault\agent_kit.py" $beforeHash
        RequireHash "$vault\approved_forge.py" $moduleBefore
        $saved=@{}
        foreach($path in $aclTargets){$saved[$path]=(Get-Acl -LiteralPath $path).Sddl}
        [IO.File]::WriteAllText("$vault\acl.before.json",($saved|ConvertTo-Json))
        $step='bytecode quarantine'
        ApplyLog $step
        Quarantine $vault
        $step='create broker module with parent ACL'
        ApplyLog $step
        $aclPlan=GetAclPlan $kit @($kitFile,$module)
        $stream=[IO.File]::Open($brokerModule,'CreateNew','Write','None')
        try{
            $raw=[IO.File]::ReadAllBytes("$stage\approved_forge_broker.py")
            $stream.Write($raw,0,$raw.Length)
            $stream.Flush($true)
        }finally{$stream.Dispose()}
        AssertInheritedFileAcl $brokerModule $aclPlan
        RequireHash $brokerModule $manifest.'approved_forge_broker.py'
        $step='replace approved_forge.py'
        ApplyLog $step
        ReplaceVerified "$stage\approved_forge.py" $module $moduleBefore $manifest.'approved_forge.py' $vault
        $step='replace agent_kit.py'
        ApplyLog $step
        ReplaceVerified "$stage\agent_kit.py" $kitFile $beforeHash $manifest.'agent_kit.py' $vault
        $step='install disabled worker'
        ApplyLog $step
        InstallForgeWorker $stage 2>> "$stage\apply.log"
        $saved=@{}
        foreach($path in $aclTargets){$saved[$path]=(Get-Acl -LiteralPath $path).Sddl}
        [IO.File]::WriteAllText("$vault\acl.after.json",($saved|ConvertTo-Json))
        ApplyLog 'Apply complete'
        'Phase 2 installed default-off; Shop and broker were not started'
      }catch{
        $failure=$_
        try{ApplyLog "ERROR [$step] $($failure.Exception.Message) | $($failure.ScriptStackTrace)"}catch{}
        throw $failure
      }
    }else{
        RequireHash "$vault\agent_kit.py" $beforeHash
        RequireHash "$vault\approved_forge.py" $moduleBefore
        if(Test-Path -LiteralPath "$project\tools\.active\supply_batch.json"){throw 'Switch off and restore the pilot pointer first'}
        if((Test-Path -LiteralPath $Switch) -and (SwitchState)){throw 'Switch off before rollback'}
        $task=Get-ScheduledTask -TaskName $Worker -ErrorAction SilentlyContinue
        if($task -and ($task.State -eq 'Running' -or $task.Actions.Execute -cne "$Runtime\python.exe")){
            throw 'Worker running or task identity changed'
        }
        $backup=Get-Content -LiteralPath "$vault\acl.before.json" -Raw|ConvertFrom-Json
        $after=$null
        if(Test-Path -LiteralPath "$vault\acl.after.json"){
            $after=Get-Content -LiteralPath "$vault\acl.after.json" -Raw|ConvertFrom-Json
            foreach($path in $aclTargets){
                if((Get-Acl -LiteralPath $path).Sddl -notin $after.$path,$backup.$path){throw "ACL drift: $path"}
            }
        }
        foreach($pair in @(@($kitFile,$beforeHash,$manifest.'agent_kit.py'),@($module,$moduleBefore,$manifest.'approved_forge.py'))){
            if((Hash $pair[0]) -notin $pair[1],$pair[2]){throw "Unexpected active hash: $($pair[0])"}
        }
        if(Test-Path -LiteralPath $brokerModule){RequireHash $brokerModule $manifest.'approved_forge_broker.py'}
        if($task){Unregister-ScheduledTask -TaskName $Worker -Confirm:$false}
        Quarantine $vault
        if((Hash $kitFile) -ne $beforeHash){
            ReplaceVerified "$vault\agent_kit.py" $kitFile $manifest.'agent_kit.py' $beforeHash $vault
        }
        if((Hash $module) -ne $moduleBefore){
            ReplaceVerified "$vault\approved_forge.py" $module $manifest.'approved_forge.py' $moduleBefore $vault
        }
        foreach($name in 'agent_kit.py','approved_forge.py'){
            $exact=[Security.AccessControl.FileSecurity]::new()
            $exact.SetSecurityDescriptorBinaryForm([IO.File]::ReadAllBytes("$vault\$name.acl"))
            if((Get-Acl -LiteralPath "$kit\$name").Sddl -cne $exact.Sddl){throw "Rollback ACL drift: $name"}
        }
        if(Test-Path -LiteralPath $brokerModule){[IO.File]::Move($brokerModule,"$vault\retired-broker.py")}
        foreach($path in $aclTargets){
            $acl=Get-Acl -LiteralPath $path
            if($acl.Sddl -ne $backup.$path){
                $acl.SetSecurityDescriptorSddlForm($backup.$path)
                Set-Acl -LiteralPath $path -AclObject $acl
            }
        }
        if(Test-Path -LiteralPath $Switch){[IO.File]::Delete($Switch)}
        if(Test-Path -LiteralPath $Forge){[IO.Directory]::Move($Forge,"$vault\retired-forge")}
        'Phase 2 rolled back; Shop remains stopped and evidence retained'
    }
    return
}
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
