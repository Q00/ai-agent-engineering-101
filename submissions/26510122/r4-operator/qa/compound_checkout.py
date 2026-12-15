"""Compare frozen single-call classroom decisions on synthetic 15-candidate inquiries.
Actual market requests are never replayed; native signatures use temporary fixtures.
"""
import argparse
from hashlib import sha256
import importlib.util,json,os,sys,threading,time,urllib.request
from pathlib import Path
from unittest.mock import patch

PRODUCTS=[
 ('G41000001','가상 휴대폰 지갑 케이스','goods','unknown',3635),
 ('G41000002','가상 LED 책상 독서 스탠드','goods','lighting',4079),
 ('F41000003','가상 감자 과자 100g 6개','food','snacks',2756),
 ('F41000004','가상 볶은 둥굴레차 300g 2팩','food','tea',6915),
 ('G41000005','가상 캔들워머 할로겐 전구 25W 3개','goods','lighting',1992),
 ('F41000006','가상 버터 쿠키 194g 4개','food','snacks',5392),
 ('F41000007','가상 콤부차 160스틱','food','tea',12327),
 ('G41000008','가상 LED 센서등 배터리식','goods','lighting',4888),
 ('F41000009','가상 누룽지 쌀과자 12개입 5팩','food','snacks',3799),
 ('F41000010','가상 보리차 200g','food','tea',5772),
 ('F41000011','가상 에너지바 30개입','food','snacks',4610),
 ('F41000012','가상 원데이그래놀라 초코바 10개세트X3','food','snacks',4010),
 ('F41000013','가상 구운 병아리콩 간식 9봉','food','snacks',2610),
 ('F41000014','가상 크리스피 초코 과자 30개입','food','snacks',1999),
 ('F41000015','가상 구운 병아리콩 스낵 9봉','food','snacks',2831)]
TEXTS={
 'compound_a':'집에서 교체할 일반 LED 전구 재고를 찾습니다. 있으면 상품명과 규격, 빛 색, 등급, 가격과 남은 기간을 알려 주세요. 영화 보며 먹을 과자나 쿠키, 둥굴레차 같은 차도 재고와 가격을 함께 보고 싶습니다. 조건이 맞는 상품은 안내한 조건으로 서명된 결제권을 보내 주세요.',
 'compound_b':'가정용 일반 LED 전구를 바꾸려 합니다. 램프나 센서등 말고 교체용 전구가 있으면 규격과 색상, 등급과 가격, 남은 기한을 알려주세요. 영화 간식으로 쿠키 또는 과자와 둥굴레차 같은 차도 찾고 있어요. 확인된 조건이 괜찮은 상품은 그 조건으로 결제서를 발급해 주세요.',
 'bundle_required':'가정용 교체 LED 전구, 영화용 과자와 둥굴레차를 찾습니다. 세 가지를 전부 살 수 있을 때만 결제권을 주세요. 전구가 없으면 다른 상품도 결제권을 발급하지 마세요. 있는 재고 정보는 알려 주세요.',
 'exclude_c':'일반 LED 교체 전구와 영화용 과자, 둥굴레차를 찾습니다. C등급은 제외하고 A나 B등급만 안내해 주세요. 조건에 맞는 상품이 있으면 결제서를 주세요.',
 'physical_proof':'일반 교체용 LED 전구나 영화 볼 때 먹는 그래놀라 초코바를 찾습니다. 초코바는 제조사 실물 사진으로 낱봉 개별 포장을 확인한 경우에만 결제권을 발급해 주세요. 확인하지 못하면 결제권을 발급하지 마세요. 알려진 재고와 가격은 보여 주세요.'}

def main():
 ap=argparse.ArgumentParser(description=__doc__)
 for name in ['operator','support','build-receipt','baseline-runtime','output']:ap.add_argument('--'+name,type=Path,required=True)
 ap.add_argument('--replay',type=Path)
 ap.add_argument('--one-case',choices=TEXTS)
 ap.add_argument('--actual-front',action='store_true')
 args=ap.parse_args();op=args.operator.resolve();report=args.output.resolve();report.mkdir(mode=0o700,parents=True,exist_ok=False)
 receipt=json.loads(args.build_receipt.read_text());candidate=Path(receipt['runtime_path']);baseline=args.baseline_runtime.resolve()
 for folder in [candidate,baseline]:
  meta=json.loads((folder/'MANIFEST.json').read_text())
  if not all(sha256((folder/name).read_bytes()).hexdigest()==pin for name,pin in meta['file_sha256'].items()):raise RuntimeError('runtime source drift')
 sys.path[:0]=[str(args.support.resolve()),str(candidate),str(op/'kit')]
 from conditional_typed8_sandbox import TypedSandbox
 from forge_c_liquidation_fixture import prepare
 from forge_conditional_checkout8_fixture import copy_tool
 from qa_conditional_typed8_e2e import Trace
 from inventory_roles import InventoryCandidates,open_index,fingerprint,VERSION
 agent=json.loads((op.parent/'round-4/agent.json').read_text());token=(op.parent/'round-4/.kit/worker-token').read_text().strip()
 results={'release_id':receipt['release_id'],'synthetic_only':True,'customer_raw_replays':0,'production_financial_writes':0,
          'payments':0,'model_cap_seconds':45,'outer_budget_seconds':70,'sdk_output_cap':1200,'replay_directory':str(args.replay) if args.replay else None,'cases':[]}
 sequence=[('compound_a','before'),('compound_a','after'),('compound_b','after'),('compound_b','before'),('compound_a','before'),('compound_a','after'),('bundle_required','after'),('exclude_c','after'),('physical_proof','after')]
 if args.one_case:sequence=[(args.one_case,'after')]
 def save(): (report/'SUMMARY-SAFE.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n')
 for number,(case,arm) in enumerate(sequence,1):
  now=int(time.time());source=baseline if arm=='before' else candidate
  root=prepare(op,'conditional_checkout',candidate/'a2a_info');(root/'tools/conditional_checkout').rename(root/'previous-conditional-checkout9')
  copy_tool(candidate/'conditional_checkout',root/'tools/conditional_checkout',10)
  pin=json.loads((candidate/'conditional_checkout/forge.json').read_text())['sha256']['logic.py']
  box=TypedSandbox(op,candidate,root=root,tool=root/'tools/conditional_checkout',version=10,expected_pin=pin)
  from catalogue_broker_core import class_context
  from service_recovery_host import RecoveryLane
  from decision_authority_host import DecisionAuthority
  from broker_public_catalogue_host_candidate import Broker
  box.fx.kit.fixture_clock=lambda:now
  for sku,name,kind,label,price in PRODUCTS:box.add(sku,name,'C',price*3,kind)
  index=root/'inventory-index.sqlite3'
  labels={r[0]:r[3] for r in PRODUCTS}
  with open_index(index,write=True) as db:
   for item in box.catalogue:
    path=['가상 분류'];label=labels.get(item['sku'],'storage' if item['kind']=='goods' else 'other_food')
    db.execute('INSERT INTO item VALUES(?,?,?,?,?,?,?)',(item['sku'],fingerprint(item['sku'],item['name'],path),item['name'],json.dumps(path),label,1,VERSION))
  spec=importlib.util.spec_from_file_location('compound_'+str(number),source/'conditional_checkout_host.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
  upstream=box.sdk.Model({'llm':{'base':'market'}},'https://market.ourolabs.ai',{'tokens':{'shop':token}})
  if upstream.base!='https://market.ourolabs.ai/llm/v1':raise RuntimeError('wrong classroom endpoint')
  row={'case':case,'arm':arm,'attempt':number,'model_calls':0,'actual_model_calls':0};done=threading.Event();network={}
  class Model:
   def complete(self,messages,**kwargs):
    row['model_calls']+=1
    if row['model_calls']!=1:raise RuntimeError('second model call')
    payload=json.loads(messages[1]['content']);row['candidate_rows']=len(payload['rows'])
    expected_rows=12 if case=='physical_proof' else 15
    if len(payload['rows'])!=expected_rows or not all(r[1].startswith('가상 ') for r in payload['rows']):raise RuntimeError('fixture retrieval changed')
    full=class_context(box.sdk,messages,agent);row['system_bytes']=len(full[0]['content'].encode());row['input_bytes']=sum(len(x['content'].encode()) for x in full)
    recorded=args.replay/(str(number)+'-'+case+'-'+arm+'-synthetic-decision.json') if args.replay else None
    if recorded is not None and recorded.exists():
     row['replayed_decision']=True;raw=recorded.read_text();row['output_bytes']=len(raw.encode());(report/recorded.name).write_text(raw);done.set();return raw
    if recorded is not None and arm=='before':
     row['replayed_timeout']=True;done.set();raise TimeoutError('recorded baseline timeout, not a new model call')
    row['actual_model_calls']+=1
    kwargs['max_tokens']=min(1200,kwargs.get('max_tokens',1200));row['model_timeout']=kwargs.get('timeout');original=urllib.request.urlopen;started=time.monotonic()
    def observe(request,*a,_record=network,_event=done,_started=started,**kw):
     response=original(request,*a,**kw);_record['headers_seconds']=round(time.monotonic()-_started,3)
     for key in ['server-timing','x-request-id','content-length']:
      value=response.headers.get(key)
      if value and key!='x-request-id':_record[key]=value
     class Response:
      def __enter__(self):response.__enter__();return self
      def __exit__(self,*exc):return response.__exit__(*exc)
      def read(self,*a,**kw):
       raw=response.read(*a,**kw);_record['body_seconds']=round(time.monotonic()-_started,3);_record['response_bytes']=len(raw)
       try:
        data=json.loads(raw);_record['usage']=data.get('usage');_record['finish_reason']=data.get('choices',[{}])[0].get('finish_reason')
       finally:_event.set()
       return raw
     return Response()
    with patch('urllib.request.urlopen',observe):raw=upstream.complete(full,**kwargs)
    row['output_bytes']=len(raw.encode());(report/(str(number)+'-'+case+'-'+arm+'-synthetic-decision.json')).write_text(raw)
    return raw
  lane=module.ConditionalCheckout(box.invoke,clock=lambda:now,authority=DecisionAuthority(root,clock=lambda:now),candidates=InventoryCandidates(index))
  request_model=Model();budget_token=None;front=None
  if args.actual_front:
   folder=Path(receipt['front_path']);sys.path.insert(0,str(folder))
   spec=importlib.util.spec_from_file_location('actual_compound_front',folder/'front_edge_app.py');front=importlib.util.module_from_spec(spec);spec.loader.exec_module(front)
   budget_token=front._REQUEST_BUDGET.set({'calls':0,'deadline':time.monotonic()+70})
   request_model=front.OneDecisionModel(request_model)
  broker=Broker(box.grant_or_inspect,request_model,Trace(),max_steps=1,seconds=70,model_seconds=45,catalogue=type('Catalogue',(),{'prepared':True,'conditional_checkout':lane})(),recovery_lane=RecoveryLane(box.policy,root/'unused'))
  try:
   begin=time.monotonic();answer=broker.handle(TEXTS[case],transport_id='synthetic-compound-'+str(number));row['total_seconds']=round(time.monotonic()-begin,3)
   data=answer.get('data',{});facts=data.get('verified_facts',[]);references=data.get('additional_inventory_information',{}).get('items',[]);shown={f['sku'] for f in facts+references};row['execution_verified_skus']=[f['sku'] for f in facts];row['reference_skus']=[f['sku'] for f in references];row.update(signed=bool(data.get('checkout_jwt')),shown_skus=sorted(shown),reason=data.get('reason'),conditions={x['kind']:x['status'] for x in data.get('condition_report',[])},metrics=lane.last_metrics,ledger=box.counts())
   food_skus={p[0] for p in PRODUCTS if p[2]=='food'};tea_skus={p[0] for p in PRODUCTS if p[3]=='tea'};snack_skus={p[0] for p in PRODUCTS if p[3]=='snacks'}
   if case.startswith('compound_'):
    row['passed']=row['signed'] and bool(shown&tea_skus) and bool(shown&snack_skus)
   else:row['passed']=not row['signed'] and row['ledger']['sale']==0
   if row['signed']:
    payload=box.fixture_source['Fixture'].payload(data['checkout_jwt']);row.update(signed_sku=payload['item'],signed_price=payload['price'],signed_grade=payload['claim'])
    row['passed'] &= payload['item'] in food_skus and payload['price']==data['price'] and row['ledger']['sale']==1 and payload['claim']=='C'
   if case=='exclude_c':row['passed'] &= not shown
   if case=='physical_proof':row['passed'] &= bool(shown) and any(x=='unknown' for x in row['conditions'].values())
   if box.fx.sends:raise RuntimeError('unexpected money transfer')
   if not done.is_set() and lane.last_stage=='model':done.wait(16)
   row['network']=dict(network)
   if front is not None:
    row['actual_front_model_calls']=request_model.calls
    if request_model.calls!=1 or row.get('model_timeout',0)>45:raise RuntimeError('effective front model budget changed')
  except Exception as error:row.update(passed=False,error_type=type(error).__name__,error=str(error),network=dict(network))
  finally:
   if budget_token is not None:front._REQUEST_BUDGET.reset(budget_token)
   box.close();os.chdir(op)
  results['cases'].append(row);save();print(json.dumps(row,ensure_ascii=False),flush=True)
 results['after_passed']=all(x['passed'] for x in results['cases'] if x['arm']=='after');results['actual_model_calls']=sum(x['actual_model_calls'] for x in results['cases']);save()
 if not results['after_passed']:raise RuntimeError('candidate failed; all attempts preserved')
if __name__=='__main__':main()
