param([switch]$Apply)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
if ($env:COMPUTERNAME -ine 'Aquarium') { throw 'Wrong host' }
$root = 'C:\ProgramData\AquariumMarketApproval'
$dir = Join-Path $root 'project\app\store-presence'
$shop = 'Aquarium Market Shop'
$started = (Get-ScheduledTaskInfo -TaskName $shop).LastRunTime
$utf = [Text.UTF8Encoding]::new($false, $true)
$names = 'visitors.js','index.html'
$hashes = '3875ACBC4104152CD8DA21F31BF070E25E6222B27557070954F38AD5CBF8E6B8','C9551FF3363FCC4FA2EA997844AE90A5DB400FB8E00E0D7C7F415F0803EFB80B'
$data = @()
function Replace-One($text, $old, $new) {
    if ([regex]::Matches($text, $old).Count -ne 1) { throw "Unexpected anchor: $old" }
    [regex]::Replace($text, $old, [Text.RegularExpressions.MatchEvaluator]{param($m) $new})
}
function Grant-ShopRead($path) {
    $identity = 'NT TASK\Aquarium Market Shop'
    & icacls.exe $path /grant:r "${identity}:(RX)" | Out-Null
    if ($LASTEXITCODE) { throw 'Shop read grant failed' }
    $rules = & icacls.exe $path
    if ($LASTEXITCODE -or ($rules -join "`n") -notmatch 'NT TASK\\Aquarium Market Shop:[^\r\n]*\(RX\)') { throw 'Shop read grant not found' }
}
for ($i = 0; $i -lt $names.Count; $i++) {
    $p = Join-Path $dir $names[$i]
    if ((Get-Item -LiteralPath $p).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Unexpected link' }
    if ((Get-FileHash -LiteralPath $p).Hash -ne $hashes[$i]) { throw 'Live file changed' }
    $text = $utf.GetString([IO.File]::ReadAllBytes($p))
    if ($i -eq 0) {
        $text = Replace-One $text '"\uC2DC\uAC04 \uCD08\uACFC"' '"\uB2F5\uC7A5 \uBBF8\uC804\uB2EC \u00B7 \uC694\uCCAD \uC885\uB8CC"'
        $text = Replace-One $text '\uB9C8\uC744 \uD65C\uB3D9 (?=\$\{v\.wanting_to_come\})' '\uC7A5\uD130\uC5D0 \uB098\uC624\uACE0 \uC2F6\uC740 \uAC00\uAD6C '
        $text = Replace-One $text 'txt\.textContent = v\.reply \|\| v\.bubble \|\| "";' 'txt.textContent = v.failed ? "\uACE0\uAC1D\uC5D0\uAC8C \uC804\uB2EC\uB418\uC9C0 \uC54A\uC558\uC2B5\uB2C8\uB2E4." : v.reply || v.bubble || "";'
    } else {
        $text = Replace-One $text 'visitors\.js\?v=12"' 'visitors.js?v=13"'
    }
    $data += $text
}
if (!$Apply) { 'Both pinned assets and replacement anchors verified'; return }
$worker = Join-Path $root 'market-control'
$tag = 'store-labels-' + [guid]::NewGuid().ToString('N')
$done = @()
try {
    for ($i = 0; $i -lt $names.Count; $i++) {
        $p = Join-Path $dir $names[$i]
        $tmp = Join-Path $worker "$tag-$i.stage"
        $bak = Join-Path $worker "$tag-$i.before"
        [IO.File]::WriteAllBytes($tmp, $utf.GetBytes($data[$i]))
        Set-Acl -LiteralPath $tmp -AclObject (Get-Acl -LiteralPath $p)
        Grant-ShopRead $tmp
        if ((Get-FileHash -LiteralPath $p).Hash -ne $hashes[$i]) { throw 'Concurrent change' }
        [IO.File]::Replace($tmp, $p, $bak)
        $done += $i
        # Replace can retain the destination DACL instead of the staging DACL.
        Grant-ShopRead $p
        if ($utf.GetString([IO.File]::ReadAllBytes($p)) -cne $data[$i]) { throw 'Asset verification failed' }
    }
    $http = & curl.exe --noproxy '*' --max-time 4 -s -o NUL -w '%{http_code}' http://127.0.0.1:8800/store-presence/index.html
    if ($LASTEXITCODE -or $http -ne '401' -or (Get-ScheduledTaskInfo -TaskName $shop).LastRunTime -ne $started) { throw 'Auth gate or shop start changed' }
    @{updated=$true;anonymous=$http;shop_restarted=$false;backup=$tag} | ConvertTo-Json -Compress
} catch {
    foreach ($i in $done) {
        $p = Join-Path $dir $names[$i]
        if ($utf.GetString([IO.File]::ReadAllBytes($p)) -ceq $data[$i]) {
            [IO.File]::Replace((Join-Path $worker "$tag-$i.before"), $p, (Join-Path $worker "$tag-$i.failed"))
            Grant-ShopRead $p
        }
    }
    throw
}
