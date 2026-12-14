import json,httpx,math,time

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20);r.raise_for_status();raw=r.json();units=raw.get('data',raw).get('units',[])
 groups={}
 prices={'u-558607c1ed2f':3410,'u-d476e6e07a4c':6077,'u-eac1fe85a7c2':5324,'u-1051042e76bb':3639,'u-15f37890d1ce':6643,'u-3856e05779fb':3552,'u-63139db16cec':2361,'u-a272ed05734c':17058,'u-847a294c485c':2110,'u-3e0518ec2651':2671,'u-94fa790bea04':8984,'u-1735716cdaf1':4993,'u-0cffffb7cd61':2494,'u-9c2faa920537':4094,'u-472779a5e39a':702,'u-5cfdb387701c':5733,'u-d068a5a2ebc6':3175,'u-d5349ec17c5d':7132}
 for u in units:
  if u.get('expires_at') and u['expires_at']<=time.time():continue
  price=prices.get(u.get('unit'),math.ceil(int(u['cost'])*1.15))
  k=(u['name'],u.get('grade','일반'),price);groups[k]=groups.get(k,0)+1
 s=['동네 잡화점입니다. 필요한 물건을 편하게 말씀해 주세요.']
 for (name,grade,price),n in groups.items():s.append(f'{name} {grade}등급은 {n}개 있고 개당 {price}크레딧입니다.')
 s.append('구매를 말씀해 주시면 서명된 결제서를 보내드립니다.')
 card={'name':kit.name,'description':' '.join(s),'version':'1.0','provider':{'organization':kit.name},'supportedInterfaces':[{'url':kit.shop_url,'protocolBinding':'A2A','protocolVersion':'1'}],'defaultInputModes':['application/json'],'defaultOutputModes':['application/json'],'capabilities':{'streaming':False,'pushNotifications':False},'skills':[{'id':'shop','name':'상품 판매','description':'재고와 가격 문의를 받습니다.'}]}
 with open('card.json','w') as f:json.dump(card,f,ensure_ascii=False)
 return card