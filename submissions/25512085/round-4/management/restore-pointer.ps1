param([Parameter(Mandatory=$true)][ValidatePattern('^[a-f0-9]{32}$')][string]$RequestId,
      [Parameter(Mandatory=$true)][ValidatePattern('^[a-f0-9]{64}$')][string]$BundleSha)
. "$PSScriptRoot\approved-forge-ops.ps1"
if(SwitchState){throw 'Switch off first'}
$code="import sys; sys.path.insert(0,sys.argv[1]); from approved_forge_broker import Broker; Broker.live(lambda: False,lambda _: {}).rollback_new_pilot(*sys.argv[2:])"
InvokeLivePython $code @($Runtime,$RequestId,$BundleSha)
