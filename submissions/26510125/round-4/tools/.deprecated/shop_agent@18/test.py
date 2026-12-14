import os,time,httpx,json
from unittest.mock import patch
class R:
 def __init__(self,obj):self.obj=obj;self.headers={}
 def raise_for_status(self):pass
 def json(self):return self.obj
def test(run,kit):
 now=int(time.time());units=[]
 for i,n in enumerate(['쌀 5kg','우유','계란','김치','두부','둥굴레차']):units.append({'unit':'u'+str(i),'sku':'G%08x'%i,'name':n,'category':'식품','list_price':10000,'cost':3000,'grade':'A','expires_at':now+100000,'kind':'food','cert':{'sig':'원본'}})
 def get(url,**kw):return R({'units':units,'restock':{'opens_at':now+600}} if url.endswith('/api/inventory') else {'entries':[]})
 def reset():
  try:os.remove('holds.json')
  except FileNotFoundError:pass
 with patch.object(httpx,'get',get):
  reset();a=run({'text':'치약 있어요?','task_id':'a'},kit);assert '없음' in a['reply'] and '도매 창' in a['reply'] and not a.get('data')
  reset();b=run({'text':'쌀 우유 치약','task_id':'b'},kit);assert len(b['data']['checkout_jwts'])==2 and '쌀' in b['reply'] and '우유' in b['reply']
  c=run({'text':'깎아 주세요','task_id':'b'},kit);assert c.get('data');d=run({'text':'더 깎아 주세요','task_id':'b'},kit);assert not d.get('data') and '어렵' in d['reply']
  reset();e=run({'text':'G00000002','task_id':'c'},kit);assert '계란' in e['reply'] and '우유' not in e['reply'] and 'checkout_jwt' in e['data']
  reset();f=run({'text':'안녕하세요','task_id':'d'},kit);assert len(f['data']['checkout_jwts'])==5 and f['reply'].count('최종가')==5
  reset();g=run({'text':'안녕하세요 치약 있어요?','task_id':'e'},kit);assert not g.get('data') and '없음' in g['reply']
  reset();h=run({'text':'차 있어요?','task_id':'f'},kit);assert '둥굴레차' in h['reply']
 reset()