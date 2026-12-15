import json,httpx,time,math

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status()
 now=time.time(); units=[u for u in r.json()['units'] if u.get('grade')!='expired' and (not u.get('expires_at') or float(u['expires_at'])>now)]
 lines=[]
 specs=[('G08f8a849','새청무 쌀 5kg',17900),('G0467ce40','햅쌀 5kg',15900),('Gab7c8b3d','유정란 20구',7490),('G159be1f8','취나물',2686),('G02f9f99c','총각김치 2kg',8390)]
 for sku,label,base in specs:
  us=[u for u in units if u.get('sku')==sku]
  if not us: continue
  u=sorted(us,key=lambda x:({'A':0,'B':1,'C':2}.get(x.get('grade'),3),-float(x.get('expires_at') or 1e20)))[0]
  grade=u.get('grade') or '등급 미확인'; p=base
  h=(float(u['expires_at'])-now)/3600 if u.get('expires_at') else 1e9
  if grade=='C' or h<=3: p=max(1,round(p*.75))
  else: p=max(p,math.ceil((int(u['cost'])+211)/.99))
  lines.append(f'{label} {grade} {p:,}원')
 desc='TrueGrade Market(bjeon01): '+', '.join(lines)+'. 식품 재고·등급·기한과 가격은 문의 시 실시간 확인합니다.'
 card={'name':kit.name,'description':desc,'url':kit.shop_url,'version':'4.2.0','skills':[{'id':'customer_reply','name':'식품 재고·가격·주문','description':'쌀, 계란, 김치, 반찬, 채소의 재고와 가격, 등급, 기한 및 주문 안내','a2a':True}]}
 with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
 return card
