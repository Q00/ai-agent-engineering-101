from pathlib import Path
from hashlib import sha256
import json
PIN='86f1dc2c4c53ea0066432c297cb52c8ec105d64112933e2a05ca7f732dd0751c'
GUARD=r'''
def issued_rows():
 try:f=(D/'checkouts.jsonl').open()
 except FileNotFoundError:return
 with f:
  for line in f:
   if not line.endswith('\n'):raise ValueError('incomplete checkout log')
   yield json.loads(line)
def issued_units(rows):
 seen=set()
 for row in rows:
  if not isinstance(row,dict) or type(row.get('unit')) is not str or not row['unit'] or row['unit'] in seen:raise ValueError('invalid checkout log')
  seen.add(row['unit'])
 return seen
change(' for uid,u in U.items():\n  if uid in L or quote',' issued=issued_units(issued_rows())\n for uid,u in U.items():\n  if uid in L or uid in issued or quote')
change(" task=uuid.uuid4().hex;uid=u['unit'];p=dict("," if u['unit'] in issued_units(issued_rows()):return None\n task=uuid.uuid4().hex;uid=u['unit'];p=dict(")
exec(compile(s,'<isolated-unit-guard>','exec'),globals())
'''
FIX=r'''
  g['issued_rows']=lambda:iter(events)
  def extra():
   active=call(retry).get('data')
   reissue=g['issue'](None,K(),r,p['fixed'],u,u['list_price'],locks,'other','fixture',t)
   assert reissue is None and len(signs)==len(events)==1
   return bool(active)
'''
def replace(s,a,b):
 if s.count(a)!=1:raise ValueError('fixture anchor mismatch')
 return s.replace(a,b,1)
def run(a,k):
 raw=Path('data/retry_v16_logic.py').read_bytes()
 if sha256(raw).hexdigest()!=PIN:raise ValueError('baseline mismatch')
 text=raw.decode();guard=a=={'op':'expiry','candidate':True};g={}
 if guard:
  text=replace(text,"if candidate:src+=b'\\n'+PATCH.encode()","if candidate:src+=b'\\n'+PATCH.encode()+b'\\n'+guard_source.encode()")
  text=replace(text,"  g=dict(response_bytes=src,replay=replay)","  if v==9 and args=={'op':'expiry'}:b=fixture(b)\n  g=dict(response_bytes=src,replay=replay)")
  def fixture(b):
   b=replace(b," if a['op']=='expiry':"," if a['op']=='expiry':\n"+FIX)
   b=replace(b,"   end=locks[uid]['expires_at'];same=call(err,x=plain,at=end)","   active=extra();end=locks[uid]['expires_at'];same=call(err,x=plain,at=end)")
   b=replace(b,'return dict(pruned=expired,','return dict(active_same=active,pruned=expired,')
   b=replace(b,"  return dict(ok=True,logic_sha256=sha256(src).hexdigest(),single=scenario(False)","  one=scenario(False);two=scenario(True);events.append({});before=len(signs)\n  try:call(buy,'bad',at=t+10000)\n  except ValueError:bad=len(signs)==before\n  else:bad=False\n  return dict(ok=True,malformed_blocks=bad,logic_sha256=sha256(src).hexdigest(),single=one,multiple=two,real_file_race_tested=False,deploy_ready=False)\n  # return dict(ok=True,logic_sha256=sha256(src).hexdigest(),single=scenario(False)")
   return b
  g.update(guard_source=GUARD,fixture=fixture)
 exec(compile(text,'<pinned-retry-v16>','exec'),g);out=g['run'](a,k)
 if guard:
  s,m=out['single'],out['multiple'];out['regression_pass']=out['malformed_blocks'] and all(v['active_same'] and v['retry_blocked'] and not v['same_unit_signed_twice'] for v in (s,m)) and not s['new_checkout'] and s['issued_events']==1 and m['new_checkout'] and m['fresh_unit_selected'] and m['issued_events']==2
 return out
