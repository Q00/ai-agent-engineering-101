"""A finite stock batch for checking the real sales flow, never automatic replenishment."""
from pathlib import Path
from strategy.reactive import read

BATCH_BLOCKS=('Validation batch: 매입 기록 확인 필요',
              'Validation batch: 시험 재고 확보 완료 · 자동 보충 중지 · 판매 결과 점검 대기',
              'Validation batch: no repeat SKU, even after a sale',
              'Validation batch: SKU lifetime quantity limit reached',
              'Validation batch: distinct SKU limit reached')


def status(root):
    root=Path(root)
    cfg=read(root/'agent.json',{}).get('purchase_validation',{})
    if not cfg.get('enabled'):return {'enabled':False}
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


def problem(root,sku=None):
    batch=status(root)
    if not batch['enabled']:return None
    if batch['status']!='acquiring':return 'Validation batch: '+batch['reason']
    if sku is not None:
        count=batch['acquired_by_sku'].get(sku,0)
        if count>=batch['max_units_per_sku']:return BATCH_BLOCKS[3]
        if not count and len(batch['acquired_skus'])>=batch['max_distinct_skus']:return BATCH_BLOCKS[4]
    return None


def eligible(batch,sku):
    """Derived batch metadata only; the execution gate rereads durable history."""
    if not batch.get('enabled'):return True
    if batch.get('status')!='acquiring':return False
    count=batch['acquired_by_sku'].get(sku,0)
    return count<batch['max_units_per_sku'] and (count>0 or len(batch['acquired_skus'])<batch['max_distinct_skus'])
