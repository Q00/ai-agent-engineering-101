"""Synthetic classroom comparison with the existing isolated native checkout fixture."""
from contextlib import closing
from unittest.mock import patch
import httpx
from hashlib import sha256
import argparse, importlib.util, json, os, sys, time
from pathlib import Path

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--operator',type=Path,required=True)
    parser.add_argument('--support',type=Path,required=True)
    parser.add_argument('--build-receipt',type=Path,required=True)
    parser.add_argument('--baseline-runtime',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--one-case',choices=['alternatives','c_checkout','physical_proof','related_only','no_alternatives'])
    parser.add_argument('--arm',choices=['before','after'])
    args=parser.parse_args();op=args.operator.resolve();support=args.support.resolve()
    work=args.output.resolve();work.mkdir(mode=0o700,parents=True,exist_ok=False)
    receipt=json.loads(args.build_receipt.read_text());new=Path(receipt['runtime_path'])
    old=args.baseline_runtime.resolve()
    for folder in [old,new]:
        manifest=json.loads((folder/'MANIFEST.json').read_text())
        if not all(sha256((folder/name).read_bytes()).hexdigest()==digest for name,digest in manifest['file_sha256'].items()):
            raise RuntimeError('frozen runtime drift')
    sys.path[:0]=[str(support),str(new),str(op/'kit')]
    from conditional_typed8_sandbox import TypedSandbox
    from forge_c_liquidation_fixture import prepare
    from forge_conditional_checkout8_fixture import copy_tool
    from qa_conditional_typed8_e2e import Trace
    import inventory_roles as candidate_index
    spec=importlib.util.spec_from_file_location('baseline_inventory',old/'inventory_roles.py')
    old_index=importlib.util.module_from_spec(spec);spec.loader.exec_module(old_index)
    cases=[
      ('alternatives','',False),
      ('c_checkout','',True),
      ('physical_proof','',False),('related_only','',False),('no_alternatives','',False)]
    if args.one_case:cases=[r for r in cases if r[0]==args.one_case]
    texts={
      'alternatives':'출근길에 먹을 견과류를 찾습니다. 그래놀라 같은 대체품도 보여 주세요. 상품명 구성과 등급, 시장 등록 기한, 상품 가격을 알려 주세요. 지금은 결제권을 발급하지 마세요.',
      'c_checkout':'견과류 대신 그래놀라 초코바 대안을 수락합니다. 추가 1% 즉시 할인 가격으로 구매할게요. C등급도 괜찮습니다. 상품명 구성과 시장 등록 기한, 상품가를 알려 주고 현재 재고가 있으면 이 초코바 결제권을 발급해 주세요.',
      'physical_proof':'현장용 견과류나 그래놀라 대체품을 보고 있습니다. 제조사 실물 사진으로 각 낱봉의 개별 포장이 확인된 경우에만 결제권을 발급해 주세요. 확인 안 되면 발급하지 마세요.'}
    texts['related_only']='출근길에 먹을 견과류를 찾습니다. 없다면 같은 용도의 다른 품목도 보여 주세요. 지금은 결제권을 발급하지 마세요.'
    texts['no_alternatives']='견과류만 찾습니다. 대체품은 원하지 않습니다. 재고가 없으면 없다고 알려 주세요. 결제권도 발급하지 마세요.'
    nuts,bar='F40000002','F40000001'
    agent=json.loads((op.parent/'round-4/agent.json').read_text())
    token=(op.parent/'round-4/.kit/worker-token').read_text().strip()
    now=int(time.time());results={'synthetic_only':True,'actual_classroom':True,'customer_raw_replays':0,
           'production_financial_writes':0,'money_transfers':0,'release_id':receipt['release_id'],'cases':[]}
    def save(): (work/'CLASSROOM-COMPARISON-SAFE.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n')
    for case,_,expected in cases:
      for arm,source,index_source in [('before',old,old_index),('after',new,candidate_index)]:
        if args.arm and arm!=args.arm:continue
        root=prepare(op,'conditional_checkout',new/'a2a_info')
        (root/'tools/conditional_checkout').rename(root/'previous-conditional-checkout9')
        version=11 if arm=='after' else 10
        copy_tool(source/'conditional_checkout',root/'tools/conditional_checkout',version)
        pin=json.loads((source/'conditional_checkout/forge.json').read_text())['sha256']['logic.py']
        box=TypedSandbox(op,new,root=root,tool=root/'tools/conditional_checkout',version=version,expected_pin=pin)
        from catalogue_broker_core import class_context
        from service_recovery_host import RecoveryLane
        from decision_authority_host import DecisionAuthority
        from broker_public_catalogue_host_candidate import Broker
        box.fx.kit.fixture_clock=lambda:now

        box.add(bar,'가상 원데이그래놀라 초코바 10개세트X3','C',8000,'food')
        index=root/'index.sqlite3'
        with candidate_index.open_index(index,write=True) as db:
          for item in box.catalogue:
            label='nuts' if item['sku']==nuts else 'sweets' if item['sku']==bar else 'other_food' if item['kind']=='food' else 'storage'
            path=['가상 분류']
            db.execute('INSERT INTO item VALUES(?,?,?,?,?,?,?)',(item['sku'],candidate_index.fingerprint(item['sku'],item['name'],path),item['name'],json.dumps(path),label,1,candidate_index.VERSION))
        if arm=='after':
          from inventory_use_profiles import ensure,VERSION as USE_VERSION
          with candidate_index.open_index(index,write=True) as db:
            ensure(db)
            for item in box.catalogue:
              if item['sku']==bar:
                fp=candidate_index.fingerprint(item['sku'],item['name'],['가상 분류'])
                db.execute('INSERT INTO use_profile VALUES(?,?,?,?,?)',(bar,fp,'granola_bar',now,USE_VERSION));db.commit()
        outer={};exec(compile((root/'tools/conditional_checkout/logic.py').read_bytes(),'native-outer','exec'),outer)
        def invoke(details,*,timeout):
          with patch.dict(box.native,{'load_issuer':lambda _:box.core,'AUTH_POLICY':box.policy}),patch.object(httpx,'get',box.market_get),patch.object(httpx,'post',box.fx.post):
            # Outer tool loader must return this sandbox's exact native dictionary.
            if 'TYPED' in outer:outer['TYPED']=box.native
            return outer['run'](details,box.fx.kit)
        spec=importlib.util.spec_from_file_location('conversion_'+arm,source/'conditional_checkout_host.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        upstream=box.sdk.Model({'llm':{'base':'market'}},'https://market.ourolabs.ai',{'tokens':{'shop':token}})
        if upstream.base!='https://market.ourolabs.ai/llm/v1':raise RuntimeError('wrong model endpoint')
        row={'case':case,'arm':arm,'model_calls':0}
        class Model:
          def complete(self,messages,**kwargs):
            row['model_calls']+=1
            if row['model_calls']!=1:raise RuntimeError('extra model call')
            payload=json.loads(messages[1]['content']);row['candidate_skus']=[r[0] for r in payload['rows']]
            if not all(r[1].startswith('가상 ') for r in payload['rows']):raise RuntimeError('non-synthetic stock')
            kwargs['max_tokens']=min(1200,kwargs.get('max_tokens',1200))
            begin=time.monotonic()
            try:raw=upstream.complete(class_context(box.sdk,messages,agent),**kwargs)
            except Exception as e:
              row['model_error']={'type':type(e).__name__,'status':getattr(e,'code',None),'message':str(e)[:160]};raise
            row['model_seconds']=round(time.monotonic()-begin,3)
            (work/(case+'-'+arm+'-synthetic-decision.json')).write_text(raw)
            return raw
        lane=module.ConditionalCheckout(invoke,clock=lambda:now,authority=DecisionAuthority(root,clock=lambda:now),candidates=index_source.InventoryCandidates(index))
        broker=Broker(box.grant_or_inspect,Model(),Trace(),max_steps=1,seconds=70,model_seconds=45,
            catalogue=type('Catalogue',(),{'prepared':True,'conditional_checkout':lane})(),recovery_lane=RecoveryLane(box.policy,root/'unused-public-snapshot'))
        try:
          start=time.monotonic();answer=broker.handle(texts[case],transport_id='synthetic-conversion-'+case)
          data=answer.get('data',{});facts=data.get('verified_facts',[]);shown=[f['sku'] for f in facts]+[r['sku'] for r in data.get('reference_information',[]) if isinstance(r,dict) and 'sku'in r]
          row.update(total_seconds=round(time.monotonic()-start,3),signed=bool(data.get('checkout_jwt')),
            shown_skus=shown,reason=data.get('reason'),conditions={x['kind']:x['status'] for x in data.get('condition_report',[])},
            ledger=box.counts(),metrics=lane.last_metrics,alternative_offers=data.get('alternative_offers',[]),response_text=str(answer.get('reply',answer.get('message',answer.get('text',''))))[:3500],answer_keys=sorted(answer),status=answer.get('status'),host_error=data.get('error'))
          row['passed']=((bar in shown if case!='no_alternatives' else bar not in shown) and row['signed']==expected)
          if case=='related_only' and arm=='after':row['passed'] &= lane.last_metrics.get('related_candidate_rows',0)>0
          if case in ('alternatives','related_only') and arm=='after':row['passed'] &= bool(row['alternative_offers'])
          if row['signed']:
            payload=box.fixture_source['Fixture'].payload(data['checkout_jwt'])
            row.update(signed_sku=payload['item'],signed_price=payload['price'])
            row['promotion']=data.get('alternative_discount')
            row['passed'] &= (arm!='after' or bool(row['promotion']))
            row['passed'] &= payload['item']==bar and payload['price']==data['price'] and row['ledger']['sale']==1
          else:row['passed'] &= row['ledger']['sale']==0
          if case=='physical_proof':row['passed'] &= any(status=='unknown' for status in row['conditions'].values())
          if box.fx.sends:raise RuntimeError('unexpected fixture transfer')
        except Exception as error:row.update(passed=False,error_type=type(error).__name__,error=str(error))
        finally:box.close();os.chdir(op)
        results['cases'].append(row);save();print(json.dumps(row,ensure_ascii=False),flush=True)
    results['after_passed']=all(x['passed'] for x in results['cases'] if x['arm']=='after')
    results['actual_model_calls']=sum(x['model_calls'] for x in results['cases']);save()
    if not results['after_passed']:raise RuntimeError('candidate validation failed; preserve all attempts')
if __name__=='__main__':main()
