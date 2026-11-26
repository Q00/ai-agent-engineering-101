$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
if($env:COMPUTERNAME -ine 'Aquarium'){throw 'Wrong host.'}
$root='C:\ProgramData\AquariumMarketApproval'
$app=Join-Path $root 'project\app'
$utf=[Text.UTF8Encoding]::new($false,$true)
$pins=[ordered]@{
    'index.html'='ACEFC04FF775180770992F629AD6DBA86D5FF0B99E52FC916F642B4BECF513C2'
    'store-presence\index.html'='DE69584333986D6E0A676E2FE79D45029DAB3B3826C346F58767CC88EB36BA17'
    'dual-role.html'='C9934DFBE5BFD4C3D2AACCD261349AF3C94D122DB985D11156F99BA1D21FEC8F'
}
$chat=Join-Path $app 'chat.html'
if(Test-Path -LiteralPath $chat){throw 'Chat page already exists.'}
$original=@{}
foreach($n in $pins.Keys){
    $p=Join-Path $app $n
    if((Get-Item -LiteralPath $p).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Unexpected link.'}
    $original[$n]=[IO.File]::ReadAllBytes($p)
    if((Get-FileHash -LiteralPath $p).Hash -ine $pins[$n]){throw "Page changed: $n"}
}
$task='Aquarium Market Shop'
$was=(Get-ScheduledTaskInfo -TaskName $task).LastRunTime
if((Get-ScheduledTask -TaskName $task).State -ne 'Running'){throw 'Shop not running.'}
$backup=Join-Path $root ('mjforge-next-rollout\store-home-'+[guid]::NewGuid().ToString('N'))
New-Item -Type Directory -Path $backup | Out-Null
$landing=@'
<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="icon" href="/icon.svg">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<meta http-equiv="refresh" content="0;url=/store-presence/index.html">
<title>&#50728;&#51333;&#51068;&#47560;&#53944;</title>
</head>
<body><a href="/store-presence/index.html">&#47588;&#51109; &#54788;&#54889; &#50676;&#44592;</a></body>
</html>
'@
function Swap([string]$name,[byte[]]$bytes){
    $dest=Join-Path $app $name
    if((Get-FileHash -LiteralPath $dest).Hash -ine $pins[$name]){throw "Concurrent change: $name"}
    $tmp=Join-Path $backup ([guid]::NewGuid().ToString('N')+'.stage')
    $saved=Join-Path $backup ($name.Replace('\','-')+'.before')
    [IO.File]::WriteAllBytes($tmp,$bytes)
    # A file moved from the backup directory does not inherit the app directory's task ACL.
    Set-Acl -LiteralPath $tmp -AclObject (Get-Acl -LiteralPath $dest)
    & icacls.exe $tmp /grant:r 'NT TASK\Aquarium Market Shop:(RX)' | Out-Null
    if($LASTEXITCODE){throw "Cannot preserve shop read access: $name"}
    [IO.File]::Replace($tmp,$dest,$saved)
}
$changed=[Collections.Generic.List[string]]::new()
$newChat=$false
try{
    $f=[IO.File]::Open($chat,[IO.FileMode]::CreateNew)
    $newChat=$true
    try{$b=$original['index.html'];$f.Write($b,0,$b.Length)}finally{$f.Dispose()}
    & icacls.exe $chat /grant:r 'NT TASK\Aquarium Market Shop:(RX)' | Out-Null
    if($LASTEXITCODE -or (Get-FileHash -LiteralPath $chat).Hash -ine $pins['index.html']){throw 'Chat copy verification failed.'}
    foreach($n in 'store-presence\index.html','dual-role.html'){
        $h=$utf.GetString($original[$n])
        if(!$h.Contains('href="/"')){throw "Chat link not found: $n"}
        Swap $n ($utf.GetBytes($h.Replace('href="/"','href="/chat.html"')))
        $changed.Add($n)
    }
    Swap 'index.html' ($utf.GetBytes($landing))
    $changed.Add('index.html')
    foreach($path in '/','/chat.html','/store-presence/index.html'){
        $status=& curl.exe --noproxy '*' -s --max-time 4 -o NUL -w '%{http_code}' ('http://127.0.0.1:8800'+$path)
        if($LASTEXITCODE -or $status -ne '401'){throw "Unexpected no-login response: $path"}
    }
    if((Get-ScheduledTaskInfo -TaskName $task).LastRunTime -ne $was){throw 'Shop restarted independently.'}
    [pscustomobject]@{home='store-presence/index.html';chat='/chat.html';anonymous=401;restarted=$false;backup=$backup}|ConvertTo-Json -Compress
}catch{
    foreach($n in $changed){
        $saved=Join-Path $backup ($n.Replace('\','-')+'.before')
        [IO.File]::Replace($saved,(Join-Path $app $n),($saved+'.failed'))
    }
    if($newChat -and (Get-FileHash -LiteralPath $chat).Hash -ieq $pins['index.html']){Remove-Item -LiteralPath $chat}
    throw
}
