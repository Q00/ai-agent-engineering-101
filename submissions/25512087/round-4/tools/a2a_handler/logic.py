import urllib.request,json,math

def run(args,kit):
 text=str(args.get('text','')).strip()
 req=urllib.request.Request(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')})
 with urllib.request.urlopen(req,timeout=15) as r: units=json.loads(r.read()).get('units',[])
 groups=[('세탁세제',['세탁세제','세탁용세제']),('샴푸',['샴푸']),('생수',['생수','먹는샘물']),('치약',['치약']),('칫솔',['칫솔']),('섬유유연제',['섬유유연제']),('계란',['계란','달걀']),('쌀',['쌀','백미','현미']),('두부',['두부']),('김치',['김치']),('휴지',['휴지','화장지','티슈']),('과자',['과자','스낵']),('커피',['커피']),('국수',['국수','라면','스파게티'])]
 requested=[(k,w) for k,w in groups if any(x in text for x in w)]
 if not requested:return {'reply':'지금 요청하신 품목은 없습니다','state':'completed'}
 canon,words=requested[0]; matches=[]
 for u in units:
  n=str(u.get('name','')).lower()
  if not any(x.lower() in n for x in words):continue
  if canon=='치약' and any(z in n for z in ['칫솔꽂이','거치대','걸이','홀더']):continue
  if canon=='칫솔' and any(z in n for z in ['칫솔꽂이','거치대','걸이','홀더']):continue
  matches.append(u)
 if not matches:return {'reply':f'지금 {canon}은(는) 없습니다','state':'completed'}
 u=matches[0]; price=math.ceil((int(u.get('cost',0))*1.15+210)/0.99)
 jwt=kit.sign_jwt({'sku':u.get('sku'),'unit_id':u.get('unit_id',u.get('id')),'quantity':1,'amount':price,'to':kit.address('shop')},'shop')
 return {'reply':f"{u.get('name',canon)} 1개, 인증서 등급 {u.get('grade',u.get('certificate_grade','미기재'))}, 남은 기한 {u.get('expiry',u.get('shelf_life','상품별 표시'))}, 보증 24시간, {price}원입니다. 서명된 결제서입니다.",'data':{'checkout_jwt':jwt,'sku':u.get('sku'),'price':price},'state':'completed'}
