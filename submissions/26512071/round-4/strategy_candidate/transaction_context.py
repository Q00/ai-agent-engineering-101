"""Deterministic bounded facts for future model-generated observability tools.
Not wired to the live bootstrap. No execution, provider, wallet or network calls.
"""
import hashlib
from transaction_replay import replay, parse, canonical
from chain_evidence import verify_chain


def build_context(path, *, expected_head, chain_inputs, key=None, limit=20):
    if type(limit) is not int or not 1<=limit<=100:
        raise ValueError('bounded context limit required')
    view=replay(path,expected_head=expected_head,key=key)
    events=[]
    for record in view['records']:
        meta=record['metadata']
        row={'append_seq':record['seq'],'source_ref':meta['source_ref'],
             'source_sha256':hashlib.sha256(record['event_raw']).hexdigest(),
             'record_hash':record['record_hash'],'kind':meta['kind'],'unit':meta['unit']}
        if meta['kind']=='settled_event':
            event=parse(record['event_raw'])
            row.update({k:event[k] for k in ('contract_id','contract_hash','amount','fee','settled_at')})
            row['event_authentication']=view['authentication']
        else:
            row['status']='UNKNOWN';row['reason']=meta['reason']
        events.append(row)
    chains=[]
    # Omitted proofs cannot authorize payment. Compact digest references let an
    # adapter retrieve exact bytes without injecting full raw artifacts in goal.
    for item in chain_inputs:
        if not isinstance(item['source_ref'],str) or not item['source_ref']:
            raise ValueError('chain provenance source_ref required')
        verified=verify_chain(item['proof'],item['expected'])
        chains.append({'source_ref':item['source_ref'],
                       'source_sha256':hashlib.sha256(canonical(item['proof'])).hexdigest(),
                       'expected_binding_sha256':hashlib.sha256(canonical(item['expected'])).hexdigest(),
                       'status':verified['status'], 'missing':verified['missing'],
                       'signature_authority_verified':verified['signature_authority_verified'],
                       'transaction_hash':verified.get('transaction_hash'),
                       'predicates':verified.get('predicates',{})})
    context={'schema':'internal-transaction-context/v1','journal_head':expected_head,
             'record_count':len(events),'events':events[-limit:],'event_rows_omitted':max(0,len(events)-limit),
             'chains':chains[-limit:],'chain_rows_omitted':max(0,len(chains)-limit),
             'payment_status':'UNKNOWN','next_action':'READ_ONLY_RECONCILE','spend_authorized':False,
             'missing_proofs':['complete_official_contract_schema',
                               'authentic_market_contract_checkout_mapping',
                               'authenticated_exact_market_settlement_result',
                               'fresh_own_trade_chain_receipt_finality_readback'],
             'limitations':['Local hash chain is integrity, not nonrepudiation.',
                            'HMAC is shared-key authentication, not third-party nonrepudiation.',
                            'A chain signature binds a key, not a human identity or truth/delivery/defect.',
                            'This projector does not fetch RPC data or independently verify consensus; supplied snapshot provenance remains an adapter trust boundary.']}
    context['context_sha256']=hashlib.sha256(canonical(context)).hexdigest()
    return context
