import re,time,httpx
SYN={'계란':['계란','달걀','에그'],'쌀':['쌀','백미','현미','잡곡'],'두부':['두부'],'김치':['김치'],'생수':['생수','먹는물','물'],'과자':['과자','스낵','간식'],'국수':['국수','면','라면','누들','스파게티'],'휴지':['휴지','화장지','티슈'],'커피':['커피','원두'],'세탁세제':['세탁세제','세제','세탁용세제'],'섬유유연제':['섬유유연제','유연제'],'치약':['치약','버블치약'],'칫솔':['칫솔','칫솔꽂이'],'샴푸':['샴푸']}
def n(x): return re.sub(r'[^가-힣a-zA-Z0-9]','',str(x)).lower()
def run(args,kit):
 t=args.get('text',''); cat=next((c for c,ws in SYN.items() if any(n(w) in n(t) for w in ws)),None)
 if not cat:return {'reply':'요청하신 품목을 찾지 못했습니다.','state':'completed'}
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); us=r.json().get('units',[])
 except Exception: us=[]
 ms=[u for u in us if any(n(w) in n(u.get('name','')) for w in SYN[cat])]
 if not ms:return {'reply':f'지금 {cat}은(는) 없습니다','state':'completed'}
 u=ms[0]; cost=int(u.get('cost',0)); price=int((cost*1.15+210)/.99+0.999999); grade=u.get('grade') or u.get('certificate_grade') or '미상'; exp=u.get('expires_at') or u.get('shelf_life') or '상품별 표시'; war=u.get('warranty') or '24시간'
 p={'sku':u.get('sku'),'quantity':1,'price':price,'shop':kit.address('shop'),'iat':int(time.time())}; jwt=kit.sign_jwt(p,'shop')
 return {'reply':f"{u.get('name',cat)} 1개: 인증서 등급 {grade}, 남은 기한 {exp}, 보증 {war}, {price}원. 서명된 결제서를 함께 드립니다.",'data':{'checkout_jwt':jwt,'sku':u.get('sku'),'price':price},'state':'completed'}
