"""Acquisition limits: legacy batches or owned SKU slots with profitable replenishment."""
import math
from pathlib import Path
import time
from strategy.reactive import read

BATCH_BLOCKS=('Validation batch: 매입 기록 확인 필요',
              'Validation batch: 시험 재고 확보 완료 · 자동 보충 중지 · 판매 결과 점검 대기',
              'Validation batch: no repeat SKU, even after a sale',
              'Validation batch: SKU lifetime quantity limit reached',
              'Validation batch: distinct SKU limit reached',
              'Validation batch: 보유 품목 상한 도달 · 판매 후 새 품목 매입 대기',
              'Validation batch: SKU at its held limit or latest profitable sale unverified')


def status(root, data=None, now=None):
    root=Path(root)
    cfg=read(root/'agent.json',{}).get('purchase_validation',{})
    if not cfg.get('enabled'):return {'enabled':False}
    if cfg.get('mode')=='held-skus':return held_status(root,cfg,data,time.time() if now is None else now)
    limit=cfg.get('max_total_acquired_units')
    distinct=cfg.get('max_distinct_skus',min(limit,8) if type(limit)==int else 0)
    depth=cfg.get('max_units_per_sku',1)
    result={'enabled':True,'status':'blocked','remaining_units':0,'max_total_acquired_units':limit,
            'max_distinct_skus':distinct,'max_units_per_sku':depth,
            'reason':'매입 기록 확인 필요', 'allowed_grades':['A','B']}
    purchases=read(root/'state/shop/purchases.json',None)
    if (type(limit)!=int or not 1<=limit<=16 or type(distinct)!=int or not 1<=distinct<=8
            or type(depth)!=int or not 1<=depth<=2 or limit>distinct*depth or not isinstance(purchases,dict)):return result
    acquired=0;counts={}
    for row in purchases.values():
        if (not isinstance(row,dict) or row.get('status')!='confirmed'
                or type(row.get('qty'))!=int or row['qty']<=0 or not isinstance(row.get('sku'),str)):
            return result
        acquired+=row['qty'];counts[row['sku']]=counts.get(row['sku'],0)+row['qty']
    remaining=max(0,limit-acquired)
    return dict(result,status='acquiring' if remaining else 'awaiting_sales_review',
        acquired_units=acquired,remaining_units=remaining,acquired_skus=sorted(counts),acquired_by_sku=counts,
        reason='소량 확보 후 판매 흐름 확인' if remaining else '시험 재고 확보 완료 · 자동 보충 중지 · 판매 결과 점검 대기')


def held_status(root,cfg,data,now):
    """Current owned SKU slots; retain purchase history and verify profitable rebuys."""
    limit=cfg.get('max_held_skus');depth=cfg.get('max_units_per_sku')
    result={'enabled':True,'mode':'held-skus','status':'blocked','remaining_units':0,
            'max_distinct_skus':limit,'max_held_skus':limit,'max_units_per_sku':depth,
            'max_total_acquired_units':None,'reason':'매입 기록 확인 필요','allowed_grades':['A','B']}
    try:
        if type(limit)!=int or not 1<=limit<=10 or type(depth)!=int or not 1<=depth<=2:return result
        purchases=read(root/'state/shop/purchases.json')
        if not isinstance(purchases,dict):return result
        counts={}
        for row in purchases.values():
            if (row['status']!='confirmed' or type(row['qty'])!=int or row['qty']<1
                    or not isinstance(row['sku'],str) or not row['sku']):return result
            counts[row['sku']]=counts.get(row['sku'],0)+row['qty']
        acquired=sum(counts.values())
        if data is None:
            from strategy.observations import adapt_saved
            data=adapt_saved(root,read(root/'state/shop/evidence.json'))
        proof=data.get('purchase_reconciliation',{}) if acquired else data.get('bootstrap',{})
        if (not 0<=now-data['observed_at']<=300 or proof.get('checked_at')!=data['observed_at']
                or (acquired and proof.get('acquired_units')!=acquired)
                or data.get('errors')!=[] or data['service']['unresolved']!=[]
                or data['money']['pending_outgoing_wei']!=0):return result
        units=data['units'];held={u['sku'] for u in units}
        held_by_sku={}
        for u in units:held_by_sku[u['sku']]=held_by_sku.get(u['sku'],0)+1
        if (not isinstance(units,list) or any(not isinstance(s,str) or not s for s in held)
                or any(s not in counts for s in held)
                or len({u['id'] for u in units})!=len(units)):return result
        slots=max(0,limit-len(units))  # Reserved and legacy duplicate units occupy physical slots.
        latest={}
        for sale in data.get('sales',[]):
            sku=sale.get('sku');stamp=sale.get('at')
            if (sku not in counts or sale.get('status')!='settled'
                    or proof.get('reservation_states',{}).get(sale.get('unit_id'))!='settled'
                    or type(stamp) not in (int,float) or not math.isfinite(stamp)
                    or not 0<=stamp<=now):continue
            # A newer loss/unknown cost must not inherit an older profitable sale.
            if sku not in latest or stamp>=latest[sku]['at']:latest[sku]=sale
        profitable=sorted(sku for sku,sale in latest.items()
            if sale.get('profit_basis')=='charged_storage'
            and type(sale.get('net_profit')) is int and sale['net_profit']>0)
        return dict(result,status='acquiring' if slots else 'waiting_for_sales',
            remaining_units=slots,held_skus=sorted(held),held_sku_count=len(held),held_units=len(units),
            held_by_sku=held_by_sku,
            acquired_units=acquired,acquired_skus=sorted(counts),acquired_by_sku=counts,
            profitable_rebuy_skus=profitable,
            reason='빈 자리에서 신규 품목 1개 또는 최근 흑자 판매 품목을 품목당 상한까지 1개씩 매입' if slots else BATCH_BLOCKS[5].split(': ',1)[1])
    except (KeyError,TypeError,ValueError,AttributeError,OSError):return result


def problem(root,sku=None,*,batch=None,now=None):
    batch=status(root,now=now) if batch is None else batch
    if not batch['enabled']:return None
    if batch['status']!='acquiring':return 'Validation batch: '+batch['reason']
    if sku is not None:
        if batch.get('mode')=='held-skus':
            return None if eligible(batch,sku) else BATCH_BLOCKS[6]
        count=batch['acquired_by_sku'].get(sku,0)
        if count>=batch['max_units_per_sku']:return BATCH_BLOCKS[3]
        if not count and len(batch['acquired_skus'])>=batch['max_distinct_skus']:return BATCH_BLOCKS[4]
    return None


def eligible(batch,sku):
    """Derived batch metadata only; the execution gate rereads durable history."""
    if not batch.get('enabled'):return True
    if batch.get('status')!='acquiring':return False
    count=batch['acquired_by_sku'].get(sku,0)
    if batch.get('mode')=='held-skus':
        # A never-bought SKU gets one unit. Depth beyond one, and any rebuy, needs the
        # latest verified sale of that SKU to be profitable.
        proven=sku in batch.get('profitable_rebuy_skus',[])
        owned=batch.get('held_by_sku',{}).get(sku,0)
        if type(owned)!=int or owned<0:return False
        return (batch['remaining_units']>0 and (count==0 or proven)
                and owned<(batch['max_units_per_sku'] if proven else 1))
    return count<batch['max_units_per_sku'] and (count>0 or len(batch['acquired_skus'])<batch['max_distinct_skus'])
