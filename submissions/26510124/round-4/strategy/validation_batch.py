"""A finite stock batch for checking the real sales flow, never automatic replenishment."""
from pathlib import Path
from strategy.reactive import read

BATCH_BLOCKS=('Validation batch: 매입 기록 확인 필요',
              'Validation batch: 시험 재고 확보 완료 · 자동 보충 중지 · 판매 결과 점검 대기',
              'Validation batch: no repeat SKU, even after a sale')


def status(root):
    root=Path(root)
    cfg=read(root/'agent.json',{}).get('purchase_validation',{})
    if not cfg.get('enabled'):return {'enabled':False}
    limit=cfg.get('max_total_acquired_units')
    result={'enabled':True,'status':'blocked','remaining_units':0,'max_total_acquired_units':limit,
            'reason':'매입 기록 확인 필요', 'allowed_grades':['A','B']}
    purchases=read(root/'state/shop/purchases.json',None)
    if type(limit)!=int or not 1<=limit<=8 or not isinstance(purchases,dict):return result
    acquired=0;skus=[]
    for row in purchases.values():
        if (not isinstance(row,dict) or row.get('status')!='confirmed'
                or type(row.get('qty'))!=int or row['qty']<=0 or not isinstance(row.get('sku'),str)):
            return result
        acquired+=row['qty'];skus.append(row['sku'])
    remaining=max(0,limit-acquired)
    return dict(result,status='acquiring' if remaining else 'awaiting_sales_review',
        acquired_units=acquired,remaining_units=remaining,acquired_skus=sorted(set(skus)),
        reason='소량 확보 후 판매 흐름 확인' if remaining else '시험 재고 확보 완료 · 자동 보충 중지 · 판매 결과 점검 대기')


def problem(root,sku=None):
    batch=status(root)
    if not batch['enabled']:return None
    if batch['status']!='acquiring':return 'Validation batch: '+batch['reason']
    if sku in batch['acquired_skus']:return 'Validation batch: no repeat SKU, even after a sale'
    return None
