def test(run,kit):
    import re
    g=run.__globals__
    src=g['P'].read_text(); out=g['transform'](src)
    assert g['transform'](out)==out
    condition='\n'.join(x[4:] for x in out.splitlines() if x.startswith(('    condition_q=','    conditional=')))
    for text,mem,want in [('안내해 주신 조건 그대로 구매하겠습니다',True,False),('그 조건으로 구매하겠습니다',True,False),('같은 조건으로 결제서 부탁합니다',True,False),('조건 그대로 구매하겠습니다',False,True),('그 조건으로, 기한이 20시간이면 구매하겠습니다',True,True),('가격이 맞는 조건이라면 주문할게요',True,True)]:
        e=dict(q=text,mem=mem,re=re,COND=re.compile('이면|라면|경우|조건|아니|말고'));exec(condition,e);assert e['conditional']==want,(text,e['conditional'])
    result=run({'mode':'dry_run'},kit);assert result['ok'] and not result['applied']
