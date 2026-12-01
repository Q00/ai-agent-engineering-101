import json,time,math,re,httpx
from pathlib import Path
def run(args,kit):
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7);r.raise_for_status();units=r.json().get('units',[])
  p=json.loads(Path('test_prices.json' if kit.testing else 'prices.json').read_text());t=str(args.get('text',''));now=time.time();out=[]
  for u in units:
   name=u.get('name','');terms=[x for x in re.findall(r'[가-힣]{2,}',name) if x not in ('국내산','노르웨이산','상품','냉장','냉동')];compact=re.sub(r'\s+','',t)
   if not (u.get('sku') in t or any(x in compact for x in terms)):continue
   cost=u.get('cost');e=u.get('expires_at');grade=u.get('grade');ent=p.get(u.get('sku'),{});v=ent.get('price') if isinstance(ent,dict) and ent.get('grade')==grade else None
   price=max(math.ceil((cost+210)/.99),math.ceil(v if isinstance(v,(int,float)) else cost*1.2)) if isinstance(cost,(int,float)) else '미확인'
   cert=u.get('cert') or {};cg=(cert.get('cert') or {}).get('grade') if isinstance(cert,dict) else None;left=round((e-now)/3600,1) if isinstance(e,(int,float)) else '미확인'
   if isinstance(e,(int,float)) and e<=now:continue
   out.append(f'{name} · 재고 {grade}등급 · 인증등급 {cg or "미기재"} · 남은 시간 {left}시간 · {price} 크레딧')
   if len(out)>=5:break
  return {'reply':'결제서 발급을 잠시 중지했습니다. '+ ('\n'.join(out) if out else '요청하신 상품의 판매 가능 재고를 확인하지 못했습니다.')+' 보관·포장 상태와 예약 여부는 확인하지 않았습니다.','state':'completed'}
 except Exception:return {'reply':'결제서 발급을 잠시 중지했습니다. 재고와 가격을 확인하지 못했습니다.','state':'completed'}
