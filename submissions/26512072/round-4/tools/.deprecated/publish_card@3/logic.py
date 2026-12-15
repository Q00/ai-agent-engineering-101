import json,httpx,time,math

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); now=time.time(); units=[u for u in r.json()['units'] if u.get('grade')!='expired' and (not u.get('expires_at') or float(u['expires_at'])>now)]
 lines=[]
 for sku,label in [('Gab7c8b3d','유정란 20구'),('G159be1f8','취나물'),('G02f9f99c','총각김치 2kg')]:
  us=[u for u in units if u.get('sku')==sku]
  if not us: continue
  u=sorted(us,key=lambda x:({'A':0,'B':1,'C':2}.get(x.get('grade'),3),-float(x.get('expires_at') or 1e20)))[0]; p={'Gab7c8b3d':7490,'G02f9f99c':8390}.get(sku,round(int(u['list_price'])*.68)); h=(float(u['expires_at'])-now)/3600 if u.get('expires_at') else 1e9
  p=max(1,round(p*(.65 if h<=1 else .75))) if u.get('grade')=='C' or h<=3 else max(p,math.ceil((int(u['cost'])+211)/.99))
  lines.append(f'{label} {u.get("grade") or "등급 미확인"} {p:,}원')
 card={'name':kit.name,'description':'TrueGrade Market(bjeon01): '+', '.join(lines)+'. 식품 재고·등급·기한과 가격은 문의 시 실시간 확인합니다.','url':kit.shop_url,'version':'4.2.0','skills':[{'id':'customer_reply','name':'식품 재고·가격·주문','description':'계란, 김치, 반찬, 채소, 두부의 재고와 가격, 등급, 기한 및 주문 안내','a2a':True}]}
 with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
 return card
