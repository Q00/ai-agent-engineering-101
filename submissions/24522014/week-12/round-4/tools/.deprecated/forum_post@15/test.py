import time,re
def test(run,kit):
 goods=[{'kind':'goods','sku':'G00327e80','name':'[다우닝] 플라나 베이직 4인 전체 천연가죽 소파','grade':'A'},{'kind':'goods','sku':'G000f6cda','name':'지나송 커튼 특대형','grade':'B'}]
 r=run({'test_units':goods,'test_goods':True},kit)
 assert r.get('ok') is True
 t=str(r.get('text',''))
 assert '100,000크레딧' in t
 assert '190,000' not in t
 assert '35,000크레딧' in t
 assert 'G00327e80' not in t
 assert '등급 A, 1개' in t
 assert len(t)<=240
 now=int(time.time())
 skus=['Gab7c8b3d','G02f9f99c','G0011e806','G35745411','Gdd41552f','G1f5bc355','G159be1f8','G36ca7485','Gtest0008','Gtest0009','Gtest0010','Gtest0011']
 ns=[128,65,40,30,20,15,12,10,4,3,2,1]
 plan=dict(zip(skus,ns))
 food=[]
 for i,s in enumerate(skus):
  exp=now+(6+i if i>=10 else 60+i)*3600
  food.append({'kind':'food','sku':s,'name':'[브랜드] 시험물건%02d 아주 긴 이름의 상품'%i,'grade':'B','cost':10000,'supplied_at':now,'list_price':0,'expires_at':exp})
 a=run({'test_units':food+goods,'test_plan':plan,'test_turn':0},kit)
 assert a['ok'] and a['mode']=='food'
 t=a['text']
 assert len(t)<=240
 assert len(a['skus'])==5 and len(set(a['skus']))==5
 assert t.startswith('[kcwarni-mart] ')
 assert t.endswith(' 물건 이름만 보내세요')
 assert ' / 소파 100,000 커튼 35,000(값 제안 받음)' in t
 assert '190,000' not in t and '오늘 드실' not in t
 assert 'Gab7c8b3d' in a['skus'] and 'G02f9f99c' in a['skus']
 assert '유정란 20구' in t and '총각김치 2kg' in t
 assert len([s for s in a['skus'] if s in ('Gtest0010','Gtest0011')])==1
 assert '오늘 시험물건' in t
 assert all(p>=f for p,f in a['prices'])
 shown=[int(x.replace(',','')) for x in re.findall(r' ([\d,]+)\(B,',t.split(' / ')[0])]
 assert len(shown)==5 and all(x>=11324 for x in shown)
 b=run({'test_units':food+goods,'test_plan':plan,'test_turn':1},kit)
 assert b['ok'] and b['text']!=t and len(b['text'])<=240
 assert len([s for s in b['skus'] if s in skus[:8]])>=2
 c=run({'test_units':food,'test_plan':plan,'test_turn':0},kit)
 assert c['ok'] and '소파' not in c['text'] and '커튼' not in c['text'] and '값 제안' not in c['text']
 d=run({'test_units':food+goods[:1],'test_plan':plan,'test_turn':0},kit)
 assert d['ok'] and '소파 100,000(값 제안 받음)' in d['text'] and '커튼' not in d['text']
 longf=[dict(x,grade='B'*30) for x in food]
 e=run({'test_units':longf+goods,'test_plan':plan,'test_turn':0},kit)
 assert e['ok'] and len(e['text'])<=240 and len(e['skus'])<5 and e['skus'][0]=='Gab7c8b3d'
 assert '소파 100,000' in e['text']
 old=[dict(x,expires_at=now-10) for x in food]
 assert run({'test_units':old,'test_plan':plan},kit)['ok'] is False
 return True
