from logic import select

def test(run,kit):
    now=2000000
    rows=[]
    for buyer in ('due','recent'):
        for h in (73,49,25):
            rows.append(dict(seq=len(rows)+1,timestamp=now-h*3600,buyer_id=buyer,sku='s',grade='c',amount=9000))
    rows.append(dict(seq=7,timestamp=now-60,buyer_id='recent',sku='s',grade='A',amount=10000))
    rows.append(dict(seq=8,timestamp=now-25*3600+60,buyer_id='due',sku='s',grade='C',amount=8500))
    items=[dict(sku='s',grade='C',price=8490)]
    result=select({'settlements':rows},items,now,5)
    assert result['candidate_count']==1 and result['candidates'][0]['buyer_id']=='due'
    assert result['candidates'][0]['purchase_sessions']==3
    assert select({'settlements':rows},[dict(sku='s',grade='C',price=9500)],now,5)['candidate_count']==0
    return True
