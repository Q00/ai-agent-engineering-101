"""Reference customer context/funnel; trusted adapter inputs, NOT authentication.
Never give this raw interface to customers as an identity-verification service.
"""
import copy
from memory import integer, canonical, key

KINDS={'INQUIRY','ELIGIBLE_QUOTE','AGREEMENT','PAID_SETTLED','COMPLAINT','RETURN','RESOLVED'}


def binding(m, at):
    refs={}
    for b in m['verified_bindings']:
        if not all(isinstance(b.get(k),str) and b[k] for k in ('source_ref','subject','session')):
            raise ValueError('invalid trusted identity mapping')
        if b['source_ref'] in refs:
            raise ValueError('duplicate trusted binding')
        if integer(b['observed_time'],'identity observation')<=at<integer(b['expires_at'],'identity expiry'):
            refs[b['source_ref']]=b
    identity=m['identity']
    current=refs.get(identity) if isinstance(identity,str) else None
    if current and current['session']!=m['session']:
        current=None
    return current,refs


def context(m, at, paid, own_shop):
    b,bindings=binding(m,at)
    owned=[r for r in paid if b and r['source_ref'] in b['purchase_refs'] and r['shop']==own_shop and r['role']=='seller']
    state=copy.deepcopy(m['state'])
    if set(state)!={'schema','events','outbox'} or state['schema']!='marketing-state-v1' or not isinstance(state['events'],list) or not isinstance(state['outbox'],list):
        raise ValueError('corrupt marketing state; never silently initialize')
    events={}
    for e in state['events']+m['events']:
        if e['kind'] not in KINDS or not isinstance(e['source_ref'],str) or not e['source_ref'] or not isinstance(e['session'],str) or not e['session']:
            raise ValueError('invalid marketing event')
        if integer(e['event_time'],'marketing event')>integer(e['observed_time'],'marketing observed'):
            raise ValueError('invalid marketing chronology')
        ref=e['source_ref']
        if ref in events and events[ref]!=e:
            raise ValueError('immutable marketing event conflict')
        events[ref]=copy.deepcopy(e)
    state['events']=sorted(events.values(),key=lambda e:e['source_ref'])
    cases={}
    for e in sorted(state['events'],key=lambda e:(e['event_time'],e['observed_time'],e['source_ref'])):
        if max(e['event_time'],e['observed_time'])>at:
            continue
        prior=bindings.get(e['identity_binding_ref'])
        same=(b and prior and prior['subject']==b['subject'] and prior['session']==e['session'])
        anonymous=e['identity_binding_ref'] is None and e['session']==m['session']
        if not (same or anonymous):
            continue
        if e['kind'] in {'COMPLAINT','RETURN','RESOLVED'}:
            case=e['case_ref']
            if not isinstance(case,str) or not case:
                raise ValueError('service case reference missing')
            cases[case]=e['kind']
    open_cases=sorted(k for k,v in cases.items() if v!='RESOLVED')
    return dict(state=state,owned_skus=sorted({r['sku'] for r in owned}),repeat_customer=bool(owned),
                open_cases=open_cases,identity_ref=b['source_ref'] if b else None,
                history_refs=sorted(r['source_ref'] for r in owned))


def funnel(state, m, evidence_view, evidence, at, quote_state, own_shop):
    """Exact trusted task→authority join; stage counts are observations, not rates."""
    refs={r['source_ref']:r for r in evidence if max(r['event_time'],r['observed_time'])<=at}
    paid={r['settlement_ref']:r for r in evidence_view['paid']}
    links={}; authorities={}
    for l in m.get('task_links',[]):
        if integer(l['observed_time'],'task mapping time')>at:
            continue
        a=refs.get(l['authority_ref'])
        if not l['source_ref'] or not l['task'] or not a or a['status'] not in {'AGREED','PAYMENT_PENDING','UNKNOWN'}:
            raise ValueError('invalid exact task/authority mapping')
        if a['shop']!=own_shop or a['role']!='seller':
            raise ValueError('not own seller funnel authority')
        task=l['task']; auth=key(a)
        if (task in links and links[task]!=l) or (auth in authorities and authorities[auth]!=task):
            raise ValueError('ambiguous task/authority mapping')
        links[task]=l; authorities[auth]=task
    counts={k:set() for k in ('INQUIRY','ELIGIBLE_QUOTE','AGREEMENT','PAID_SETTLED')}
    attribution={}; campaign_for={}
    for e in state['events']:
        if max(e['event_time'],e['observed_time'])>at or e['kind'] not in counts:
            continue
        kind=e['kind']
        if kind in {'INQUIRY','ELIGIBLE_QUOTE'}:
            token=(e['session'],e['inquiry_ref'])
            if kind=='ELIGIBLE_QUOTE' and (e['quote_id'] not in quote_state or quote_state[e['quote_id']]['result']['ask'] is None):
                raise ValueError('eligible quote missing pricing evidence')
        else:
            link=links.get(e['task']); row=refs.get(e['evidence_ref'])
            if not link or not row or key(row)!=key(refs[link['authority_ref']]):
                raise ValueError('unmatched task/order/checkout evidence')
            if max(row['event_time'],row['observed_time'],link['observed_time'])>e['observed_time']:
                raise ValueError('funnel observation predates exact evidence')
            if kind=='PAID_SETTLED':
                if row['status']!='SETTLED' or row['settlement_ref'] not in paid:
                    raise ValueError('unmatched paid evidence')
                token=row['settlement_ref']
                matches=[c for c in m['campaigns'] if c['source_ref'] and c['id']==e.get('campaign')
                         and c.get('task')==e['task'] and c.get('settlement_ref')==token
                         and integer(c['observed_time'],'campaign observed')<=e['observed_time']<integer(c['expires_at'],'campaign expiry')]
                campaign=e['campaign'] if len(matches)==1 else 'unknown'
                if token in campaign_for and campaign_for[token]!=campaign:
                    raise ValueError('conflicting attribution for one settlement')
                campaign_for[token]=campaign
            else:
                if row['status'] not in {'AGREED','PAYMENT_PENDING','UNKNOWN'}:
                    raise ValueError('agreement lacks authority evidence')
                token=key(row)
        counts[kind].add(canonical(token))
    for c in campaign_for.values(): attribution[c]=attribution.get(c,0)+1
    return dict(inquiry=len(counts['INQUIRY']),eligible_quote=len(counts['ELIGIBLE_QUOTE']),
                agreement=len(counts['AGREEMENT']),paid_settled=len(counts['PAID_SETTLED']),
                attribution=dict(sorted(attribution.items())),causal_lift=None)
