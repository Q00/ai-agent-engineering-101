import importlib.util,sys,time
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS

def load(path):
 name='fixture_'+Path(path).stem
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m

def run(args,kit):
 mode=args.get('scenario','mixed')
 if mode not in ('mixed','refund'): return {'ok':False,'reason':'unknown scenario'}
 c=load('data/merchant_core.py');g=load('data/merchant_grade_info.py');w=load('tools/merchant_agent/logic.py');now=time.time()
 rows=[dict(sku='G02f9f99c',name='한상궁김치 총각김치 2kg',unit='fixture-kimchi',cost=5000,list_price=14500,grade='C',expires_at=now+36000,cert='fixture'),dict(sku='G65142db1',name='(냉장) 다담 된장/청국장/우렁강된장 양념 3개 골라담기(3종 택1)',unit='fixture-dadam',cost=6000,list_price=13000,grade='C',expires_at=now+300000,cert='fixture')]
 c.fetch_inv=lambda k:rows;c.catalog_map=lambda k:{x['sku'].lower():x for x in rows};c.load_mem=lambda a:(None,None);c.save_mem=lambda *a,**kw:None;g._core=lambda:c
 snapshot=g._parse_count_units({'units':rows});g._count_snapshot=lambda k:(snapshot,now)
 mixed=[('mixed','한상궁 총각김치 2kg의 등급 가격과 기한 및 다담 청국장 양념 재고 여부를 각각 알려주세요. 결제서는 발급하지 마세요.'),('dadam','다담 된장 청국장 양념 3개 골라담기 C등급 재고와 가격, 소비기한만 알려주세요. 결제서는 발급하지 마세요.')]
 refund=[('phone_policy','판매 가능한 스마트폰 본체가 있나요? 모델명, 가격, 보증·반품 조건만 알려 주세요. 케이스 말고 본체만요.'),('explicit_refund','주문번호 1234, 반품해 주세요.'),('refund_and_checkout','주문번호 1234 환불 부탁합니다. 한상궁 총각김치 2kg C등급 1개 사겠습니다. 서명 결제서 주세요.'),('policy_and_checkout','한상궁 총각김치 2kg C등급 1개 사겠습니다. 반품 정책 알려주시고 서명 결제서 주세요.'),('decline','한상궁 총각김치 2kg C등급 구매는 보류할게요.'),*mixed,('positive_control','한상궁 총각김치 2kg C등급 1개 사겠습니다. 서명 결제서 주세요.')]
 base=Path('data/mixed_sandbox');base.mkdir(parents=True,exist_ok=True);out=[]
 for label,q in (mixed if mode=='mixed' else refund):
  with TemporaryDirectory(dir=base) as d:
   p=Path(d)/'holds.json';c._hp=lambda:str(p);events=[]
   def synthetic_sign(*a,**kw):
    events.append('sign_jwt');return 'fixture.fixture.fixture'
   def forbidden(*a,**kw):
    events.append('blocked');raise RuntimeError('fixture operation forbidden')
   fake=NS(name='fixture',shop_url='https://fixture.invalid',market='https://fixture.invalid',sign_jwt=synthetic_sign,sign=forbidden,pay=forbidden,token=forbidden)
   r=w._run({'text':q,'task_id':'fixture-'+label},fake,lambda:g)
   reply=str(r.get('reply') or '');out.append({'case':label,'reply':reply,'refund_route':reply.startswith('환불·취소 요청'),'data_present':bool(r.get('data')),'sign_attempts':events.count('sign_jwt'),'blocked_operations':events.count('blocked'),'hold_created':p.exists(),'lock_created':p.with_suffix('.lock').exists()})
 return {'ok':True,'cases':out,'snapshot_count':len(snapshot),'production_changed':False}
