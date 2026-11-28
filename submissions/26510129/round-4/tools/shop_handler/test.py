def test(run,kit):
 a=run.__globals__['answer'];p=run.__globals__['payload'];now=100000
 plan={'r':{'short':'새청무 쌀 5kg','words':['쌀','새청무','햅쌀'],'price':{'A':18300,'C':15300}},'e':{'short':'한계란 20구','words':['계란','달걀'],'price':{'A':8900}},'n':{'short':'칼국수','words':['칼국수'],'price':{'A':7200,'B':6200}}}
 u=[{'sku':'r','unit':'1','name':'새청무 쌀 5kg','grade':'A','expires_at':now+360000,'kind':'food'},{'sku':'e','unit':'2','name':'한계란 20구','grade':'A','expires_at':now+360000,'kind':'food'}]
 x=a('새청무 쌀과 두부 주세요','고객',plan,u,now,{})
 assert x['pick']['sku']=='r' and any('두부: 지금 없습니다' in s for s in x['lines']) and '두부' in x['unmet']
 assert len([s for s in x['lines'] if '새청무 쌀' in s])==1
 assert a('쌀 말고 계란 주세요','고객',plan,u,now,{})['pick']['sku']=='e'
 h={'1':{'who':'다른손님','until':now+300,'jwt':'j','price':18300,'grade':'A'}}
 x=a('쌀 주세요','고객',plan,u,now,h);assert x['pick'] is None and '결제 중' in x['lines'][0]
 h['1']['who']='고객';assert a('쌀 주세요','고객',plan,u,now,h)['pick']['unit']=='1'
 assert a('쌀 C등급은 싫어요','고객',plan,[dict(u[0],grade='C')],now,{})['pick'] is None
 assert a('쌀 주세요','고객',plan,[dict(u[0],expires_at=now+7199)],now,{})['pick'] is None
 assert a('뭐 팔아요?','고객',plan,u,now,{})['pick'] is None
 pick={'unit':'1','sku':'r','price':18300,'grade':'A'}
 assert set(p(pick,'task',now))=={'item','price','unit','task','claim','warranty_hours','iat'}
 old=[{'sku':'coffee','unit':'3','name':'커피','grade':'B','expires_at':now+100000,'list_price':10000}]
 assert a('커피 주세요','고객',plan,old,now,{})['pick']['price']==6200
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 x=a('쌀국수 컵라면이나 즉석식품 있나요?','고객',plan,u,now,{})
 assert x['pick'] is None and not any('새청무' in line for line in x['lines']) and '쌀국수' in x['unmet']
 for word in ['쌀국수','쌀과자','찹쌀','쌀떡','쌀가루','물티슈']:
  x=a(word+' 있나요','고객',plan,u,now,{});assert x['pick'] is None and word in x['unmet']
 assert len(p(pick,'12345678-1234-1234-1234-123456789abc',now)['task'])<=8
 assert a('쌀 주세요','고객',plan,u,now,{})['lines'][-1]=='결제서를 이 답에 첨부했습니다. 옮겨 적지 말고 그대로 결제하시면 됩니다.'
 x=a('초콜릿 있나요','고객',plan,u,now,{});assert x['unmet']==[None] and x['lines'][0]=='말씀하신 품목은 지금 없습니다. 마을곳간은 쌀·현미·칼국수·멸치·휴지와 요거트·계란을 둡니다.'
 noodle=[{'sku':'n','unit':'4','name':'칼국수','grade':'C','expires_at':now+100000,'list_price':10000,'kind':'food'}]
 x=a('칼국수 주세요','고객',plan,noodle,now,{});assert x['pick']['price']==4500 and x['lines'][0].startswith('알뜰')
 assert '/api/catalog' not in run.__code__.co_consts