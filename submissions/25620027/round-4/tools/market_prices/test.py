def test(run,kit):
    import tempfile
    from pathlib import Path
    from logic import pricing,save
    parent=Path('state/_test'); parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        root=Path(tmp); now=30000
        save(root/'catalog_index.json',{'items':{'X':{'category':'문구','list_price':7}}})
        def event(seq,a,s,t): return dict(seq=seq,kind='settle',round=4,ts=t,data=dict(amount=a,sku='X',grade='A',shop=s,unit=str(seq)))
        rows=[event(1,50,'other',8399.9),event(2,2,'mine',8400),event(3,3,'other',29999.5)]
        def get(path):
            if path=='/api/ledger?after=0': return rows
            assert path=='/api/board?round=4'
            return {'players':[{'player':'me','student':True,'shop':{'name':'mine'},'credits':12},{'player':'peer','student':True,'shop':{'name':'other'},'total':99}], 'shops':[{'name':'other','credits':20}]}
        x=pricing(root,now,get,'me','mine',60)
        a=x['prices']['values']['X']['A']
        assert a==dict(median_credits=2.5,samples=2,from_ts=8400,to_ts=29999.5,source='/api/ledger')
        assert x['prices']['by_category']['문구']['A']==a
        r=x['ranking']; assert (r['status'],r['rank'],r['gap_to_first'])==('official',2,8)
        x=pricing(root,now,lambda p: rows if p.startswith('/api/ledger') else {},'me','mine',60)
        r=x['ranking']; assert (r['status'],r['rank'],r['gap_to_below'],r['rank_delta'])==('estimated',1,7,None)
        x=pricing(root,now,lambda p: None,'me','mine',60)
        assert not x['prices_updated'] and x['prices']['values']['X']['A']==a and x['ranking']['rank'] is None
        board=dict(ranks_only=True,shops=[dict(name='me',rank=2)],players=[])
        q=pricing(root,now,lambda p: rows if p.startswith('/api/ledger') else board,'me','mine',60)['ranking']
        assert q['rank']==2 and q['wallet_balance']==60 and q['gap_to_first'] is None
