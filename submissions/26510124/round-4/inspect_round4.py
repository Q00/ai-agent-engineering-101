"""Read-only server snapshot for troubleshooting; never starts or stops trading.

Raw runtime output can contain the private app URL. Save only under ignored .local/.
Wallets, environment files, CLI auth and .kit/ are never collected.
"""
import os
from pathlib import Path
import shlex
import subprocess

from local_support import ROOT, run_id

REMOTE_CODE = r'''
import io,json,subprocess,sys,tarfile
from pathlib import Path
root=Path.home()/'agent-market-week07/repo/submissions/26510124/round-4'
names=['debugger_agent.py','management_app.py','operations_view.py','logs/debugger.jsonl','.local/debugger-conversation.json','agent.json','card.json','role_runtime.py','market_model.py','tool_recovery.py','strategy/runtime.py','strategy/observations.py',
       'evidence_guard.py','evidence_runner.py','evidence_repair.py','customer_flow.py','sale_handler.py','sale_runner.py',
       'strategy/purchased.py','strategy/reservations.py','.local/evidence-repair.json','.local/sale-handler.json',
       'reservation_watch.py','.local/soft-holds.json','.local/reservation-watch.json','.local/reservation-events.jsonl',
       '.local/released-checkouts.json','strategy/released_checkouts.py','strategy/checkout_contract.py',
       '.local/completed-accounting-scan.json','.local/ledger-archive.json','ledger_archive.py','.local/town.json','town_watch.py','.local/market-analyst.json','market_agent.py','.local/stock-analyst.json','stock_agent.py','.local/sale-price-reviews.json','strategy/sale_pricing.py',
       'logs/reservation-watch.jsonl','logs/evidence-checks.jsonl','repair_budget.py','purchase_repair.py','purchase_fixtures.py','checkout_repair.py','checkout_fixtures.py','shop_flow.py','runtime_migrations.py','strategy/bootstrap.py','strategy/demand.py','strategy/handoff.py','tool_safety.py','safety_runner.py','notes.md',
       '.local/service-console.log','.local/preparation-status.json','.local/repair-budget.json',
       '.local/purchase-repair.json','.local/purchase-repair-result.json','.local/purchase-repair-resolution.json',
       '.local/checkout-repair.json','.local/checkout-repair-result.json','.local/shop-flow.json',
       'marketing_agent.py','marketing_runner.py','.local/marketing.json',
       'analyst_agent.py','claude_model.py','strategy/buy_plan.py','.local/analyst-state.json','.local/buy-plan.json','.local/strategy-forum.json','demand_agent.py','strategy/reactive.py','.local/demand-agent.json','.local/demand-inbox.json',
       '.local/shop-identity.json','.local/wallet-attempts.jsonl','.local/customer-demand.json',
       'logs/agent-kit.log','logs/forge.jsonl','logs/react.jsonl','logs/tool-safety.jsonl','logs/app.jsonl',
       'logs/model-health.jsonl','observation_refresh.py',
       '.local/observation-refresh.json','logs/observation-refresh.jsonl',
       'customer_repairs.py','.local/customer-repairs.json','logs/customer-repairs.jsonl',
       'quote_rotation.py','quote_compare.py','.local/quote-compare.json','strategy/sale_reference.py','strategy/validation_batch.py','.local/quote-rotation.jsonl',
       'checkout_restore.py','.local/checkout-restore.json','logs/checkout-restore.jsonl']
for folder in ('.local/debugger','tools','state/shop','.local/tool-safety','.local/safety-cases','.local/rejected-quotes'):
 for p in (root/folder).rglob('*'):
  if p.is_file() and p.suffix in ('.py','.json','.yml','.jsonl'):
   names.append(p.relative_to(root).as_posix())
model_logs = [p for p in (root/'logs/model').glob('*') if p.is_file() and p.suffix in ('.log','.json')]
names += [p.relative_to(root).as_posix() for p in sorted(model_logs, key=lambda p:p.stat().st_mtime)[-12:]]
# Preflight runs in the staged release, before the running source is replaced.
# Collect its diagnostic output too; never collect CLI login/configuration files.
deploys = sorted((root/'logs').glob('deploy-round4-*'), key=lambda p:p.name)[-3:]
for folder in deploys:
 for filename in ('opus-preflight.log','offline-checks.log','owner-environment-check.log'):
  names.append((folder/filename).relative_to(root).as_posix())
 staged = root/'.local/incoming'/folder.name/'round-4/logs/model'
 staged_logs = sorted(staged.glob('claude-*.log'), key=lambda p:p.name)[-2:]
 names += [p.relative_to(root).as_posix() for p in staged_logs if p.is_file()]
status=subprocess.run(['systemctl','--user','show','round4-market.service',
                      '-p','ActiveState','-p','SubState','-p','MainPID','-p','NRestarts',
                      '-p','ExecMainStatus','-p','ActiveEnterTimestamp'],capture_output=True,text=True)
meta={'service':status.stdout,'files':[],'skipped':[],'max_file_bytes':25000000,
      'file_limits':{'state/shop/evidence_raw.json':128000000},'oversized':[]}
total=0
with tarfile.open(fileobj=sys.stdout.buffer,mode='w|gz') as out:
 for name in sorted(set(names)):
  p=root/name
  if not p.is_file() or any(q.is_symlink() for q in (p,*p.parents)):
   meta['skipped'].append(name); continue
  size=p.stat().st_size
  if size>meta['file_limits'].get(name,25000000) or total+size>150000000:
   meta['oversized'].append({'name':name,'bytes':size})
   meta['skipped'].append(name); continue
  # Immutable bytes for this member; no truncation or editing of the source log.
  raw=p.read_bytes(); entry=tarfile.TarInfo(name); entry.size=len(raw); entry.mode=0o600
  out.addfile(entry,io.BytesIO(raw)); total+=len(raw); meta['files'].append(name)
 raw=json.dumps(meta,ensure_ascii=False,indent=2).encode()
 entry=tarfile.TarInfo('inspection.json');entry.size=len(raw);entry.mode=0o600
 out.addfile(entry,io.BytesIO(raw))
'''


def main():
    os.umask(0o077)
    folder = ROOT / '.local' / run_id('inspection')
    folder.mkdir(parents=True, mode=0o700)
    path = folder / 'server-snapshot.tar.gz'
    print('서버 로그·생성 도구·운영 상태를 읽습니다. 서비스와 거래는 변경하지 않습니다.', flush=True)
    with path.open('xb') as stream:
        result = subprocess.run(['ssh', '-o', 'ConnectTimeout=10', 'daintI',
                                 'python3 -c ' + shlex.quote(REMOTE_CODE)], stdout=stream)
    if result.returncode:
        print('수집 실패. 서버 서비스는 변경하지 않았습니다.')
        return result.returncode
    print('수집 완료:', path)
    print('비공개 진단 자료입니다. 채팅에 원문이나 앱 접속 링크를 붙여넣지 않아도 됩니다.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
