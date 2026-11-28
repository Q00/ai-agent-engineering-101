def test(run,kit):
 a=run.__globals__['answer'];p=run.__globals__['payload'];now=100000
 plan={'r':{'short':'새청무 쌀 5kg','words':['쌀','새청무','햅쌀'],'price':{'A':18300,'C':15300}},'e':{'short':'한계란 20구','words':['계란','달걀'],'price':{'A':8900}},'n':{'short':'칼국수','words':['칼국수'],'price':{'A':7200,'B':6200}}}
 u=[{'sku':'r','unit':'1','name':'새청무 쌀 5kg','grade':'A','expires_at':now+360000,'kind':'food'},{'sku':'e','unit':'2','name':'한계란 20구','grade':'A','expires_at':now+360000,'kind':'food'}]
 x=a('새청무 쌀과 두부 주세요','고객',plan,u,now,{});assert x['pick']['sku']=='r' and any('두부: 지금 없습니다' in s for s in x['lines']) and '두부' in x['unmet'];assert len([s for s in x['lines'] if '새청무 쌀' in s])==1
 assert a('쌀 말고 계란 주세요','고객',plan,u,now,{})['pick']['sku']=='e'
 h={'1':{'who':'다른손님','until':now+300,'jwt':'j','price':18300,'grade':'A'}}
 x=a('쌀 주세요','고객',plan,u,now,h);assert x['pick'] is None and '결제 중' in x['lines'][0]
 h['1']['who']='고객';assert a('쌀 주세요','고객',plan,u,now,h)['pick']['unit']=='1'
 assert a('쌀 C등급은 싫어요','고객',plan,[dict(u[0],grade='C')],now,{})['pick'] is None
 assert a('쌀 주세요','고객',plan,[dict(u[0],expires_at=now+7199)],now,{})['pick'] is None
 assert a('뭐 팔아요?','고객',plan,u,now,{})['pick'] is None
 assert set(p({'unit':'1','sku':'r','price':18300,'grade':'A'},'task',now))=={'item','price','unit','task','claim','warranty_hours','iat'}
 old=[{'sku':'coffee','unit':'3','name':'커피','grade':'B','expires_at':now+100000,'list_price':10000}];assert a('커피 주세요','고객',plan,old,now,{})['pick']['price']==6200
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 for word in ['쌀국수','쌀과자','찹쌀','쌀떡','쌀가루','물티슈']:
  x=a(word+' 있나요','고객',plan,u,now,{});assert x['pick'] is None and word in x['unmet']
 x=a('알수없는품목','고객',plan,u,now,{});assert '마을곳간(jiseokkk)은' in x['lines'][0]
