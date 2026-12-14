import json,httpx
from pathlib import Path

def run(args,kit):
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();d=r.json(); units=d['units']; names=[]
  for u in units:
   if u.get('available',True) and u.get('name') and u.get('grade') in ('A','B','C'):
    names.append(str(u['name'])+' '+u['grade']+'등급')
  text='집에 필요한 것, 예산에 맞게. 현재 재고: '+(', '.join(names) if names else '확인된 상품 없음')+'. 가격과 유통기한, 상태 및 보증은 문의 시 재확인합니다.'
  card={'name':kit.name,'description':text,'version':'1.0.0','skills':[]}
  Path('card.json').write_text(json.dumps(card,ensure_ascii=False,indent=2));return {'ok':True,'description':text}
 except Exception as e:return {'ok':False,'error':str(e)}