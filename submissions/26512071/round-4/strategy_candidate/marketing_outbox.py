"""Local outbox intent only. No external API/post capability or incentive text."""
import copy
import hashlib
import re
from memory import canonical, integer


def draft(state, request, shortlist, at):
    if request is None:
        return dict(action='NOT_REQUESTED')
    if set(request)!={'intent_ref','status','expires_at'} or request['status'] not in {'draft','queued'} or not isinstance(request['intent_ref'],str) or not request['intent_ref']:
        raise ValueError('only local draft/queued structured intents supported; no custom claims')
    expiry=integer(request['expires_at'],'post expiry')
    if expiry<=at or not shortlist:
        return dict(action='ABSTAIN',reason='expired or no eligible product')
    # Canonical SKU order avoids exposing private personalized ranking/history.
    rows=sorted(shortlist,key=lambda r:(r['sku'],r['unit']))
    product=copy.deepcopy(rows[0])
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',product['sku']):
        raise ValueError('unsupported public SKU label')
    expiry=min(expiry,product['expires_at'])
    public={k:product[k] for k in ('sku','conditions','ask_credits','total_credits','stock')}
    text='살림맞춤 | 예산·용도·확인된 조건을 함께 살펴봅니다. '+product['sku']+' 총 '+str(product['total_credits'])+' credits. 조건과 재고는 첨부 근거 및 유효시각 기준이며 구매는 선택입니다.'
    content=dict(text=text,terms=public)
    digest=hashlib.sha256(canonical(content).encode('utf-8')).hexdigest()
    for row in state['outbox']:
        if set(row)!={'intent_ref','status','created_at','expires_at','content','content_hash','source_refs'} or row['status'] not in {'draft','queued'}:
            raise ValueError('corrupt local outbox')
        if hashlib.sha256(canonical(row['content']).encode('utf-8')).hexdigest()!=row['content_hash']:
            raise ValueError('outbox content hash mismatch')
        integer(row['created_at'],'outbox created')
        if row['created_at']>at or integer(row['expires_at'],'outbox expiry')<=row['created_at']:
            raise ValueError('outbox chronology invalid')
        if row['intent_ref']==request['intent_ref']:
            if row['content_hash']!=digest or row['status']!=request['status']:
                raise ValueError('immutable outbox intent conflict')
            if row['expires_at']<=at:
                return dict(action='ABSTAIN',reason='expired intent; never posted')
            return dict(action=row['status'].upper(),entry=copy.deepcopy(row))
    if any(row['content_hash']==digest for row in state['outbox']):
        return dict(action='DEDUPED',reason='duplicate content; never posted')
    queued=[r for r in state['outbox'] if r['status']=='queued']
    if request['status']=='queued' and (any(at-r['created_at']<86400 for r in queued) or sum(at-r['created_at']<604800 for r in queued)>=3):
        return dict(action='ABSTAIN',reason='cadence limit')
    row=dict(intent_ref=request['intent_ref'],status=request['status'],created_at=at,expires_at=expiry,
             content=content,content_hash=digest,source_refs=product['source_refs'])
    state['outbox'].append(row)
    state['outbox'].sort(key=lambda r:r['intent_ref'])
    return dict(action=row['status'].upper(),entry=copy.deepcopy(row))
