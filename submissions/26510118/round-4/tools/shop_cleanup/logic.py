import fcntl,json,os,time
from datetime import datetime,timedelta,timezone
from pathlib import Path
import httpx
D=Path('data');KST=timezone(timedelta(hours=9))
def ceil(n,d):return (n+d-1)//d
def assess(u,p,t,locks):
 f,a=p['fixed'],p['adjustable'];age=t-u['supplied_at'];c,r=u['cost'],u['list_price']
 if age<0 or not 0<c<=r:raise ValueError('inventory data')
 first,late,goal=[m*3600 for m in (a['first_markdown_hours'],f['late_markdown_hours'],f['clear_before_hours'])]
 hold=ceil(c*f['holding_bp_per_hour']*age,36000000)
 fee_only=ceil(100*(c+f['fee_flat']),100-f['fee_pct'])
 hard=ceil(100*(c+f['fee_flat']+hold),100-f['fee_pct']-f['refund_risk_pct'])
 step='overdue' if age>=goal else 'late' if age>=late else 'markdown' if age>=first else 'regular'
 pct={'overdue':f['late_pct_of_retail'],'late':f['late_pct_of_retail'],'markdown':f['first_markdown_pct_of_retail'],'regular':f['retail_cap_pct']}[step]
 ask=None if hard>r else max(hard,r*pct//100)
 floor=max(hard,ceil(r*a['haggle_pct'],100)) if step=='regular' else hard
 end=locks.get(u['unit'],{}).get('expires_at',0)
 expiry=u.get('expires_at')
 why='server_expired' if expiry is not None and expiry<=t else 'hold' if end>t else 'cost_above_retail' if ask is None else None
 return dict(unit=u['unit'],sku=u['sku'],grade=u['grade'],age_seconds=age,deadline=u['supplied_at']+goal,step=step,ask=ask if why is None else None,floor=floor if why is None else None,late_fee_only_target=fee_only if step in ('late','overdue') else None,holding_estimate=hold,lock_until=end or None,blocked=why)
def summarize(inv,p,t,locks,o,n):
 rows=sorted((assess(u,p,t,locks) for u in inv['units'] if u['kind']=='goods'),key=lambda u:u['deadline'])
 return dict(at=t,balance=inv['balance'],goods=len(rows),holding_due=inv.get('storage_due_with_next_lot'),holding_estimate=sum(u['holding_estimate'] for u in rows),late=sum(u['step']=='late' for u in rows),overdue=sum(u['step']=='overdue' for u in rows),rows=rows[o:o+n],next_offset=o+n if len(rows)>o+n else None)
def daily(path,d):
 day=datetime.fromtimestamp(d['at'],KST).date().isoformat()
 with path.open('a+',encoding='utf8') as f:
  fcntl.flock(f,fcntl.LOCK_EX);f.seek(0)
  if any(json.loads(s)['day']==day for s in f if s.strip()):return False
  keys=('at','goods','holding_due','holding_estimate','late','overdue')
  f.write(json.dumps({'day':day,**{k:d[k] for k in keys}},ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno());return True
def run(a,k):
 op=a.get('op','status');o=a.get('offset',0);n=a.get('limit',8)
 if op not in ('status','daily') or type(o)!=int or o<0 or type(n)!=int or not 1<=n<=12:return {'ok':False,'error':'bad_args'}
 try:
  p=json.loads((D/'policy.json').read_text());l=D/'checkout_locks.json';locks=json.loads(l.read_text()) if l.exists() else {}
  r=httpx.get('https://market.ourolabs.ai/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=12);r.raise_for_status()
  d=summarize(r.json(),p,int(time.time()),locks,o,n)
  return {'ok':True,**d,'daily_written':daily(D/'holding_daily.jsonl',d) if op=='daily' else False}
 except (OSError,ValueError,KeyError,TypeError,httpx.HTTPError):return {'ok':False,'error':'inventory_or_policy_unavailable'}