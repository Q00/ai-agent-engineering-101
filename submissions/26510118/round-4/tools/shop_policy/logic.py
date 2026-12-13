import fcntl,json,os,re
from datetime import datetime,timezone
from pathlib import Path
P=Path('data/policy.json')
F={'minimum_cash':1000000,'required_grade':'A','retail_cap_pct':100,'warranty_hours':72,'private_sales':True,'fee_pct':1,'fee_flat':210,'refund_risk_pct':3,'holding_bp_per_hour':50,'first_markdown_pct_of_retail':90,'late_markdown_hours':40,'late_pct_of_retail':80,'clear_before_hours':48,'review_buy_cost':500000,'quote_valid_seconds':120,'wholesale_gap_seconds':10}
L={'haggle_pct':(80,70,90),'display_min_retail':(100000,70000,150000),'inquiry_min_retail':(40000,30000,60000),'stock_cost_cap':(6000000,2000000,10000000),'first_markdown_hours':(24,12,36),'forum_interval_minutes':(10,5,30)}
K='checkout_unknown_order_seconds';R='restock_targets'
OWNER={'checkout_order_grace_seconds':120,K:900};NEW={**OWNER,K:300}
def valid(k,v):
 if k in L:return type(v) is int and L[k][1]<=v<=L[k][2]
 if k==R:return isinstance(v,dict) and all(isinstance(s,str) and re.fullmatch(r'G[0-9a-f]{8}',s) and isinstance(t,dict) and set(t)=={'target','expected_price'} and type(t['target']) is int and 1<=t['target']<=3 and type(t['expected_price']) is int and t['expected_price']>0 for s,t in v.items())
 return k=='display_skus' and isinstance(v,list) and all(isinstance(s,str) and re.fullmatch(r'[^\s\x00-\x1f\x7f]+',s) for s in v) and len(set(v))==len(v)
def initial():return {'schema':1,'fixed':F.copy(),'adjustable':{**{k:v[0] for k,v in L.items()},'display_skus':[],R:{}},'history':[]}
def validate(d):
 f=d['fixed'];a=d['adjustable'];old=set(L)|{'display_skus'}
 if d['schema']!=1 or f not in (F,{**F,**OWNER},{**F,**NEW}) or any(type(f[k])!=type(v) for k,v in {**F,**OWNER}.items() if k in f) or not isinstance(d['history'],list) or set(a) not in (old,old|{R}) or not all(valid(k,v) for k,v in a.items()):raise ValueError('invalid_policy_file')
 return d
def load():return validate(json.loads(P.read_text()))
def change(d,a,reason,at):
 if not isinstance(a,dict) or not a:raise ValueError('changes_required')
 if not isinstance(reason,str) or not reason.strip() or len(reason)>1000:raise ValueError('reason_required_max_1000')
 if not all(valid(k,v) for k,v in a.items()):raise ValueError('invalid_adjustment')
 diff={k:{'before':d['adjustable'].get(k),'after':v} for k,v in a.items() if v!=d['adjustable'].get(k)}
 if diff:d['adjustable'].update(a);d['history'].append({'at':at,'reason':reason.strip(),'changes':diff})
 return bool(diff)
def owner(d,at):
 if all(k in d['fixed'] for k in OWNER):return False
 d['fixed'].update(OWNER)
 d['history'].append({'at':at,'reason':'2026-11-27 주인 결정: 구매 의사 확인 후 발행, 주문 만료+2분(모르면 15분) 잠금. 해제는 결제서 취소가 아님. 미정산 입금은 검증 후 원 송금인에게 받은 돈만 한 번 환불. 48시간 정리 유지. 냉장고·건조기·소파 소량 시험.','changes':{k:{'before':None,'after':v} for k,v in OWNER.items()}})
 return True
def owner_5m(d,at):
 before=d['fixed'].get(K)
 if before==300:return False
 if before!=900:raise ValueError('previous_lock_policy_missing')
 d['fixed'][K]=300
 d['history'].append({'at':at,'reason':'2026-11-28 앱 주인 m246e64: 결제 4건은 발행 1~3분 뒤, 15분 내 미결제 사례는 끝내 미구매. 방문 최대 4분. 신규 잠금 5분, 기존 잠금 유지, 지연 미정산 입금은 검증 후 기존 환불 기준 적용.','changes':{K:{'before':before,'after':300}}})
 return True
def save(d):
 t=P.with_suffix('.tmp')
 with t.open('w',encoding='utf-8') as f:
  json.dump(d,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
 os.replace(t,P)
def view(d,updated=False):
 h=d['history'];return {'ok':True,'updated':updated,'fixed':d['fixed'],'adjustable':d['adjustable'],'history_count':len(h),'last_change':h[-1] if h else None}
def run(args,kit):
 o=args.get('op','get')
 if getattr(kit,'testing',False):return {'ok':False,'error':'policy_io_disabled_in_test'}
 try:
  if o=='get':return view(load())
  if o not in ('init','change','record_owner_lock','record_owner_lock_5m'):return {'ok':False,'error':'invalid_op'}
  P.parent.mkdir(exist_ok=True)
  with P.with_suffix('.lock').open('a') as l:
   fcntl.flock(l,fcntl.LOCK_EX|fcntl.LOCK_NB)
   try:d=load()
   except FileNotFoundError:
    if o!='init':raise
    d=initial();save(d);return view(d,True)
   at=datetime.now(timezone.utc).isoformat(timespec='seconds')
   w=owner(d,at) if o=='record_owner_lock' else owner_5m(d,at) if o=='record_owner_lock_5m' else change(d,args.get('changes'),args.get('reason'),at) if o=='change' else False
   if w:save(d)
   return view(d,w)
 except FileNotFoundError:err='not_initialized'
 except BlockingIOError:err='policy_busy'
 except ValueError as e:err=str(e) if str(e) in ('changes_required','reason_required_max_1000','invalid_adjustment','previous_lock_policy_missing') else 'invalid_policy_file'
 except (OSError,TypeError,KeyError):err='policy_read_write_failed'
 return {'ok':False,'error':err}
