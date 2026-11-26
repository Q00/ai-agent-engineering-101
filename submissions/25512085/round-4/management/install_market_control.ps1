param([Parameter(Mandatory)][string]$BundleName)
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
if($env:COMPUTERNAME -ine 'Aquarium' -or $BundleName -notmatch '^radar-[a-f0-9]{32}\.json$'){throw 'Wrong target'}
$root='C:\ProgramData\AquariumMarketApproval'
$app=Join-Path $root 'project\app'
$page=Join-Path $app 'market-control'
$release=Join-Path $root 'market-control'
$main=Join-Path $app 'store-presence\index.html'
$state='C:\Users\Aquarium\AppData\Local\MJForge-next\state'
$python=Join-Path $root 'client-app\runtime\python.exe'
$task='Aquarium Market Control Feed'
$pin='15B526ECC61AB794E4A4C889B6669696BBEA8C372AAE3A429898E8BEC6BC8E04'
if((Test-Path $page) -or (Test-Path $release) -or (Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue)){throw 'Already installed'}
foreach($p in @($root,(Split-Path $app),$app,(Split-Path $main),$main,$python,$state)){
    if((Get-Item -LiteralPath $p).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Unexpected link'}
}
if((Get-FileHash $main).Hash -ine $pin){throw 'Store screen changed; review the current version first'}
$shop='Aquarium Market Shop';$started=(Get-ScheduledTaskInfo -TaskName $shop).LastRunTime
if((Get-ScheduledTask -TaskName $shop).State -ne 'Running'){throw 'Shop is not running'}
$bundlePath=Join-Path $HOME $BundleName
$bundle=Get-Content -LiteralPath $bundlePath -Encoding UTF8 -Raw|ConvertFrom-Json
$data=@{}
foreach($n in 'index.html','radar.css','radar.js','market_control_feed.py'){
    $item=$bundle.PSObject.Properties[$n].Value
    $b=[Convert]::FromBase64String($item.data)
    if(!$b.Length -or $b.Length -gt 50000){throw 'Unexpected size'}
    if([BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($b)).Replace('-','') -ine $item.sha){throw 'Hash mismatch'}
    $data[$n]=$b
}
$utf=[Text.UTF8Encoding]::new($false,$true)
$html=$utf.GetString([IO.File]::ReadAllBytes($main))
$link='href="/mj-observation/index.html" data-title='
if(([regex]::Matches($html,[regex]::Escape($link))).Count -ne 1 -or !$html.Contains('</head>') -or !$html.Contains('<section class="missed-box"')){throw 'Navigation anchor changed'}
$changed=$html.Replace($link,'href="/market-control/index.html" data-title=').Replace('</head>',('<link rel="stylesheet" href="/market-control/radar.css"><script defer src="/market-control/radar.js"></script>'+"`r`n"+'</head>'))
$changed=$changed.Replace('<section class="missed-box"',('<div id="market-observer-summary"><a href="/market-control/index.html">&#49884;&#51109; &#44288;&#52769;&#49892;</a></div>'+"`r`n"+'<section class="missed-box"'))
function Assert-Gate([string]$path){
    $status=& curl.exe --noproxy '*' --max-time 4 -s -o NUL -w '%{http_code}' ('http://127.0.0.1:8800'+$path)
    if($LASTEXITCODE -or $status -ne '401'){throw "Expected authentication for $path"}
}
Assert-Gate '/market-control/index.html'
$madePage=$false;$madeRelease=$false;$madeTask=$false
try{
    New-Item -ItemType Directory -Path $page|Out-Null;$madePage=$true
    New-Item -ItemType Directory -Path $release|Out-Null;$madeRelease=$true
    # The shop may read this specific output tree, but does not get access to the private observer state.
    & icacls.exe $page /grant:r 'NT TASK\Aquarium Market Shop:(OI)(CI)(RX)'|Out-Null
    if($LASTEXITCODE){throw 'Read-only page ACL failed'}
    foreach($n in 'index.html','radar.css','radar.js'){[IO.File]::WriteAllBytes((Join-Path $page $n),$data[$n])}
    $script=Join-Path $release 'market_control_feed.py'
    $feed=Join-Path $page 'summary.json'
    [IO.File]::WriteAllBytes($script,$data['market_control_feed.py'])
    & $python -I -B -S $script --state $state --output $feed
    if($LASTEXITCODE){throw 'Could not project the active observer result'}
    $first=(Get-Item $feed).LastWriteTimeUtc.Ticks
    $who=$env:COMPUTERNAME+'\Aquarium'
    $principal=New-ScheduledTaskPrincipal -UserId $who -LogonType Interactive -RunLevel Highest
    $trigger=New-ScheduledTaskTrigger -AtLogOn -User $who
    $settings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
    $argsLine='-I -B -S "{0}" --state "{1}" --output "{2}" --watch' -f $script,$state,$feed
    $action=New-ScheduledTaskAction -Execute $python -Argument $argsLine -WorkingDirectory $release
    Register-ScheduledTask -TaskName $task -Principal $principal -Trigger $trigger -Action $action -Settings $settings -Description 'Publish shop dashboard aggregates from local observer state.' | Out-Null
    $madeTask=$true
    Start-ScheduledTask -TaskName $task
    for($i=0;$i -lt 15;$i++){if((Get-Item $feed).LastWriteTimeUtc.Ticks -gt $first){break};Start-Sleep -Milliseconds 320}
    if((Get-ScheduledTask -TaskName $task).State -ne 'Running' -or (Get-Item $feed).LastWriteTimeUtc.Ticks -le $first){throw 'Scheduled feed did not refresh'}
    $j=Get-Content $feed -Raw -Encoding UTF8|ConvertFrom-Json
    $age=[DateTimeOffset]::UtcNow.ToUnixTimeSeconds()-$j.generated_at
    if($j.schema -ne 1 -or $age -lt -10 -or $age -gt 300){throw 'Fresh feed did not validate'}
    foreach($url in '/market-control/index.html','/market-control/radar.js','/market-control/summary.json'){Assert-Gate $url}
    foreach($n in 'index.html','radar.css','radar.js','summary.json'){
        $acl=(& icacls.exe (Join-Path $page $n)) -join "`n"
        if($LASTEXITCODE -or $acl -notmatch 'NT TASK\\Aquarium Market Shop:.*\(RX\)'){throw 'Shop read access missing'}
    }
    if((Get-ScheduledTaskInfo -TaskName $shop).LastRunTime -ne $started -or (Get-FileHash $main).Hash -ine $pin){throw 'Shop or screen changed concurrently'}
    $tmp=Join-Path $release 'index.stage'
    [IO.File]::WriteAllBytes($tmp,$utf.GetBytes($changed))
    Set-Acl -LiteralPath $tmp -AclObject (Get-Acl -LiteralPath $main)
    & icacls.exe $tmp /grant:r 'NT TASK\Aquarium Market Shop:(RX)'|Out-Null
    if($LASTEXITCODE){throw 'Cannot preserve shop access'}
    [IO.File]::Replace($tmp,$main,(Join-Path $release 'store-presence.before.html'))
}catch{
    if($madeTask){Stop-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue;Unregister-ScheduledTask -TaskName $task -Confirm:$false}
    if($madePage){Remove-Item -LiteralPath $page -Recurse -Force}
    if($madeRelease){Remove-Item -LiteralPath $release -Recurse -Force}
    throw
}
[ordered]@{installed=$true;anonymous=401;shop_restarted=$false;seq=$j.through_seq;age_seconds=$age;market_rows=@($j.market_sales).Count;forecast_rows=@($j.demand).Count;pipeline=$j.pipeline}|ConvertTo-Json -Depth 4 -Compress
