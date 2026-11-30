from pathlib import Path
def run(args,kit):
 s=Path('tools/customer_handler/logic.py').read_text();t=Path('tools/customer_handler/test.py').read_text();needle="  available=[u for u in inv.get('units',[])";assert needle in s
 insert='''  liveids={u.get('unit_id',u.get('id')) for u in inv.get('units',[])}
  if not T and any(k in liveids and isinstance(v,list) and len(v)==2 and isinstance(v[1],(int,float)) and now-v[1]>=10800 for k,v in L.items()):
   try:
    rows=[];after=0;started=time.monotonic()
    with httpx.Client(timeout=1.5) as client:
     for _ in range(1000):
      if time.monotonic()-started>15:raise TimeoutError('ledger budget')
      z=client.get(kit.market+'/api/ledger',params={'after':after,'limit':500});z.raise_for_status();d=z.json();page=d if isinstance(d,list) else d.get('records',d.get('ledger',[]))
      if not page:break
      n=page[-1].get('seq')
      if not isinstance(n,int) or n<=after:raise ValueError('incomplete ledger')
      rows.extend(page);after=n
     else:raise ValueError('incomplete ledger')
    wallet=sorted((x for x in (json.loads(y) for y in Path('logs/wallet.jsonl').read_text().splitlines() if y.strip()) if x.get('wallet')=='shop' and isinstance(x.get('ts'),(int,float)) and isinstance(x.get('tokrw'),(int,float))),key=lambda x:x['ts'])
    eligible={}
    for uid,v in L.items():
     if uid not in liveids or not (isinstance(v,list) and len(v)==2 and isinstance(v[1],(int,float)) and now-v[1]>=10800):continue
     cid,ts=v
     if any(x.get('kind')=='settle' and (cid in json.dumps(x,ensure_ascii=False) or uid in json.dumps(x,ensure_ascii=False)) for x in rows):continue
     pre=[x for x in wallet if x['ts']<=ts];post=[x for x in wallet if x['ts']>ts]
     if not pre or ts-pre[-1]['ts']>180 or not post or now-post[-1]['ts']>180:continue
     seq=[pre[-1]]+post
     if any(b['ts']-a['ts']>180 or b['tokrw']>a['tokrw'] for a,b in zip(seq,seq[1:])):continue
     eligible[uid]=v
    with open('checkout_locks.json','r+',encoding='utf8') as f:
     fcntl.flock(f,fcntl.LOCK_EX);current=json.load(f)
     for uid,v in eligible.items():
      if current.get(uid)==v:del current[uid]
     f.seek(0);json.dump(current,f,ensure_ascii=False);f.truncate();f.flush();os.fsync(f.fileno());L=current
   except Exception:pass
'''
 s=s.replace(needle,insert+needle,1);Path('test_handler_choice_logic.py').write_text(s);Path('test_handler_choice_test.py').write_text(t)
 return {'candidate_bytes':len(s),'test_bytes':len(t),'warning':'만료 분기와 owner 통지 미검증'}
