from pathlib import Path
from types import SimpleNamespace
import argparse,hashlib,importlib.util,json,sys,tempfile,time
parser=argparse.ArgumentParser(description='Synthetic classroom marketing; publisher is a stub and cannot post.')
parser.add_argument('--operator',type=Path,required=True)
parser.add_argument('--build-receipt',type=Path,required=True)
parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args();op=args.operator.resolve();work=args.output.resolve();work.mkdir(mode=0o700,parents=True,exist_ok=False)
receipt=json.loads(args.build_receipt.read_text());runtime=Path(receipt['runtime_path']);front=Path(receipt['front_path'])
raw=(front/'MANIFEST.json').read_bytes()
if hashlib.sha256(raw).hexdigest()!=receipt['front_manifest_sha256']:raise RuntimeError('front manifest drift')
if not all(hashlib.sha256((front/name).read_bytes()).hexdigest()==pin for name,pin in json.loads(raw)['files'].items()):raise RuntimeError('front source drift')
sys.path[:0]=[str(op/'kit'),str(op/'deploy'),str(front),str(runtime)]
import agent_kit
spec=importlib.util.spec_from_file_location('marketing_conversion_candidate',front/'seller_marketing_host.py');host=importlib.util.module_from_spec(spec);spec.loader.exec_module(host)
manifest=json.loads((front/'MANIFEST.json').read_text());binding,helpers=host.binding_helpers(op,front,manifest);campaign=helpers['campaign']
token=(op.parent/'round-4/.kit/worker-token').read_text().strip()
model=agent_kit.Model({'llm':{'base':'market'}},'https://market.ourolabs.ai',{'tokens':{'shop':token}})
if model.base!='https://market.ourolabs.ai/llm/v1':raise RuntimeError('wrong classroom model')
results={'release_id':receipt['release_id'],'actual_classroom':True,'synthetic_only':True,'actual_posts':0,'payments':0,'cases':[]}
for case,text,want in [('current_snack_request','공부하면서 먹을 과자를 지금 찾고 있어요. 상품가 3000크레딧 이하면 좋고 C등급도 괜찮아요. 현재 있는 상품 안내 부탁합니다.',True),('past_fish_review','오늘 가상마트에서 생선을 못 샀네요. 다른 가게에도 원하는 건 없다니 번거롭군요. 방문 전에 재고를 확인하는 게 좋겠습니다.',False)]:
 root=Path(tempfile.mkdtemp(prefix='marketing-synthetic-',dir=work));sku='G40000001';thread=100001;decisions=[]
 source={'schema':'synthetic one-turn marketing','status':'options','valid_until':time.time()+120,'spotlight_allowed':False,
    'selection_policy':{},'items':[{'sku':sku,'grade':'C','name':'가상 초코 과자 30개입' if want else '가상 바로먹는 구운 동전 쥐포 400g','price':1999 if want else 3818,'category':'식품>기타 가공식품>과자' if want else '식품>해산물>가공/조리 생선','expiry':int(time.time())+86400,'certificate':True,'spotlight_eligible':False,'pack_label':'unknown','pack_count':None}],
    'reply_options':[{'thread':thread,'request':text,'eligible':[{'sku':sku,'grade':'C'}]}]}
 class Publisher:
  def run(self,name,mode,args,*,d):
   if name!='forum_marketing' or mode!='call':raise RuntimeError('unexpected tool')
   if args['action']=='reconcile':return {'ok':True,'result':{'status':'nothing_to_reconcile'}}
   if args['action']=='slate_context':return {'ok':True,'result':source}
   if args['action']=='publish':
    decisions.append(args['decision']);return {'ok':True,'result':{'status':'synthetic_selected'}}
   raise RuntimeError('unexpected operation')
 fixture_helpers={'campaign':campaign,'privacy':SimpleNamespace(public_source=lambda env,now:env),
   'scope':SimpleNamespace(ordinary_context=lambda *a:source,validate_scope=lambda *a:source)}
 components=(agent_kit,root,{'llm':{'base':'market'}},model,Publisher(),{'name':'outseop-r4','market':'https://synthetic.invalid','tokens':{},'addresses':{}})
 cycle=host.SDKForumCycle(root,runtime,components,fixture_helpers,binding,SimpleNamespace(generation=binding['generation'],enabled=lambda:True),customer_active=lambda:False,maintenance=lambda:False,refresh=lambda:None)
 start=time.monotonic();res=cycle(job=1,recovery_only=False,deadline=time.monotonic()+80)
 passed=(len(decisions)==1 and decisions[0]=={'action':'reply','thread':thread,'sku':sku,'grade':'C'}) if want else len(decisions)==0 and res.get('model_calls')==1 and 'error_type' not in res
 row={'case':case,'passed':passed,'result':res,'decisions':decisions,'seconds':round(time.monotonic()-start,3)};results['cases'].append(row)
 (work/'MARKETING-CLASSROOM-SAFE.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n');print(json.dumps(row,ensure_ascii=False),flush=True)
results['passed']=all(x['passed'] for x in results['cases']);(work/'MARKETING-CLASSROOM-SAFE.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n')
if not results['passed']:raise RuntimeError('marketing classroom validation failed')
