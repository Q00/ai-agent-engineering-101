import time,json,datetime,re
from pathlib import Path
import httpx

HEADS=('RULES','NOW','FAILED')
TOP15_ALLOWANCE=250000

def run(a,k):
 try:
  root=Path('tmp/test') if k.testing else Path('.')
  def save(n,s):
   root.mkdir(parents=True,exist_ok=True)
   (root/n).write_text(s,encoding='utf8')
  def parse(s):
   p=re.split(r'(?m)^(RULES|NOW|FAILED)\s*\n',s)
   if p[0].strip() or tuple(p[1::2])!=HEADS:raise ValueError('invalid notes sections')
   return {p[i]:p[i+1].strip() for i in (1,3,5)}
  mode=a.get('mode')
  if mode!='limits':
   if mode=='patch':
    try:
     old=(root/'notes.md').read_text(encoding='utf8');d=parse(old)
     if len(old.strip())<300 and not k.testing:raise ValueError('short notes')
    except (ValueError,FileNotFoundError):d=parse((root/'ops/notes.backup.md').read_text(encoding='utf8'))
    section=a['section'];prefix=a.get('prefix');line=a['line']
    if section not in HEADS or not isinstance(line,str) or not line.strip() or '\n' in line or '\r' in line:raise ValueError('invalid patch')
    if prefix is not None and (not isinstance(prefix,str) or not prefix.strip() or '\n' in prefix or '\r' in prefix):raise ValueError('invalid prefix')
    lines=d[section].splitlines()
    if prefix is None:
     lines.append(line)
    else:
     index=next((i for i,old_line in enumerate(lines) if old_line.startswith(prefix)),None)
     if index is not None:
      # The selector applies to the old line only; timestamps may change.
      lines[index]=line
     else:
      # Preserve stable-prefix upserts without silently appending a stale replacement.
      if not line.startswith(prefix):raise ValueError('prefix not found in section; use a stable prefix to append')
      lines.append(line)
    d[section]='\n'.join(lines)
   elif mode in (None,'write') and all(isinstance(a.get(h.lower()),str) for h in HEADS):d={h:a[h.lower()].strip() for h in HEADS}
   else:raise ValueError('provide all sections or use mode=patch')
   text='\n\n'.join(h+'\n'+d[h] for h in HEADS)+'\n'
   parse(text)
   if len(text)>2990:raise ValueError('notes exceed 2990 chars; compact all sections explicitly')
   save('notes.md',text)
   return {'ok':True,'written':True,'chars':len(text)}
  now=float(a['now']) if k.testing else time.time();market_now=now-(0 if k.testing else 155)
  def get(route,auth=False):
   if k.testing:return a['fixture'][route]
   r=httpx.get(k.market.rstrip('/')+route,headers={'Authorization':'Bearer '+k.token('shop')} if auth else {},timeout=8);r.raise_for_status();return r.json()
  inv=get('/api/inventory',True);units=inv['units'];book=inv['balance']-5000000+sum(int(u['cost']) for u in units)
  expiring=sum(int(u['cost']) for u in units if u.get('kind')=='food' and market_now<float(u.get('expires_at') or 0)<=market_now+86400)
  cursor=-5000;sales=0;sealed=0;seen=set();own={k.shop_url.rstrip('/').lower(),k.name.lower()}
  for _ in range(30):
   x=get('/api/ledger?after='+str(cursor));page=x if isinstance(x,list) else x.get('entries',x.get('ledger'))
   if not isinstance(page,list):raise ValueError('invalid ledger page')
   if not page:break
   for row in page:
    d=row.get('data') or {};seq=row['seq']
    if seq in seen or row.get('kind')!='settle' or row.get('round',4)!=4 or not market_now-86400<=float(row.get('ts',0))<=market_now+10 or not any(str(d.get(f) or '').rstrip('/').lower() in own for f in ('shop_url','shop')):continue
    seen.add(seq)
    if type(d.get('amount')) is int and d['amount']>0:sales+=d['amount']
    else:sealed+=1
   nxt=max(x['seq'] for x in page)
   if nxt<=cursor:raise ValueError('ledger cursor stalled')
   cursor=nxt
  else:raise ValueError('ledger page limit')
  try:owner=json.loads((root/'owner_limits.json').read_text(encoding='utf8'))
  except FileNotFoundError:owner={}
  inline=a.get('app_owner_limits') or {};cost=int(a.get('restock_unit_cost') or 0)
  if cost<=0 and not a.get('stop_reason'):raise ValueError('provide positive unit cost or stop_reason')
  def cap(key,want,default):return max(0,min(want,int(owner.get(key,default)),int(inline[key]) if key in inline else want))
  base=sales+30000
  limits={'max_pay_per_day':cap('max_pay_per_day',base+TOP15_ALLOWANCE,200000),'max_pay_per_call':cap('max_pay_per_call',max(cost,0)*3,20000),'max_loss_per_day':cap('max_loss_per_day',expiring//2,30000),'base_pay_per_day':cap('max_pay_per_day',base,200000)}
  limits.update(reason=f'24h 확인 매출 {sales} (비공개 {sealed}건 제외) + 30000; 추가 {TOP15_ALLOWANCE}은 인기품만; 매입 단가 {cost} × 3; 24h 만료 식품 원가 {expiring} / 2; {a.get("stop_reason", "소유자 상한 적용")}',set_at=datetime.datetime.fromtimestamp(now,datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M'))
  save('agent_limits.json',json.dumps(limits,ensure_ascii=False));return {'ok':True,'book':book,'balance':inv['balance'],'sales_24h':sales,'limits':limits}
 except Exception as e:return {'ok':False,'error':str(e)[:200]}