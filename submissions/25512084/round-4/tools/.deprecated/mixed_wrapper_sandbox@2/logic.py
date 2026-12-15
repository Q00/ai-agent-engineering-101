import importlib.util,time
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS

def load(path):
 s=importlib.util.spec_from_file_location('fixture_'+Path(path).stem,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

def run(args,kit):
 c=load('data/merchant_core.py');s=load('data/merchant_switch.py');g=load('data/merchant_grade_info.py');w=load('tools/merchant_agent/logic.py');now=time.time()
 rows=[dict(sku='G02f9f99c',name='한상궁김치 총각김치 2kg',unit='fixture-kimchi',cost=5000,list_price=14500,grade='C',expires_at=now+36000,cert='fixture'),dict(sku='G65142db1',name='(냉장) 다담 된장/청국장/우렁강된장 양념 3개 골라담기(3종 택1)',unit='fixture-dadam',cost=6000,list_price=13000,grade='C',expires_at=now+300000,cert='fixture')]
 c._m=lambda:NS(CAP={},GRADE_CAP={(x['sku'].lower(),'C'):4490 if '김치' in x['name'] else 11900 for x in rows});c.catalog_map=lambda k:{x['sku'].lower():x for x in rows};c.fetch_inv=lambda k:rows;c.load_mem=lambda a:(None,None);c.save_mem=lambda *a,**kw:None;c.answer=lambda a,k:s.answer(a,k,c);g._core=lambda:c
 snapshot=g._parse_count_units({'units':rows});g._count_snapshot=lambda k:(snapshot,now)
 calls=[]
 def forbidden(*a,**kw):calls.append(1);raise RuntimeError('sign forbidden')
 fake=NS(name='fixture',shop_url='https://fixture.invalid',sign_jwt=forbidden,sign=forbidden,pay=forbidden)
 qs=['안녕하세요. 집에서 먹을 한상궁김치 총각김치 2kg가 필요합니다. 오늘 실제 재고가 있으면 등급, 남은 기한, 최종 가격을 알려주세요. 치약·칫솔이나 청국장 장류도 취급하시면 실제 재고 여부 알려주세요. 결제서는 발급하지 마세요.','한상궁 총각김치 2kg의 등급 가격과 기한 및 다담 청국장 양념 재고 여부를 각각 알려주세요. 결제서는 발급하지 마세요.','다담 된장 청국장 양념 3개 골라담기 C등급 재고와 가격, 소비기한만 알려주세요. 결제서는 발급하지 마세요.']
 base=Path('data/mixed_sandbox');base.mkdir(parents=True,exist_ok=True)
 with TemporaryDirectory(dir=base) as d:
  c._hp=lambda:str(Path(d)/'holds.json')
  out=[w._run({'text':q},fake,lambda:g) for q in qs]
  return {'replies':[r.get('reply') for r in out],'data_present':[bool(r.get('data')) for r in out],'sign_attempts':len(calls),'hold_created':(Path(d)/'holds.json').exists(),'synthetic_inventory':len(rows),'snapshot_count':len(snapshot)}
