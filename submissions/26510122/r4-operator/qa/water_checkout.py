"""Synthetic classroom decisions and isolated native signatures; no live orders."""
import argparse
from contextlib import closing
from copy import deepcopy
from hashlib import sha256
import importlib.util
from inspect import getfile
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch

def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--operator', type=Path, required=True)
    ap.add_argument('--support', type=Path, required=True)
    ap.add_argument('--replay', type=Path)
    args = ap.parse_args()
    op = args.operator.resolve()
    receipt = json.loads((op/'runtime/water-checkout-20261203/BUILD-RECEIPT.json').read_text())
    frozen = Path(receipt['runtime_path'])
    for folder,pin,field in [(frozen,receipt['runtime_manifest_sha256'],'file_sha256'),
                             (Path(receipt['front_path']),receipt['front_manifest_sha256'],'files')]:
        raw=(folder/'MANIFEST.json').read_bytes()
        require(sha256(raw).hexdigest()==pin,'frozen manifest')
        require(all(sha256((folder/name).read_bytes()).hexdigest()==digest
                    for name,digest in json.loads(raw)[field].items()),'frozen files')
    baseline = op/'runtime/releases/c9c72d58a5a18f7113fd0b978c4a985f577a7955b73d16df5e1c7906af1da365/runtime'
    sys.path[:0] = [str(args.support.resolve()), str(frozen), str(op/'kit')]
    from conditional_typed8_sandbox import FOOD, EXACT, TypedSandbox
    from forge_c_liquidation_fixture import prepare
    from forge_conditional_checkout8_fixture import copy_tool
    from qa_conditional_typed8_e2e import Trace
    food12 = 'F40000001'
    now = int(time.time())
    report = Path(tempfile.mkdtemp(prefix='water-checkout-qa-', dir=op/'runtime'))
    print('report', str(report), flush=True)
    cases = [
        ('twelve_checkout', f'{food12} 가상 생수 2L 12병을 주문하고 싶습니다. 현재 재고와 등급, 시장 등록 소비기한 날짜 및 최종 상품가를 알려주시고 조건 확인 후 이 상품 결제권을 발급해 주세요.', food12, True),
        ('six_checkout', f'{FOOD} 가상 생수 2L x 6병을 구매하겠습니다. 6병이라는 상품명 구성을 확인하고 시장 등록 기한 날짜와 최종 상품가를 표시한 서명 결제권을 주세요.', FOOD, True),
        ('six_no_checkout', f'{FOOD} 가상 생수 2L x 6병 상품명 구성과 시장 기한만 확인해 주세요. 지금은 구매하지 않으며 결제권도 발급하지 마세요.', FOOD, False),
        ('physical_proof_required', f'{FOOD} 가상 생수 2L x 6병 재고를 알려 주세요. 제조사 실물 라벨의 소비기한과 각 병 개별 포장 증빙까지 확인된 경우에만 결제권을 발급해 주세요.', FOOD, False),
    ]
    result = {'actual_classroom': args.replay is None, 'synthetic_only': True,
              'production_writes': 0, 'payment_transfers': 0,
              'release_id': receipt['release_id'], 'runtime_manifest_sha256':receipt['runtime_manifest_sha256'],
              'front_manifest_sha256':receipt['front_manifest_sha256'], 'cases': [], 'deadline_regression': []}
    def save():
        (report/'SUMMARY-SAFE.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    def run(case, text, sku, expected, *, old=False, recorded=None, delay=0):
        root = prepare(op,'conditional_checkout',frozen/'a2a_info')
        (root/'tools/conditional_checkout').rename(root/'previous-conditional-checkout9')
        copy_tool(frozen/'conditional_checkout',root/'tools/conditional_checkout',10)
        pin = json.loads((frozen/'conditional_checkout/forge.json').read_text())['sha256']['logic.py']
        with patch.object(time,'time',return_value=now):
            box = TypedSandbox(op,frozen,root=root,tool=root/'tools/conditional_checkout',version=10,expected_pin=pin)
            next(row for row in box.catalogue if row['sku']==FOOD)['name']='가상 생수 2L x 6병'
            box.add(food12,'가상 생수 2L x 12병','C',8000,'food')
            for i in range(121):
                box.add(f'G{0x50000000+i:08x}',f'가상 철제 보관함 {i+1}개','B',5000+i,'goods')
        from catalogue_broker_core import class_context
        from service_recovery_host import protected, RecoveryLane
        from decision_authority_host import DecisionAuthority
        from broker_public_catalogue_host_candidate import Broker
        for symbol,name in [(Broker,'broker_public_catalogue_host_candidate.py'),
                            (class_context,'catalogue_broker_core.py'),
                            (RecoveryLane,'service_recovery_host.py'),
                            (DecisionAuthority,'decision_authority_host.py')]:
            require(Path(getfile(symbol)).resolve()==frozen/name,'frozen import: '+name)
        clock = lambda: now
        box.fx.kit.fixture_clock = clock
        output={'case':case,'old_budget':old,'model_calls':0,'native_calls':[],'injected_model_seconds':delay}
        origin = baseline/'conditional_checkout_host.py' if old else frozen/'conditional_checkout_host.py'
        spec = importlib.util.spec_from_file_location('water_baseline' if old else 'water_candidate',origin)
        module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
        shifted=[0.0];real_monotonic=time.monotonic
        def monotonic():return real_monotonic()+shifted[0]
        agent=json.loads((op.parent/'round-4/agent.json').read_text())
        upstream=None
        if recorded is None:
            token=protected(op.parent/'round-4/.kit/worker-token',2048).decode().strip()
            upstream=box.sdk.Model(agent,'https://market.ourolabs.ai',{'tokens':{'shop':token}})
            require(upstream.base=='https://market.ourolabs.ai/llm/v1','classroom endpoint')
        class Model:
            def complete(self,messages,**kwargs):
                output['model_calls']+=1
                require(output['model_calls']==1,'one model only')
                prepared=json.loads(messages[1]['content'])
                require(prepared['inquiry']==text and len(prepared['rows'])==124,'synthetic full stock')
                require(all(row[1].startswith('가상 ') for row in prepared['rows']),'no real stock')
                output['input_bytes']=len(messages[1]['content'].encode())
                began=real_monotonic()
                # Production's OneDecisionModel enforces this same output cap.
                kwargs['max_tokens']=min(1200,kwargs.get('max_tokens',1200))
                raw=recorded if recorded is not None else upstream.complete(class_context(box.sdk,messages,agent),**kwargs)
                output['actual_model_seconds']=round(real_monotonic()-began,3)
                if delay:shifted[0]+=delay
                (report/(case+('-old' if old else '-new')+'-synthetic-decision.json')).write_text(raw)
                return raw
        def invoke(native_args,*,timeout):
            output['native_calls'].append(native_args['op'])
            return box.invoke(native_args,timeout=timeout)
        lane=module.ConditionalCheckout(invoke,clock=clock,authority=DecisionAuthority(root,clock=clock))
        trace=Trace()
        seller=Broker(box.grant_or_inspect,Model(),trace,max_steps=1,seconds=40 if old else 55,
                      model_seconds=30,catalogue=SimpleNamespace(prepared=True,conditional_checkout=lane),
                      recovery_lane=RecoveryLane(box.policy,root/'unused-public-snapshot'))
        try:
            begin=real_monotonic()
            with patch.object(time,'monotonic',monotonic),patch.object(module,'monotonic',monotonic):
                answer=seller.handle(text,transport_id='synthetic-water-'+case)
            d=answer.get('data',{});facts=d.get('verified_facts',[])
            output.update(actual_total_seconds=round(real_monotonic()-begin,3),
                          signed=bool(d.get('checkout_jwt')),
                          status=d.get('payment_request',{}).get('status'),reason=d.get('reason'),
                          conditions={r['kind']:r['status'] for r in d.get('condition_report',[])},
                          shown_skus=[f['sku'] for f in facts],metrics=lane.last_metrics,
                          reply_has_calendar_date='시장 등록 기한:' in answer.get('reply',''),ledger=box.counts())
            require(box.fx.sends==0,'no money transfers')
            if output['signed']:
                payload=box.fixture_source['Fixture'].payload(d['checkout_jwt'])
                require(payload['item']==sku and payload['price']==d['price'],'signed exact product and amount')
                output['signed_price']=payload['price']
                with closing(box.fx.open()) as db:
                    require(db.execute('select count(*) from sale').fetchone()[0]==1,'no duplicate sale')
            if expected:
                output['passed']=(output['signed'] and sku in output['shown_skus'] and output['reply_has_calendar_date'])
                if case=='six_checkout':output['passed'] &= output['conditions'].get('listing_count')=='verified'
            else:
                output['passed']=not output['signed'] and output['ledger']['sale']==0 and sku in output['shown_skus']
                if case=='physical_proof_required':
                    output['passed'] &= any(output['conditions'].get(k)=='unknown' for k in ['manufacturer_expiry','individual_wrap'])
            return output
        finally:box.close()
    try:
        for case,text,sku,expected in cases:
            recorded=(args.replay/(case+'-new-synthetic-decision.json')).read_text() if args.replay else None
            row=run(case,text,sku,expected,recorded=recorded)
            result['cases'].append(row);save();print(json.dumps(row,ensure_ascii=False),flush=True)
        case,text,sku,_=cases[1]
        require((report/(case+'-new-synthetic-decision.json')).exists(), 'six-bottle decision did not complete; preserve failed run')
        raw=(report/(case+'-new-synthetic-decision.json')).read_text()
        for old in [True,False]:
            row=run(case,text,sku,not old,old=old,recorded=raw,delay=28.435)
            if old:row['passed']=not row['signed'] and row['reason']=='model_hold' and row['ledger']['sale']==0
            result['deadline_regression'].append(row);save();print(json.dumps(row,ensure_ascii=False),flush=True)
        result['passed']=all(r['passed'] for r in result['cases']+result['deadline_regression'])
        result['external_model_calls']=0 if args.replay else len(cases)
        save()
        require(result['passed'],'water checkout validation failed')
    except BaseException as e:
        result.update(passed=False,error_type=type(e).__name__,error=str(e));save();raise
    return 0

if __name__=='__main__':raise SystemExit(main())
