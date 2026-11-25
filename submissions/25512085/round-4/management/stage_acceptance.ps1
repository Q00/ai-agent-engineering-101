param([Parameter(Mandatory=$true)][ValidatePattern('^acceptance-ro-[0-9]{8}-[0-9]{2}$')][string]$Tag)
# Stage and run disposable offline tests only. Activation requires a separate command and the printed SHA.
$ErrorActionPreference = 'Stop'
$sub = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$dir = Join-Path $sub ".kit/management_release/$Tag"
if (Test-Path -LiteralPath $dir) { throw 'Stage already exists' }
New-Item -ItemType Directory -Path $dir | Out-Null
$core = @('acceptance_archive.py','acceptance_rules.py','acceptance_gate.py','acceptance_worker.py','acceptance_attest.py',
    'acceptance_nomination.py','onjongil-acceptance.service','onjongil-acceptance.timer','onjongil-acceptance-attest.service',
    'experiment_lab.py','adviser.py','install_acceptance.py','upgrade_acceptance.py','experiment_policy.py','experiment_cases.py','manager_policy.py',
    'evidence_worker.py','ledger_evidence.py','log_evidence.py',
    'test_acceptance_gate.py','test_acceptance_archive.py','test_acceptance_feedback.py','test_acceptance_nomination.py')
foreach ($n in $core) { Copy-Item -LiteralPath (Join-Path $PSScriptRoot $n) -Destination $dir }
foreach ($n in @('codedesk_sandbox.py','codedesk_test_runner.py')) {
    Copy-Item -LiteralPath (Join-Path $sub "bridge/$n") -Destination $dir
}
foreach ($n in @('check_saved.py','fixture.py','oracle.py','CONTRACT.md')) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot "owner_recheck/$n") -Destination $dir
}
foreach ($n in @('index.html','queue.js')) {
    Copy-Item -LiteralPath (Join-Path $sub "app/shop-management/approval-review/$n") -Destination $dir
}
Copy-Item -LiteralPath (Join-Path $sub 'app/shop-management/index.html') -Destination (Join-Path $dir 'menu.html')
Copy-Item -LiteralPath (Join-Path $sub 'logs/owner-recheck-20261125-01.json') -Destination (Join-Path $dir 'test_seed.json')
$m=[ordered]@{}
foreach ($f in (Get-ChildItem -File -LiteralPath $dir | Sort-Object Name)) { $m[$f.Name]=(Get-FileHash $f.FullName).Hash.ToLowerInvariant() }
$manifest=Join-Path $dir 'manifest.json'
[IO.File]::WriteAllText($manifest,($m|ConvertTo-Json -Compress),[Text.UTF8Encoding]::new($false))
$sha=(Get-FileHash $manifest).Hash.ToLowerInvariant()
$g=@('--project=studious-plate-458511-a1','--zone=us-central1-a','--tunnel-through-iap','--quiet','--strict-host-key-checking=yes')
$parent='/home/comalswjd/round4-work/submissions/25512085/round-4/.deploy'
$dst="$parent/$Tag"
gcloud compute ssh comalswjd@market-agent @g --ssh-flag=-batch --command="umask 077; test ! -L '$parent' && mkdir -m 700 '$dst'"
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$files=(Get-ChildItem -File -LiteralPath $dir).FullName
gcloud compute scp @files "comalswjd@market-agent:$dst/" @g --scp-flag=-batch | Out-Null
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$log=Join-Path $sub "logs/$Tag-vm-tests.log"
if (Test-Path -LiteralPath $log) { throw 'Test log already exists' }
gcloud compute ssh comalswjd@market-agent @g --ssh-flag=-batch --command="cd '$dst' && python3 -E -s -B -m unittest -v test_acceptance_archive test_acceptance_gate test_acceptance_feedback test_acceptance_nomination" 2>&1 | Tee-Object -FilePath $log
if ($LASTEXITCODE) { exit $LASTEXITCODE }
Write-Output "Staged offline tests complete; manifest SHA-256 $sha; no activation by this script."
