import json,math,re
import httpx
SYN={'계란':['계란','달걀'],'쌀':['쌀','백미','현미','잡곡'],'두부':['두부'],'김치':['김치'],'생수':['생수','물','식수'],'휴지':['휴지','화장지','티슈'],'샴푸':['샴푸'],'세탁세제':['세탁세제','세제','세탁'],'섬유유연제':['섬유유연제'],'치약':['치약'],'칫솔':['칫솔'],'국수':['국수','면','라면','스파게티'],'커피':['커피']}
def n(x): return re.sub(r'\\s+','',str(x or '').lower())
def run(args,kit):
 text=args.get('text',''); t=n(text); wanted=next((k for k,v in SYN.items() if any(n(x) in t for x in v)),text.strip() or '상품')
 try:
  us=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15).json().get('units',[])
 except Exception: us=[]
 words=SYN.get(wanted,[wanted]); candidates=[u for u in us if any(n(w) in n(str(u.get('name',''))+' '+str(u.get('category',''))) for w in words)]
 if not candidates:return {'reply':f'지금 {wanted}은 없습니다','state':'completed'}
 u=candidates[0]; cost=int(u.get('cost',0)); price=math.ceil((cost*1.15+210)/.99)
 customer=args.get('claimed_from') or 'unknown'
 try: counts=json.load(open('customer_counts.json',encoding='utf-8'))
 except Exception: counts={}
 count=int(counts.get(customer,0))+1; counts[customer]=count
 try: json.dump(counts,open('customer_counts.json','w',encoding='utf-8'),ensure_ascii=False)
 except Exception: pass
 discount=''
 if count>=2: price=max(math.ceil((cost+210)/.99),math.floor(price*.97)); discount=f' 단골 할인 3% 적용, {count}번째 구매.'
 payload={'sku':u.get('sku'),'qty':1,'price':price,'buyer':args.get('claimed_from'),'shop':kit.address('shop')}
 jwt=kit.sign_jwt(payload,'shop'); grade=u.get('grade') or u.get('certificate_grade') or '미기재'; expiry=u.get('expires_at') or u.get('expiry') or '기한 정보 없음'
 return {'reply':f'{u.get("name",wanted)} {grade}등급, 남은 기한 {expiry}, 24시간 보증, {price}원입니다.{discount} 바로 결제 가능한 결제서입니다.','data':{'checkout_jwt':jwt,'sku':u.get('sku'),'price':price},'state':'completed'}
