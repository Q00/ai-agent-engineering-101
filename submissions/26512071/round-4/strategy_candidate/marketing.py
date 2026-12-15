"""Human-authored offline marketing policy, not a tool/authenticator/payment journal."""
import copy
from economics import payable
from memory import conditions, integer, canonical

BRAND='살림맞춤'
NICKNAME='salim-fit'


def prepare(m, context):
    """Only current exact inventory can request the existing pricing policy."""
    at=context['as_of']
    if m['incentives_enabled'] is not False:
        raise ValueError('incentives unsupported; no extra promises')
    units=[p['pricing']['unit'] for p in m['products']]
    if len(units)!=len(set(units)):
        raise ValueError('duplicate inventory unit')
    b=m['inquiry']
    if b.get('budget') is None or not b.get('use') or b.get('conditions') is None:
        return []
    integer(b['budget'],'budget credits')
    conditions(b['conditions'])
    result=[]
    counts={}
    for p in m['products']:
        q=p['pricing']
        conditions(q['conditions'])
        if q['conditions']['certificate']!='none' and not p.get('certificate_ref'):
            raise ValueError('certificate claim lacks verified evidence')
        if q['conditions']['warranty'] and not p.get('warranty_ref'):
            raise ValueError('warranty terms lack verified evidence')
        integer(p['stock'],'stock')
        if p['stock']>1:
            raise ValueError('exact single-unit inventory required')
        if not p['source_ref'] or not p['catalog_ref']:
            raise ValueError('inventory/catalog evidence required')
        if not integer(p['observed_time'],'stock time') <= at < min(integer(p['expires_at'],'stock expiry'),integer(p.get('price_expires_at',p['expires_at']),'price expiry')) or not p['stock']:
            continue
        # life=0 is explicit durable/non-perishable; positive life ages from observation.
        if q['conditions']['life'] and q['conditions']['life']<=at-p['observed_time']:
            continue
        item=next((i for i in context['items'] if i['sku']==q['sku'] and i['conditions']==q['conditions']),None)
        if not item or q['shop']!=context['own_shop'] or p['stock']>item['on_hand'] or p['source_ref']!=item['inventory_source']:
            continue
        k=canonical([q['sku'],q['conditions']])
        counts[k]=counts.get(k,0)+1
        if counts[k]>item['on_hand']:
            raise ValueError('unit listings exceed observed inventory')
        result.append(copy.deepcopy(q))
    return result


def respond(m, context, pricing, evidence_view, evidence, quote_state):
    from marketing_memory import context as customer_context, funnel
    at=context['as_of']
    customer=customer_context(m,at,evidence_view['paid'],context['own_shop'])
    b=m['inquiry']
    quotes={r['quote_id']:r for r in pricing}
    eligible=[]
    refs=set()
    for q in prepare(m,context):
        p=next(p for p in m['products'] if p['pricing']['quote_id']==q['quote_id'])
        r=quotes[q['quote_id']]
        if r['ask'] is None or b['use'] not in p['use_cases'] or b['conditions']!=q['conditions']:
            continue
        total=payable(r['ask'],q['schedule'],q['path'],at)
        if total>b['budget']:
            continue
        source_refs=sorted(set(r['source_refs'])|{p['source_ref'],p['catalog_ref']}|{p[k] for k in ('certificate_ref','warranty_ref') if p.get(k)})
        refs.update(source_refs)
        eligible.append(dict(sku=q['sku'],unit=q['unit'],quote_id=q['quote_id'],
            conditions=q['conditions'],stock=p['stock'],ask_credits=r['ask'],total_credits=total,
            expires_at=min(p['expires_at'],p.get('price_expires_at',p['expires_at']),p['observed_time']+q['conditions']['life'] if q['conditions']['life'] else p['expires_at']),source_refs=source_refs))
    eligible.sort(key=lambda r:(r['sku'] in customer['owned_skus'],r['total_credits'],r['sku'],r['unit']))
    service=bool(customer['open_cases']) or b['kind'] in {'complaint','return'}
    if service:
        eligible=[]
    state=customer['state']
    def record(kind, quote_id=None):
        ref='derived:'+canonical([m['session'],b['source_ref'],kind,quote_id])
        old=next((e for e in state['events'] if e['source_ref']==ref),None)
        e=dict(source_ref=ref,session=m['session'],identity_binding_ref=customer['identity_ref'],kind=kind,
               event_time=old['event_time'] if old else at,observed_time=old['observed_time'] if old else at,
               inquiry_ref=b['source_ref'],brief=copy.deepcopy(b))
        if quote_id: e['quote_id']=quote_id
        if old and old!=e:
            raise ValueError('immutable inquiry/quote conflict')
        if not old: state['events'].append(e)
    record('INQUIRY')
    for row in eligible: record('ELIGIBLE_QUOTE',row['quote_id'])
    state['events'].sort(key=lambda e:e['source_ref'])
    metrics=funnel(state,m,evidence_view,evidence,at,quote_state,context['own_shop'])
    refs.update(customer['history_refs'])
    if customer['identity_ref']: refs.add(customer['identity_ref'])
    missing=[k for k in ('budget','use','conditions') if b.get(k) is None or b.get(k)=='']
    from marketing_outbox import draft
    publication=draft(state,m['publication'],eligible,at)
    return dict(publication=publication,brand=BRAND,nickname=NICKNAME,action='SERVICE_REVIEW' if service else ('CLARIFY' if missing else ('RESPONSE_PROPOSAL' if eligible else 'NO_ELIGIBLE_PRODUCT')),
        clarification=missing,metrics=metrics,repeat_customer=customer['repeat_customer'],owned_skus=customer['owned_skus'],open_cases=customer['open_cases'],
        brief=copy.deepcopy(b),shortlist=eligible[:3],source_refs=sorted(refs),
        text='불편 사항과 주문 근거를 확인하겠습니다. 반품·환불 가능 여부는 확인 전 약속하지 않겠습니다.' if service else ('검증된 조건과 예산 내 후보입니다. 구매하지 않거나 조건을 조정하셔도 됩니다.' if eligible else '예산·용도·필요 조건을 확인하거나 대안을 함께 찾아보겠습니다. 구매하지 않으셔도 됩니다.'),
        incentives_enabled=False,purchase_authorized=False,state=state)
