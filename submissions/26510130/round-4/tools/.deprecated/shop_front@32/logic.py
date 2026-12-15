def patch(s):
 start=s.index('     result=z[\'offer\'];offer=result.get(\'data\',{});token=offer.get(\'checkout_jwt\',\'\')')
 end=s.index('\n\n assert old in s;',start)
 replacement="""     result=z['offer'];offer=result.get('data',{});price=int(offer.get('price',0))
     return {'reply':'이미 보내 드린 결제서를 이용해 주세요. 상품가 %s + 수수료 %s = 총 %s크레딧입니다 (가스 별도). 예약은 발급 후 10분입니다.'%(format(price,','),format(price//100+210,','),format(price+price//100+210,',')),'state':'input_required'}\"\"\""""
 return s[:start]+replacement+s[end:]

def run(args,kit):
 with open('shop_front_v31_snapshot.py',encoding='utf-8') as f:s=f.read()
 ns={};exec(compile(patch(s),'shop_front_v31_fixed.py','exec'),ns)
 return ns['run'](args,kit)
