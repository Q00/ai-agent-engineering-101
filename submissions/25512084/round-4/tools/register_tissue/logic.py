import httpx,time
from pathlib import Path
P=Path('data/merchant_v59.py')
def rows(x):
 if isinstance(x,list):return x
 if isinstance(x,dict):
  for k in ('units','items','inventory','stock','products','data','body'):
   if k in x:
    y=rows(x[k])
    if y is not None:return y
 return None
def transform(s):
 old="left=float(u.get('expires_at',1e30))-now";new="left=float(u.get('expires_at') if u.get('expires_at') is not None else 1e30)-now"
 if old in s:s=s.replace(old,new,1)
 elif new not in s:raise ValueError('expiry source mismatch')
 old2="    det=f'{name} | SKU {u[\"sku\"]} | 가격 {p:,}크레딧 | 등급 {ug or \"미표기\"} | 소비기한 {date} (잔여 {int(left//3600)}시간)'"
 new2="    det=f'{name} | SKU {u[\"sku\"]} | 가격 {p:,}크레딧 | 등급 {ug or \"미표기\"} | 소비기한 {date}' + (f' (잔여 {int(left//3600)}시간)' if expiry else '')"
 if old2 in s:s=s.replace(old2,new2,1)
 elif new2 not in s:raise ValueError('display source mismatch')
 marker="'화장지':['화장지','휴지','크리넥스']"
 if marker not in s:s=s.replace('SYN={','SYN={'+marker+',',1)
 marker2="('ge7c7a1f6', 'B'): 18765"
 if marker2 not in s:s=s.replace('GRADE_CAP={','GRADE_CAP={'+marker2+',',1)
 compile(s,str(P),'exec');return s
def run(args,kit):
 r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();units=rows(r.json()) or []
 matches=[u for u in units if str(u.get('sku','')).lower()=='ge7c7a1f6' and u.get('grade')=='B' and (u.get('expires_at') is None or float(u['expires_at'])>time.time())]
 if not matches or any(18765-187-210<int(u.get('cost',0))+210 for u in matches):return {'ok':False,'reason':'inventory_or_cost','count':len(units)}
 s=P.read_text(encoding='utf8');n=transform(s)
 if not kit.testing and n!=s:P.write_text(n,encoding='utf8')
 return {'ok':True,'changed':n!=s,'price':18765,'units':len(matches)}
