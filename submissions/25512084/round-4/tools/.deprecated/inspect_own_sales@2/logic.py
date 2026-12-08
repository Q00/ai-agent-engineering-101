import httpx, os, json, time
from collections import defaultdict

def run(args, kit):
    base=kit.market.rstrip('/')
    client=httpx.Client(timeout=20,headers={'authorization':'Bearer '+kit.token('shop')})
    entries=[]; seen=set(); after=0; pages=0; complete=True
    try:
        while pages<100:
            r=client.get(base+'/api/ledger',params={'after':after}); r.raise_for_status(); body=r.json()
            batch=body if isinstance(body,list) else body.get('entries',body.get('ledger',[])) if isinstance(body,dict) else []
            if not isinstance(batch,list) or not batch: break
            fresh=[]
            for e in batch:
                if isinstance(e,dict) and e.get('seq') is not None and e['seq'] not in seen:
                    seen.add(e['seq']); entries.append(e); fresh.append(e)
            nums=[e['seq'] for e in fresh if isinstance(e.get('seq'),int)]
            if not nums: break
            nxt=max(nums)
            if nxt<=after: break
            after=nxt; pages+=1
            if len(batch)<200: break
        else: complete=False
        def is_own(d):
            return d.get('shop') in (kit.shop_url,kit.name) or d.get('shop_url')==kit.shop_url
        own_entries=[(e,e.get('data') or {}) for e in entries if isinstance(e.get('data'),dict) and is_own(e['data'])]
        supply_cost={}; sales=[]; sealed_count=0; public_count=0
        for e,d0 in own_entries:
            d=dict(d0); kind=str(e.get('kind','')).lower()
            if 'supply' in kind:
                unit=d.get('unit'); uid=(unit.get('unit') or unit.get('id')) if isinstance(unit,dict) else unit
                cost=unit.get('cost') if isinstance(unit,dict) else d.get('cost')
                sku=d.get('sku') or d.get('item')
                if uid: supply_cost[uid]=(cost,sku)
                if d.get('unit_id'): supply_cost[d['unit_id']]=(d.get('cost'),sku)
            if 'settle' in kind or 'sale' in kind:
                if d.get('sealed'):
                    sr=client.get(base+'/api/ledger/sealed',params={'seq':e.get('seq')})
                    if sr.status_code==200:
                        sd=sr.json()
                        if isinstance(sd,list):
                            detail=next((x for x in sd if isinstance(x,dict)),None)
                        elif isinstance(sd,dict):
                            detail=sd.get('data',sd.get('held_back',sd))
                        else: detail=None
                        if isinstance(detail,dict):
                            nested=detail.get('data')
                            if isinstance(nested,dict): detail=nested
                            d.update(detail); sealed_count+=1
                        else: complete=False
                    else: complete=False
                else: public_count+=1
                sales.append((e,d))
        bysku=defaultdict(lambda:{'count':0,'revenue':0,'purchase_cost_known':0,'purchase_cost_units_known':0})
        revenue=0; fee_sum=0; fee_complete=True; cost_total=0; cost_units=0
        for e,d in sales:
            sku=d.get('sku') or d.get('item')
            if isinstance(sku,dict): sku=sku.get('sku')
            amount=d.get('amount',d.get('price'))
            if isinstance(amount,(int,float)):
                revenue+=amount
                if sku: bysku[str(sku)]['revenue']+=amount
            if sku: bysku[str(sku)]['count']+=1
            unit=d.get('unit')
            if isinstance(unit,dict): unit=unit.get('unit') or unit.get('id')
            cost=supply_cost.get(unit,(None,None))[0] if unit else None
            if cost is None and isinstance(d.get('cost'),(int,float)): cost=d.get('cost')
            if isinstance(cost,(int,float)):
                cost_total+=cost; cost_units+=1
                if sku:
                    bysku[str(sku)]['purchase_cost_known']+=cost
                    bysku[str(sku)]['purchase_cost_units_known']+=1
            found=[d[k] for k in ('shop_fee','market_fee','buyer_fee','network_fee','settlement_fee') if isinstance(d.get(k),(int,float))]
            if found: fee_sum+=sum(found)
            else: fee_complete=False
        ir=client.get(base+'/api/inventory'); ir.raise_for_status(); ib=ir.json()
        if isinstance(ib,dict) and isinstance(ib.get('body'),dict): ib=ib['body']
        summary={'timestamp':int(time.time()),'shop':kit.name,'shop_url':kit.shop_url,'total_sales':len(sales),'public_sales':public_count,'sealed_sales':sealed_count,'ledger_entries_scanned':len(entries),'ledger_scan_complete':complete,'revenue_credits':revenue,'settlement_fees_credits_known_sum':fee_sum if fee_complete else None,'settlement_fee_information_complete':fee_complete,'purchase_cost_credits_known_sum':cost_total,'purchase_cost_units_known':cost_units,'purchase_cost_units_missing':max(0,len(sales)-cost_units),'realized_profit_estimate_credits':revenue-fee_sum-cost_total if fee_complete and cost_units==len(sales) else None,'current_balance_credits':ib.get('balance') if isinstance(ib,dict) else None,'sales_by_sku':dict(bysku),'notes':['잔액은 현금 잔액이며 실현이익과 별도입니다.','매출은 확인 가능한 판매 금액의 합계입니다.','원가 또는 수수료 정보가 불완전하면 실현이익은 산출하지 않습니다.','현재 카드 URL 또는 상점명으로 식별 가능한 기록만 포함합니다.']}
        os.makedirs('logs',exist_ok=True)
        with open('logs/sales_summary.json','w',encoding='utf-8') as f: json.dump(summary,f,ensure_ascii=False,sort_keys=True)
        return summary
    finally: client.close()
