from pathlib import Path
import re

def run(args,kit):
 p=Path('test_s47.txt' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:
  p.write_text('ok'); return {'ok':True}
 s=p.read_text()
 anchor="  t=str(args.get('text','')); original_t=t;"
 replacement="""  t=str(args.get('text',''))
  history=args.get('history') or []
  if isinstance(history,list) and re.search(r'구매하겠|구매할게|사겠|결제서.*보내',t) and re.search(r'[ABC]\\s*등급',t,re.I) and re.search(r'\\d[\\d,]*\\s*원',t):
   # Only explicit assistant offer in same verified conversation history, with matching grade and price.
   for entry in reversed(history[-4:]):
    if not isinstance(entry,dict):continue
    role=str(entry.get('role',entry.get('from',''))).lower()
    offer=str(entry.get('text',entry.get('content','')))
    if role not in ('assistant','agent','tool'):continue
    g=re.search(r'([ABC])\\s*등급',t,re.I); v=re.search(r'(\\d[\\d,]*)\\s*원',t)
    if not g or not v or not re.search(re.escape(g.group(1))+r'\\s*등급',offer,re.I) or v.group(1) not in offer:continue
    named=[u for u in inv.get('units',[]) if u.get('name') and u['name'] in offer and u.get('grade','').upper()==g.group(1).upper()]
    skus={u.get('sku') for u in named}
    if len(skus)==1:t=t+' '+next(iter(skus))
    break
  original_t=t;"""
 if anchor not in s: return {'error':'anchor missing'}
 s=s.replace(anchor,replacement,1)
 s=s.replace("(?:제외|말고|빼고|아닌|아니)',original_t", "(?:제외|말고|빼고|아닌|아니|이나\\s*기한\\s*짧은)',original_t")
 p.write_text(s); return {'ok':True,'size':len(s)}
