$ErrorActionPreference='Stop'
$ui=Join-Path (Split-Path $PSScriptRoot) 'app\market-control'
$key=Join-Path $HOME '.ssh\aquarium_ed25519'
$target='aquarium@100.98.163.51'
$opts=@('-i',$key,'-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes','-o','ForwardAgent=no','-o','ConnectTimeout=5')
$tag=[guid]::NewGuid().ToString('N')
$leaf="radar-$tag.json"
$installer="radar-$tag.ps1"
$bundle=@{}
foreach($n in 'index.html','radar.css','radar.js','market_control_feed.py'){
    $p=if($n -eq 'market_control_feed.py'){Join-Path $PSScriptRoot $n}else{Join-Path $ui $n}
    $bundle[$n]=@{data=[Convert]::ToBase64String([IO.File]::ReadAllBytes($p));sha=(Get-FileHash -LiteralPath $p).Hash}
}
$local=Join-Path ([IO.Path]::GetTempPath()) $leaf
try{
    [IO.File]::WriteAllText($local,($bundle|ConvertTo-Json -Compress))
    $script=Join-Path $PSScriptRoot 'install_market_control.ps1'
    foreach($pair in @(@($local,$leaf),@($script,$installer))){
        & scp.exe -q -B @opts $pair[0] "${target}:$($pair[1])"
        if($LASTEXITCODE){throw 'Asset transfer failed'}
    }
    $hash=(Get-FileHash -LiteralPath $script).Hash
    $runner=@'
$ErrorActionPreference='Stop';$ProgressPreference='SilentlyContinue'
$f=Join-Path $HOME '__INSTALLER__';$bundle=Join-Path $HOME '__BUNDLE__'
if((Get-FileHash -LiteralPath $f).Hash -ine '__HASH__'){throw 'Installer hash mismatch'}
try{ & ([scriptblock]::Create([IO.File]::ReadAllText($f))) -BundleName '__BUNDLE__' }
finally{ Remove-Item -LiteralPath $f,$bundle }
'@
    $runner=$runner.Replace('__INSTALLER__',$installer).Replace('__BUNDLE__',$leaf).Replace('__HASH__',$hash)
    $enc=[Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($runner))
    & ssh.exe -T @opts -o BatchMode=yes $target "powershell.exe -NoProfile -NonInteractive -EncodedCommand $enc"
    if($LASTEXITCODE){throw 'Installation did not report success'}
}finally{
    if(Test-Path -LiteralPath $local){Remove-Item -LiteralPath $local}
}
