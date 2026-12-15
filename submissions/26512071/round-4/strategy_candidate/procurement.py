"""Bounded offline procurement proposals; no acquisition or authorization."""
from fractions import Fraction
from memory import integer, conditions
from economics import payable, net


def select(quotes, need, *, as_of, deadline):
    integer(as_of,'as_of'); integer(deadline,'deadline')
    if as_of >= deadline:
        return dict(action='ABSTAIN',reason='deadline reached',source_refs=[])
    conditions(need['conditions'])
    integer(need['quantity'],'quantity',1)
    candidates, rejected = [], []
    for q in quotes:
        for k in ('event_time','observed_time','received_at','expires_at','price','quantity'):
            integer(q[k],k)
        if q['observed_time']<q['event_time']:
            raise ValueError('quote observation precedes event')
        ref=q['source_ref']
        reason=None
        if any(q[k]!=need[k] for k in ('sku','conditions','quantity')):
            reason='incompatible conditions'
        elif not q['merchant_id'] or not q['shop']:
            reason='missing independent merchant binding'
        elif max(q['event_time'],q['observed_time'],q['received_at'])>as_of or q['received_at']>deadline or q['expires_at']<=as_of:
            reason='not available before decision/deadline or expired'
        if reason is None:
            try:
                total=payable(q['price'],q['schedule'],q['path'],as_of)
            except ValueError as exc:
                reason=str(exc)
        if reason:
            rejected.append(dict(source_ref=ref,reason=reason))
        else:
            candidates.append((total,q['merchant_id'],ref,q))
    # Multiple endpoints/aliases of one supplied registry owner are one merchant.
    # Registry authenticity is the adapter's job, not inferred from display names.
    per_merchant={}
    for row in sorted(candidates,key=lambda r:r[:3]):
        per_merchant.setdefault(row[1],row)
    refs=sorted(q['source_ref'] for q in quotes)
    n=len(per_merchant)
    common=dict(independent_n=n,source_refs=refs,rejected=sorted(rejected,key=lambda r:r['source_ref']))
    if not 2<=n<=3:
        return dict(action='ABSTAIN',reason='require bounded 2..3 independent compatible merchants',**common)
    winner=min(per_merchant.values(),key=lambda r:r[:3])
    return dict(action='SELECT_PROPOSAL',selected=winner[3],payable=winner[0],reason='minimum all-in payable, merchant/source lexical tie',**common)


def plan(view, c):
    at=integer(c['as_of'],'as_of')
    window=integer(c['window'],'window',1)
    coverage=integer(c['coverage'],'coverage')
    cutoff=integer(c['cutoff'],'cutoff')
    max_units=integer(c['max_units'],'max_units')
    exploration=integer(c['exploration_units'],'exploration_units')
    if exploration>1:
        raise ValueError('candidate exploration limited to one unit')
    for k in ('cash','other_commitments'):
        integer(c[k],k)
    if not c['cash_source'] or integer(c['cash_observed_time'],'cash time')>at:
        raise ValueError('missing/future cash evidence')
    reserve=sum(r['reserved_total'] for r in view['unresolved'] if r['role'] in {'buyer','procurement'})
    room=max(0,c['cash']-reserve-c['other_commitments'])
    initial_room=room
    candidates=[]
    for item in c['items']:
        sku=item['sku']; cond=item['conditions']
        for k in ('on_hand','remaining_life','additional_unit_cost','buy_price','sale_price'):
            integer(item[k],k)
        for source,time in [('inventory_source','inventory_observed_time'),('cost_source','cost_observed_time')]:
            if not item[source] or integer(item[time],time)>at:
                raise ValueError('missing/future procurement evidence')
        if item['price_scope']!='per_unit':
            raise ValueError('unsupported lot fee scope; require explicit per-unit quotation')
        paid=[r for r in view['paid'] if r['role']=='seller' and r['shop']==c['own_shop']
              and r['sku']==sku and r['conditions']==cond and at-window<r['event_time']<=at]
        incoming=[r for r in view['unresolved'] if r['role']=='procurement' and r['sku']==sku
                  and r['conditions']==cond and r['status']=='PAYMENT_PENDING' and r['genuinely_inflight']]
        horizon=min(coverage,item['remaining_life'],max(0,cutoff-at))
        fraction=Fraction(len(paid)*horizon,window)
        target=-(-fraction.numerator//fraction.denominator)
        if not paid and horizon>0:
            target=exploration
        wanted=max(0,target-item['on_hand']-len(incoming))
        cost=payable(item['buy_price'],item['buy_schedule'],item['path'],at)
        if cost<=0:
            raise ValueError('zero acquisition cost unsupported')
        contribution=net(item['sale_price'],item['sale_schedule'],item['path'],at)-cost-item['additional_unit_cost']
        refs={r['source_ref'] for r in paid+incoming}
        refs.update([item['inventory_source'],item['cost_source'],item['buy_schedule']['source_ref'],item['sale_schedule']['source_ref']])
        candidates.append(dict(sku=sku,n=len(paid),target=target,wanted=wanted,on_hand=item['on_hand'],
                               genuinely_inflight=len(incoming),horizon=horizon,unit_payable=cost,
                               contingent_unit_contribution=contribution,source_refs=sorted(refs)))
    results=[]
    remaining_units=max_units
    for row in sorted(candidates,key=lambda r:(-r['n'],r['sku'])):
        cap=min(remaining_units,room//row['unit_payable'])
        qty=min(row['wanted'],cap) if row['contingent_unit_contribution']>0 and row['horizon']>0 else 0
        room-=qty*row['unit_payable']; remaining_units-=qty
        reason='paid-rate target less held/inflight' if row['n'] else 'explicit no-evidence exploration assumption'
        if row['contingent_unit_contribution']<=0: reason='nonpositive contingent margin'
        elif row['horizon']==0: reason='shelf-life/cutoff closed'
        elif qty<row['wanted']: reason='cash/commitment or proposal-unit bound'
        results.append(dict(row,quantity=qty,reason=reason))
    return dict(action='RESTOCK_PROPOSAL',purchase_authorized=False,items=results,
                window=[max(0,at-window),at],cash_after_existing_commitments=initial_room,
                reserved_liability=reserve,proposal_spend=initial_room-room,
                source_refs=sorted(set(view['source_refs'])|{c['cash_source']}|
                                   {r for row in results for r in row['source_refs']}))
