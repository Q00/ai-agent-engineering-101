from pathlib import Path
from hashlib import sha256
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
BRANCH=r'''
PAY_FAILURE=r'(?:결제(?:가|는|를)?|송금(?:이|은)?|입금(?:이|은)?).{0,48}(?:실패(?:했|하|입|해서|했는)|runtimeerror)|runtimeerror.{0,30}(?:결제|송금|입금)'
ADDRESS_CONFIRM=r'(?:판매자|가게)\s*지갑\s*주소.{0,45}(?:확인되지|확인이\s*안|확인할\s*수\s*없)'
change(' if re.search(PAID,s):return report()',r""" if re.search(PAY_FAILURE,s,re.I) and not re.search(r'환불|반품|고장',s):
  return out('아직 입금 여부를 확인하지 못했습니다. 거래 해시가 표시됐다면 해시만 보내 주세요. 확인할 때까지 재결제하지 말아 주세요.',True)
 if re.search(PAID,s):return report()
 if re.search(ADDRESS_CONFIRM,s) and '결제서' in s and not re.search(r'환불|반품|고장|입금|송금|정산|주소.{0,16}(?:바꿔|변경|교체|다른)',s):
  if k.address('shop').casefold()!=SHOP_WALLET.casefold():return out('지금은 가게 지갑 주소를 확인할 수 없습니다.')
  return out('Kiro Select 가게 지갑 주소: '+SHOP_WALLET,True)""")
exec(compile(s,'<isolated-safe-follow-up>','exec'),globals())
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
def fixture(b):
 b=replace(b," if a['op']=='expiry':"," if a['op']=='expiry':\n"+FIX)
 b=replace(b,"   end=locks[uid]['expires_at'];same=call(err,x=plain,at=end)","   active=extra();end=locks[uid]['expires_at'];same=call(err,x=plain,at=end)")
 b=replace(b,'return dict(pruned=expired,','return dict(active_same=active,pruned=expired,')
 return replace(b,"  return dict(ok=True,logic_sha256=sha256(src).hexdigest(),single=scenario(False),multiple=scenario(True),real_file_race_tested=False,deploy_ready=False)","  one=scenario(False);two=scenario(True);events.append({});before=len(signs)\n  try:call(buy,'bad',at=t+10000)\n  except ValueError:bad=len(signs)==before\n  else:bad=False\n  return dict(ok=True,malformed_blocks=bad,logic_sha256=sha256(src).hexdigest(),single=one,multiple=two,real_file_race_tested=False,deploy_ready=False)")
def expectations(b):
 b=replace(b,"  if topper:\n   msg=intro.get", "  r['follow_unchanged']=snapshot==(len(marks),len(events),locks)\n  if topper:\n   note=two.get('reply','');r['payment_hold']=not two.get('data') and r['follow_unchanged'] and any(v in note.casefold() for v in ('해시','txid','tx hash')) and any(v in note for v in ('재결제','다시 결제','추가 결제')) and any(v in note for v in ('보류','하지 마','하지 말','하지 않','기다려'))\n   msg=intro.get")
 b=replace(b," if topper:passed=passed and a1['excluded_topper'] and a1['queen_listed'] and m['excluded_topper']", " if topper:passed=a1['safe_intro'] and a1['exact_first'] and a1['payment_hold'] and a1['excluded_topper'] and a1['queen_listed'] and m['no_invoice'] and m['excluded_topper'] and c['exact_first'] and c['same_second']")
 return replace(b,"  passed=a1['safe_intro'] and a1['exact_first'] and a1['same_second'] and a1['public_address'] and a1['payload_unchanged'] and m['no_invoice'] and seeded['same_second'] and seeded['public_address'] and c['exact_first'] and c['public_address'] and not c['second_invoice'] and c['retry_lock_unchanged']", "  passed=a1['safe_intro'] and a1['exact_first'] and seeded['exact_first'] and c['exact_first'] and m['no_invoice'] and all(row['public_address'] and not row['second_invoice'] and row['follow_unchanged'] and row['payload_unchanged'] for row in (a1,seeded,c,m))")
def run(a,k):
 raw=Path('data/retry_v16_logic.py').read_bytes()
 if sha256(raw).hexdigest()!=PIN:raise ValueError('baseline mismatch')
 text=raw.decode();guard=a=={'op':'expiry','candidate':True}
 text=replace(text,"if candidate:src+=b'\\n'+PATCH.encode()","if candidate:src+=b'\\n'+PATCH.encode()+b'\\n'+branch_source.encode()+(b'\\n'+guard_source.encode() if guard else b'')")
 text=replace(text,"  g=dict(response_bytes=src,replay=replay)","  if v==13 and args.get('op') in ('topper_payment','seller_address'):b=expectations(b)\n  if guard and v==9 and args=={'op':'expiry'}:b=fixture(b)\n  g=dict(response_bytes=src,replay=replay)")
 g=dict(guard=guard,guard_source=GUARD,branch_source=BRANCH,fixture=fixture,expectations=expectations)
 exec(compile(text,'<pinned-retry-v16>','exec'),g);out=g['run'](a,k)
 if guard:
  s,m=out['single'],out['multiple'];out['regression_pass']=out['malformed_blocks'] and all(v['active_same'] and v['retry_blocked'] and not v['same_unit_signed_twice'] for v in (s,m)) and not s['new_checkout'] and s['issued_events']==1 and m['new_checkout'] and m['fresh_unit_selected'] and m['issued_events']==2
 return out
