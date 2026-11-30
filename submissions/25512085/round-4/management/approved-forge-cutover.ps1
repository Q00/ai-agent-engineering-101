param([ValidateSet('Check','Apply','Rollback')][string]$Mode='Check')

$ErrorActionPreference = 'Stop'
$a = 'C:\ProgramData\AquariumMarketApproval'
$kit = "$a\client-app\round4"
$baseline = '95CF7ADEF0631D2B855E1A429AC529BE4509477A2D4FA8311DA2D2ADF0646D91'
if ($Mode -ne 'Check') {
    throw "$Mode blocked: this is a check-only candidate; no production approval broker or OS isolation evidence."
}
if ((Get-FileHash -LiteralPath "$kit\agent_kit.py").Hash -ne $baseline -or
    (Get-FileHash -LiteralPath "$PSScriptRoot\agent_kit.before.py").Hash -ne $baseline) {
    throw 'Kit baseline changed; rebase and retest'
}
$py = "$a\client-app\runtime\python.exe"
& $py -I -B -X utf8 -c "import runpy,sys; p=sys.argv.pop(1); sys.path.insert(0,p); runpy.run_path(p+'/verify_approved_forge.py',run_name='__main__')" `
    $PSScriptRoot --kit-dir $kit --supply "$PSScriptRoot\supply_batch" `
    --supply-stock "$a\project\tools\supply_stock\logic.py"
if ($LASTEXITCODE -ne 0) { throw 'Offline acceptance failed' }
'Check passed; no production files or bytecode changed'
