"""Stable JSON orchestrator. Human-authored proposals, never installed market tools."""
import copy
from memory import canonical, ingest, integer, view
from economics import ask
from procurement import plan, select

POLICY='offline-candidate/1'


def failure(reason):
    return dict(schema='strategy-response-v1',policy_version=POLICY,status='FAIL_CLOSED',
                purchase_authorized=False,side_effects=[],reason=reason)


def decide(request):
    try:
        if request['schema']!='strategy-request-v1':
            raise ValueError('unsupported request schema')
        state=copy.deepcopy(request['state'])
        if set(state)!={'schema','evidence','quotes'} or state['schema']!='strategy-state-v1' or not isinstance(state['quotes'],dict):
            raise ValueError('corrupt/missing state; explicit empty initialization required')
        evidence=ingest(state['evidence'],request['events'])
        c=copy.deepcopy(request['context'])
        at=integer(c['as_of'],'as_of')
        v=view(evidence,at)
        pricing=[]
        for qid,old in state['quotes'].items():
            if not isinstance(qid,str) or not isinstance(old,dict) or set(old)!={'binding','input','result','as_of'}:
                raise ValueError('corrupt quote state')
            integer(old['result']['ask'],'saved ask')
            integer(old['as_of'],'saved quote time')
            if old['as_of']>at:
                raise ValueError('quote history from future decision')
        marketing=request.get('marketing')
        supplied_prices=copy.deepcopy(request['pricing'])
        if marketing is not None:
            from marketing import prepare
            supplied_prices.extend(prepare(marketing,c))
        if len({p['quote_id'] for p in supplied_prices})!=len(supplied_prices):
            raise ValueError('duplicate pricing quote ID')
        for supplied in supplied_prices:
            p=copy.deepcopy(supplied)
            qid=p.pop('quote_id'); shop=p.pop('shop'); unit=p.pop('unit')
            if not all(isinstance(x,str) and x for x in (qid,shop,unit)):
                raise ValueError('exact quote/task/shop/unit binding required')
            binding=dict(shop=shop,unit=unit,sku=p['sku'],conditions=p['conditions'])
            old=state['quotes'].get(qid)
            if old and old['binding']!=binding:
                raise ValueError('quote ID binding conflict')
            comparables=[r for r in v['paid'] if at-c['window']<r['event_time']<=at]
            fingerprint=canonical(dict(parameters=p,as_of=at,comparables=comparables))
            if old and old['input']==fingerprint:
                result=old['result']
            else:
                result=ask(**p,as_of=at,prior_ask=old['result']['ask'] if old else None,comparables=comparables)
                if result['ask'] is not None:
                    state['quotes'][qid]=dict(binding=binding,input=fingerprint,result=result,as_of=at)
            pricing.append(dict(quote_id=qid,**result))
        selection=None
        rfq=request['rfq']
        if rfq is not None:
            selection=select(rfq['quotes'],rfq['need'],as_of=at,deadline=rfq['deadline'])
            # RFQ price is a one-unit payable quote, not a guessed lot allocation.
            if rfq['need']['quantity']!=1:
                raise ValueError('restock integration requires per-unit RFQ')
            for item in c['items']:
                if item['sku']==rfq['need']['sku'] and item['conditions']==rfq['need']['conditions'] and selection['action']=='SELECT_PROPOSAL':
                    q=selection['selected']
                    item.update(buy_price=q['price'],buy_schedule=q['schedule'],path=q['path'],
                                cost_source=q['source_ref'],cost_observed_time=q['observed_time'])
        restock=plan(v,c)
        if selection and selection['action']=='ABSTAIN':
            # An unsuccessful comparison cannot silently fall back to an old
            # RFQ price and issue a proposal to buy that same SKU.
            for row in restock['items']:
                if row['sku']==rfq['need']['sku']:
                    restock['proposal_spend']-=row['quantity']*row['unit_payable']
                    row.update(quantity=0,reason='RFQ gate: '+selection['reason'])
        state['evidence']=evidence
        refs=set(v['source_refs'])|set(restock['source_refs'])
        for row in pricing: refs.update(row['source_refs'])
        if selection: refs.update(selection['source_refs'])
        marketing_result={}
        if marketing is not None:
            from marketing import respond
            marketing_result['marketing']=respond(marketing,c,pricing,v,evidence,state['quotes'])
            refs.update(marketing_result['marketing']['source_refs'])
        return dict(**marketing_result,schema='strategy-response-v1',policy_version=POLICY,status='PROPOSAL_ONLY',
                    label='HUMAN-AUTHORED OFFLINE CANDIDATE; NOT MARKET EVIDENCE',
                    purchase_authorized=False,side_effects=[],as_of=at,window=restock['window'],
                    source_refs=sorted(refs),paid_n=len(v['paid']),inquiry_n=len(v['inquiries']),
                    unresolved_n=len(v['unresolved']),state=state,pricing=pricing,rfq=selection,restock=restock)
    except (ValueError,TypeError,KeyError,OverflowError) as exc:
        return failure(str(exc))
