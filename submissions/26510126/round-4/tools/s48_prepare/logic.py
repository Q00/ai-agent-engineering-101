from pathlib import Path

def run(args,kit):
 if kit.testing:
  Path('test_s48_prepare.txt').write_text('ok'); return {'ok':True}
 s=Path('tools/customer_handler/logic.py').read_text()
 a=s.index("  history=args.get('history') or []")
 b=s.index('  original_t=t;',a)
 block='''  history=args.get('history') or []
  offers=[]
  if isinstance(history,list):
   offers=[str(e.get('you','')) for e in history[-4:] if isinstance(e,dict) and isinstance(e.get('you'),str)]
  if not history and args.get('claimed_from'):
   try:
    rows=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip()]
    rows=[x for x in rows if x.get('from')==args.get('claimed_from') and 0<=time.time()-float(x.get('ts',0))<=600]
    if rows:offers=[str(rows[-1].get('reply',''))]
   except Exception:pass
  if re.search(r'구매하겠|구매할게|사겠|결제서.*보내',t) and re.search(r'[ABC]\\s*등급',t,re.I) and re.search(r'\\d[\\d,]*\\s*원',t):
   g=re.search(r'([ABC])\\s*등급',t,re.I); v=re.search(r'(\\d[\\d,]*)\\s*원',t); q=re.search(r'(\\d+)\\s*(구|입|팩|kg|g|봉)',t,re.I)
   for offer in reversed(offers):
    candidates=[]
    for line in offer.splitlines():
     if not re.search(re.escape(g.group(1))+r'\\s*등급',line,re.I) or not re.search(r'(?<![0-9])'+re.escape(v.group(1))+r'\\s*(?:원|크레딧)',line):continue
     for u in inv.get('units',[]):
      if u.get('name') and u['name'] in line and str(u.get('grade','')).upper()==g.group(1).upper() and (not q or re.search(re.escape(q.group(1))+r'\\s*'+re.escape(q.group(2)),u['name'],re.I)):candidates.append(u)
    skus={u.get('sku') for u in candidates}
    if len(skus)==1:t=t+' '+next(iter(skus))
    break
'''
 s=s[:a]+block+s[b:]
 Path('test_handler_choice_logic.py').write_text(s)
 return {'ok':True,'size':len(s)}
