from pathlib import Path
_ns={}
exec(compile(Path('handler_v16_test.py').read_text(encoding='utf8'),'previous_test','exec'),_ns)
def test(run,kit):
 _ns['test'](run,kit)
 a=run.__globals__['answer'];now=100000
 plan={'e':{'short':'계란 20구','words':['달걀','계란'],'price':{'A':8900}},'y':{'short':'후디스 그릭요거트 400g x 2','words':['그릭','요거트'],'price':{'B':8300}}}
 units=[{'sku':'e','unit':'1','name':'계란 20구','grade':'A','expires_at':now+360000,'kind':'food'},{'sku':'y','unit':'2','name':'후디스 그릭요거트 400g x 2','grade':'B','expires_at':now+360000,'kind':'food'}]
 x=a('가족 반찬용 달걀을 찾는데요. 게시하신 계란 20구 A등급 맞나요?','손님',plan,units,now,{})
 assert x['pick']['sku']=='e' and not any('계란: 지금 없습니다' in s for s in x['lines']) and any('반찬: 지금 없습니다' in s for s in x['lines']) and '계란' not in x['unmet'] and '반찬' in x['unmet']
 x=a('후디스 그릭요거트 400g 2개 있나요? 요거트는 A등급이면 좋겠어요','손님',plan,units,now,{})
 assert x['pick']['sku']=='y' and not any('요거트: 지금 없습니다' in s for s in x['lines']) and '요거트' not in x['unmet']
