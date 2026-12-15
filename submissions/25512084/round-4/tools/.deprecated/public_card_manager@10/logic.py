import json,httpx,datetime

def run(args,kit):
 mode=args.get('mode')
 if mode=='read':
  r=httpx.get(kit.shop_url.rstrip('/')+'/.well-known/agent-card.json',timeout=15);r.raise_for_status()
  b=httpx.get(kit.market.rstrip('/')+'/api/shops',timeout=15);b.raise_for_status()
  return {'status':r.status_code,'card':r.json(),'board_shops':[x for x in b.json().get('shops',[]) if str(x.get('pubkey','')).lower()==kit.address('shop').lower()]}
 if mode!='write':return {'error':'invalid mode'}
 r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status(); b=r.json(); inv=b.get('inventory',b)
 if not isinstance(inv,dict) or not isinstance(inv.get('sku_summary'),list):return {'error':'inventory summary unavailable; unchanged'}
 summary=inv['sku_summary']; names=[]
 for x in summary:
  if not isinstance(x,dict) or not x.get('sku') or not x.get('name') or not isinstance(x.get('quantity'),int) or x['quantity']<1:return {'error':'invalid summary; unchanged'}
  names.append(x['name'])
 if inv.get('sku_count') is not None and inv['sku_count']!=len(summary):return {'error':'incomplete summary; unchanged'}
 with open('card.json',encoding='utf8') as f:card=json.load(f)
 now=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime('%m월 %d일 %H:%M KST')
 card['description']='실재고의 등급·가격·소비기한을 확인하고 명시적 단일 구매 요청에 서명 결제서를 발급합니다. '+now+' 재고 확인: '+(' / '.join(names) if names else '현재 재고 없음')+'. 재고와 조건은 변동되므로 주문 시 다시 확인해 주세요.'
 with open('card.json','w',encoding='utf8') as f:json.dump(card,f,ensure_ascii=False,indent=2)
 return {'written':True,'sku_count':len(names),'card':card}
