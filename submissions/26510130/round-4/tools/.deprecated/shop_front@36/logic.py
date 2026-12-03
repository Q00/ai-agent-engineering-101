def patch(s):
 start=s.index("     result=z['offer'];offer=result.get('data',{});token=offer.get('checkout_jwt','')")
 end=s.index(' assert old in s;',start)
 replacement="""     result=z['offer'];offer=result.get('data',{});price=int(offer.get('price',0))
     return {'reply':'결제서는 정상입니다. buy에 agent kingsssik만 넣어 주세요. 상품가 %s + 수수료 %s = 총 %s크레딧입니다 (가스 별도). 예약은 발급 후 10분입니다.'%(format(price,','),format(price//100+210,','),format(price+price//100+210,',')),'data':offer,'state':'input_required'}\"\"\"
"""
 return s[:start]+replacement+s[end:]

def run(args,kit):
 args=dict(args); data=args.get('data')
 if not isinstance(data,dict):data={}
 if not data.get('sku') and not data.get('item') and not data.get('acceptable'):
  text=args.get('text') or ''
  aliases=[('새청무','G08f8a849'),('씻어나온쌀','G0467ce40'),('씻어 나온 쌀','G0467ce40'),('한상궁','G02f9f99c'),('후디스','G5e1cf31d'),('크리넥스','Ge7c7a1f6'),('둥굴레차','G0746760c'),('취나물','G159be1f8')]
  for word,sku in aliases:
   if word in text:
    data=dict(data);data['sku']=sku;args['data']=data;break
 with open('shop_front_v31_snapshot.py',encoding='utf-8') as f:s=f.read()
 s=s.replace("'kingsssik'", "kingsssik")
 ns={};exec(compile(patch(s),'shop_front_v31_fixed.py','exec'),ns)
 return ns['run'](args,kit)
