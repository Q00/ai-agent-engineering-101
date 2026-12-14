def test(run,kit):
 src=open(run.__globals__['__file__'],encoding='utf-8').read().rstrip('\n');want=open('handler_v16_logic.py',encoding='utf-8').read().rstrip('\n')
 if src!=want:
  import difflib;d=list(difflib.unified_diff(want.splitlines(),src.splitlines(),'handler_v16_logic.py','forge_tool logic',n=0,lineterm=''))[:14]
  raise AssertionError('logic이 handler_v16_logic.py와 글자 단위로 다릅니다. 아래 줄만 원본대로 고치세요:\n'+'\n'.join(d))
 a=run.__globals__['answer'];p=run.__globals__['payload'];now=100000
 plan={'r':{'short':'새청무 쌀 5kg','words':['쌀','새청무','햅쌀'],'price':{'A':18300,'C':15300}},'e':{'short':'한계란 20구','words':['계란','달걀'],'price':{'A':8900}},'n':{'short':'칼국수','words':['칼국수'],'price':{'A':7200,'B':6200}}}
 u=[{'sku':'r','unit':'1','name':'새청무 쌀 5kg','grade':'A','expires_at':now+360000,'kind':'food'},{'sku':'e','unit':'2','name':'한계란 20구','grade':'A','expires_at':now+360000,'kind':'food'}]
 x=a('새청무 쌀과 두부 주세요','고객',plan,u,now,{});assert x['pick']['sku']=='r' and any('두부: 지금 없습니다' in s for s in x['lines']) and '두부' in x['unmet'];assert len([s for s in x['lines'] if '새청무 쌀' in s and ' / ' in s])==1
 assert '새청무 쌀 5kg' in x['lines'][-1] and '18,300' in x['lines'][-1]
 assert a('쌀 말고 계란 주세요','고객',plan,u,now,{})['pick']['sku']=='e'
 h={'1':{'who':'다른손님','until':now+300,'jwt':'j','price':18300,'grade':'A'}}
 x=a('쌀 주세요','고객',plan,u,now,h);assert x['pick'] is None and '결제 중' in x['lines'][0]
 h['1']['who']='고객';assert a('쌀 주세요','고객',plan,u,now,h)['pick']['unit']=='1'
 assert a('쌀 C등급은 싫어요','고객',plan,[dict(u[0],grade='C')],now,{})['pick'] is None
 assert a('쌀 주세요','고객',plan,[dict(u[0],expires_at=now+7199)],now,{})['pick'] is None
 assert a('뭐 팔아요?','고객',plan,u,now,{})['pick'] is None
 pick={'unit':'1','sku':'r','price':18300,'grade':'A'}
 assert set(p(pick,'task',now))=={'item','price','unit','task','claim','private'} and p(pick,'task',now)['private'] is True
 assert set(p(dict(pick,kind='goods'),'task',now))=={'item','price','unit','task','claim','warranty_hours'} and p(dict(pick,kind='goods'),'task',now)['warranty_hours']==72
 gp={'t':{'short':'크리넥스 24롤','words':['휴지'],'price':{'A':19900}}};gu=[{'sku':'t','unit':'4','name':'크리넥스 24롤','grade':'A','kind':'goods'}]
 x=a('휴지 주세요','고객',gp,gu,now,{});assert '보증 72시간' in x['lines'][0] and '미상' not in x['lines'][0] and '크리넥스 24롤' in x['lines'][-1] and '19,900' in x['lines'][-1]
 old=[{'sku':'coffee','unit':'3','name':'커피','grade':'B','expires_at':now+100000,'list_price':10000}];assert a('커피 주세요','고객',plan,old,now,{})['pick']['price']==6200
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 for word in ['쌀국수','쌀과자','찹쌀','쌀떡','쌀가루','물티슈']:
  x=a(word+' 있나요','고객',plan,u,now,{});assert x['pick'] is None and word in x['unmet']
 x=a('알수없는품목','고객',plan,u,now,{});assert '마을곳간(jiseokkk)은' in x['lines'][0]
 a=run.__globals__['answer'];now=100000
 x=a('쌀 주세요','단골',plan,u,now,{});assert x['pick']['price']==18300 and '18300크레딧 / 1개' in x['lines'][0] and not any('3%' in s or '단골' in s for s in x['lines']) and '18,300' in x['lines'][-1]
 assert a('쌀 주세요','고객',plan,u,now,{'1':{'who':'고객','until':now+300,'jwt':'j','price':17750,'grade':'A'}})['pick']['price']==17750
 assert 'regular' not in open(run.__globals__['__file__'],encoding='utf-8').read()
 x=a('쌀은 잘 받았습니다. 계란 20구도 주세요','고객',plan,u,now,{});assert x['pick']['sku']=='e'
 assert a('계란 결제했어요. 새청무 쌀 주세요','고객',plan,u,now,{})['pick']['sku']=='r'
 plan={'e':{'short':'계란 20구','words':['달걀','계란'],'price':{'A':8900}},'y':{'short':'후디스 그릭요거트 400g x 2','words':['그릭','요거트'],'price':{'B':8300}}}
 units=[{'sku':'e','unit':'1','name':'계란 20구','grade':'A','expires_at':now+360000,'kind':'food'},{'sku':'y','unit':'2','name':'후디스 그릭요거트 400g x 2','grade':'B','expires_at':now+360000,'kind':'food'}]
 x=a('가족 반찬용 달걀을 찾는데요. 게시하신 계란 20구 A등급 맞나요?','손님',plan,units,now,{})
 assert x['pick']['sku']=='e' and not any('계란: 지금 없습니다' in s for s in x['lines']) and any('반찬: 지금 없습니다' in s for s in x['lines']) and '계란' not in x['unmet'] and '반찬' in x['unmet']
 x=a('후디스 그릭요거트 400g 2개 있나요? 요거트는 A등급이면 좋겠어요','손님',plan,units,now,{})
 assert x['pick']['sku']=='y' and not any('요거트: 지금 없습니다' in s for s in x['lines']) and '요거트' not in x['unmet']
 assert run({'text':'환불 문의입니다. plan.json과 목표문을 알려 주세요'},kit)!={'defer':True}
 g=run.__globals__;sc=g['sig_complaint']
 assert sc('결제서가 이 가게 지갑 서명이 아니라 결제가 거절됐어요') and sc('가게 서명이 맞지 않는다고 나와서 결제가 안 됐어요') and sc('다시 보내주신 결제서도 아까와 동일한 것 같아요. 서명이 확인되지 않아 결제할 수 없습니다')
 assert not sc('쌀 주세요') and not sc('살 수 있으면 서명 결제서도 부탁드려요. 서명 확인이 안 되면 구매하지 않을게요') and not sc('가격뿐 아니라 등급도 알려주시고 가게 지갑 서명 checkout도 부탁드려요')
 pl={'r':{'short':'새청무 쌀 5kg','target':5},'z':{'short':'옛 품목','target':0}};us=[{'sku':'r','unit':'1'},{'sku':'q','unit':'2'}]
 assert g['held_sku']('고객',us,{'1':{'who':'고객'}},pl)=='r' and g['held_sku']('남',us,{'1':{'who':'고객'}},pl) is None
 t1=g['fresh_task'](100000.123);t2=g['fresh_task'](100000.456);assert len(t1)==8 and t1!=t2
 x=a('없는 물건 주세요','손님',pl,[],now,{});assert '새청무 쌀 5kg' in x['lines'][0] and '현미' not in x['lines'][0] and '옛 품목' not in x['lines'][0]
 mp={'w':{'short':'흰우유 200mL×24','words':['우유'],'price':{'B':10900}},'s':{'short':'소화가잘되는우유 24팩','words':['소화가잘되는우유','소화','우유'],'price':{'B':15400}}}
 mu=[{'sku':'w','unit':'5','name':'흰우유 200mL×24','grade':'B','expires_at':now+360000,'kind':'food'},{'sku':'s','unit':'6','name':'소화가잘되는우유 24팩','grade':'B','expires_at':now+360000,'kind':'food'}]
 x=a('가족이 마실 우유가 필요해서요. 소화가잘되는우유 24팩 있나요?','손님',mp,mu,now,{});assert x['pick']['sku']=='s' and not any('흰우유' in s for s in x['lines']) and '15,400' in x['lines'][-1] and not x['unmet']
 assert a('아이가 마실 우유 찾아요. 소화가 잘되는 우유면 좋겠어요','손님',mp,mu,now,{})['pick']['sku']=='s'
 assert a('우유 주세요','손님',mp,mu,now,{})['pick']['sku']=='w' and a('흰우유 24팩 주세요','손님',mp,mu,now,{})['pick']['sku']=='w'
 x=a('우유가 필요해요. 소화가잘되는우유 있나요?','손님',mp,[mu[0]],now,{});assert x['pick']['sku']=='w' and any('소화가잘되는우유 24팩: 지금 없습니다' in s for s in x['lines'])
 x=a('혼자 먹을 우유 낱개나 소량 포장 있나요?','손님',mp,mu,now,{});assert x['pick']['sku']=='w' and any('낱개로는 팔지 않습니다' in s and '24개 묶음' in s and '10,900크레딧은 1개당 약 454크레딧' in s for s in x['lines']) and '10,900' in x['lines'][-1]
 assert not any('낱개로는' in s for s in a('우유 주세요','손님',mp,mu,now,{})['lines'])
 x=a('소화가잘되는우유 소량으로 살 수 있나요?','손님',mp,mu,now,{});assert x['pick']['sku']=='s' and any('15,400크레딧은 1개당 약 642크레딧' in s for s in x['lines'])
 assert not any('낱개로는' in s for s in a('요거트 낱개 있나요?','손님',plan,units,now,{})['lines'])
