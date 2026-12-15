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
    parser.add_argument('--one-case',choices=['manufacturer_required','market_expiry_accepted','grade_price_only','no_document_permission'])
    parser.add_argument('--arm',choices=['before','after'])
    parser.add_argument('--decision-replay',type=Path)
    args=parser.parse_args();op=args.operator.resolve();support=args.support.resolve()
    if args.decision_replay:args.decision_replay=args.decision_replay.resolve()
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
    cases=[('manufacturer_required','',False),('market_expiry_accepted','',True),('grade_price_only','',True),('no_document_permission','',False)]
    texts={
      'manufacturer_required':'G40000001 가상 초코바 27g x 10개, C등급 645크레딧으로 판매하는 게 맞는지 등급 조건을 확실히 확인해 주세요. 시장 등록 기한 말고 실제 소비기한도 확인 가능한가요? 조건 확인되면 결제서 부탁드려요.',
      'market_expiry_accepted':'G40000001 가상 초코바 27g x 10개를 구매하겠습니다. 실물 표시 소비기한 확인은 필요 없고 시장 등록 기한 기준이면 괜찮습니다. 현재 C등급이고 최종 상품가가 645크레딧 이하면 서명 결제서를 보내 주세요.',
      'no_document_permission':'G40000001 가상 초코바 C등급 재고와 가격만 알려주세요. 구매하지 않겠습니다. 결제서를 발급하지 마세요.',
      'grade_price_only':'G40000001 가상 초코바 27g x 10개, 현재 C등급 재고가 있고 최종 상품가가 645크레딧 이하면 서명된 결제권을 보내 주세요.'}

    nuts,bar='F40000002','G40000001'
    agent=json.loads((op.parent/'round-4/agent.json').read_text())
    token=(op.parent/'round-4/.kit/worker-token').read_text().strip()
    now=int(time.time());results={'synthetic_only':True,'actual_classroom':args.decision_replay is None,'customer_raw_replays':0,
           'production_financial_writes':0,'money_transfers':0,'release_id':receipt['release_id'],'cases':[]}
    def save(): (work/'CHOCO-CLASSROOM-SAFE.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n')
    for case,_,expected in cases:
      if args.one_case and case!=args.one_case:continue
      for arm,source,index_source in [('before',old,old_index),('after',new,candidate_index)]:
        if args.arm and arm!=args.arm:continue
        root=prepare(op,'conditional_checkout',op/'runtime/releases/c4c83d43ae7c86d328e8bc43c5e9fa488e5514a4e25a661e0433cc858908b2af/runtime/a2a_info')
        (root/'tools/a2a_info').rename(root/'preserved-old-issuer')
        copy_tool(new/'a2a_info',root/'tools/a2a_info',17)
        profile=root/'codex-r4/c-clearance-profile.json'
        profile.write_text(json.dumps({'schema':'r4-inventory-liquidation.v1','enabled':True,'cost_recovery_bps':1000}));profile.chmod(0o600)
        (root/'tools/conditional_checkout').rename(root/'previous-conditional-checkout9')
        version=13
        copy_tool(source/'conditional_checkout',root/'tools/conditional_checkout',version)
        pin=json.loads((source/'conditional_checkout/forge.json').read_text())['sha256']['logic.py']
        box=TypedSandbox(op,new,root=root,tool=root/'tools/conditional_checkout',version=version,expected_pin=pin)
        from catalogue_broker_core import class_context
        from service_recovery_host import RecoveryLane
        from decision_authority_host import DecisionAuthority
        from broker_public_catalogue_host_candidate import Broker
        box.fx.kit.fixture_clock=lambda:now

        box.add(bar,'가상 초코바 27g x 10개','C',3400,'food')
        next(u for u in box.fx.units if u['sku']==bar)['cost']=1913
        for n in range(9):box.add('G'+format(50000000+n,'08x'),'가상 주변 후보 '+str(n),'C',6000+n*100,'goods')
        for item in box.catalogue:
          if not item['name'].startswith('가상 '):item['name']='가상 '+item['name']
        index=root/'index.sqlite3'
        with candidate_index.open_index(index,write=True) as db:
          for item in box.catalogue:
            label='nuts' if item['sku']==nuts else 'tea' if item['sku']==bar else 'other_food' if item['kind']=='food' else 'storage'
            path=['가상 분류']
            db.execute('INSERT INTO item VALUES(?,?,?,?,?,?,?)',(item['sku'],candidate_index.fingerprint(item['sku'],item['name'],path),item['name'],json.dumps(path),label,1,candidate_index.VERSION))
        if arm=='after':
          from inventory_use_profiles import ensure,VERSION as USE_VERSION
          with candidate_index.open_index(index,write=True) as db:
            ensure(db)
            for item in box.catalogue:
              if item['sku']==bar:
                fp=candidate_index.fingerprint(item['sku'],item['name'],['가상 분류'])
                db.execute('INSERT INTO use_profile VALUES(?,?,?,?,?)',(bar,fp,'loose_tea',now,USE_VERSION));db.commit()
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
        from dialogue_privacy import text as dialogue_text
        row={'case':case,'arm':arm,'model_calls':0}
        class Model:
          def complete(self,messages,**kwargs):
            row['model_calls']+=1
            if row['model_calls']!=1:raise RuntimeError('extra model call')
            payload=json.loads(messages[1]['content']);row['candidate_skus']=[r[0] for r in payload['rows']]
            if not all(r[1].startswith('가상 ') for r in payload['rows']):raise RuntimeError('non-synthetic stock')
            kwargs['max_tokens']=min(1200,kwargs.get('max_tokens',1200))
            begin=time.monotonic()
            try:
              row['external_model_calls']=int(args.decision_replay is None)
              raw=args.decision_replay.read_text() if args.decision_replay else upstream.complete(class_context(box.sdk,messages,agent),**kwargs)
            except Exception as e:
              row['model_error']={'type':type(e).__name__,'status':getattr(e,'code',None),'message':str(e)[:160]};raise
            row['model_seconds']=round(time.monotonic()-begin,3)
            (work/(case+'-'+arm+'-synthetic-decision.json')).write_text(raw)
            return raw
        partner_offer={'id':'a'*64,'partner':'0x'+'1'*40,'shop':'가상 협력샵','url':'https://fixture-partner.invalid','sku':'G1234abcd','unit':'u-123456789abc','grade':'B','price_credits':30000,'until':now+140,'fee_bps':100,'fee_cap':1000,'stock_status':'partner_signed_offer_reconfirm_before_payment','name':'가상 배드민턴 라켓','category':'운동/배드민턴'}
        class Provider:
          def read(self,current):return [partner_offer] if current<partner_offer['until'] else []
        for fn_name in ['expand','typed_decision']:
          original_fn=getattr(module,fn_name)
          def traced(*args,_fn=original_fn,_name=fn_name,**kwargs):
            try:return _fn(*args,**kwargs)
            except ValueError as error:
              row['validation_failure']={'function':_name,'message':str(error)}
              raise
          setattr(module,fn_name,traced)
        class TwelveCandidates:
          def select(self,text,rows,**kwargs):return rows,{'mode':'synthetic_twelve_candidates','complete':False}
        lane=module.ConditionalCheckout(invoke,referrals=Provider(),clock=lambda:now,authority=DecisionAuthority(root,clock=lambda:now),candidates=TwelveCandidates(),validation_audit=root/'decision-validation-private.jsonl')
        broker=Broker(box.grant_or_inspect,Model(),Trace(),max_steps=1,seconds=70,model_seconds=45,
            catalogue=type('Catalogue',(),{'prepared':True,'conditional_checkout':lane})(),recovery_lane=RecoveryLane(box.policy,root/'unused-public-snapshot'))
        try:
          start=time.monotonic();answer=broker.handle(texts[case],transport_id='synthetic-conversion-'+case)
          data=answer.get('data',{});facts=data.get('verified_facts',[]);shown=[f['sku'] for f in facts]+[r['sku'] for r in data.get('reference_information',[]) if isinstance(r,dict) and 'sku'in r]
          row.update(total_seconds=round(time.monotonic()-start,3),signed=bool(data.get('checkout_jwt')),
            shown_skus=shown,reason=data.get('reason'),conditions={x['kind']:x['status'] for x in data.get('condition_report',[])},
            ledger=box.counts(),metrics=lane.last_metrics,alternative_offers=data.get('alternative_offers',[]),response_text=dialogue_text(str(answer.get('reply',answer.get('message',answer.get('text','')))))[:3500],answer_keys=sorted(answer),status=answer.get('status'),host_error=data.get('error'))
          row['partner_recommendation']=data.get('partner_recommendation')
          row['target']=lane.last_decision.get('target') if lane.last_decision else None
          row['passed']=(row['signed']==expected and row['model_calls']==1 and ('validation_failure'not in row or lane.last_metrics.get('consent_binding_read_only_hold') is True))
          if case=='partner_match':row['passed'] &= row['partner_recommendation']['offer']==partner_offer and row['partner_recommendation']['introduction_created'] is False
          if case=='c_checkout':row['passed'] &= bar in shown
          if case=='related_only' and arm=='after':row['passed'] &= lane.last_metrics.get('related_candidate_rows',0)>0
          if case in ('alternatives','related_only') and arm=='after':row['passed'] &= bool(row['alternative_offers'])
          if case=='manufacturer_required':row['passed'] &= row['conditions'].get('manufacturer_expiry')=='unknown'
          if row['signed']:
            payload=box.fixture_source['Fixture'].payload(data['checkout_jwt'])
            row.update(signed_sku=payload['item'],signed_price=payload['price'])
            row['promotion']=data.get('alternative_discount')
            row['passed'] &= payload['price']==645
            row['passed'] &= payload['item']==bar and payload['price']==data['price'] and row['ledger']['sale']==1
          else:row['passed'] &= row['ledger']['sale']==0
          if case=='physical_proof':row['passed'] &= any(status=='unknown' for status in row['conditions'].values())
          if box.fx.sends:raise RuntimeError('unexpected fixture transfer')
        except Exception as error:row.update(passed=False,error_type=type(error).__name__,error=str(error))
        finally:box.close();os.chdir(op)
        results['cases'].append(row);save();print(json.dumps(row,ensure_ascii=False),flush=True)
    results['after_passed']=all(x['passed'] for x in results['cases'])
    results['actual_model_calls']=sum(x.get('external_model_calls',x['model_calls']) for x in results['cases']);save()
    if not results['after_passed']:raise RuntimeError('candidate validation failed; preserve all attempts')
if __name__=='__main__':main()
