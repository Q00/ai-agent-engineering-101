import json,sqlite3,tempfile
from pathlib import Path
from logic import cycle,delivered_quotes

def test(run,kit):
    base=Path('state/_test')
    base.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as d:
        root=Path(d); now=70000
        (root/'lexicon.json').write_text(json.dumps({'aliases':{'alias':{'sku':'a','active':True}}}))
        (root/'catalog_index.json').write_text(json.dumps({'items':{'a':{'category':'c'}}}))
        with sqlite3.connect(root/'alias-visits.sqlite3') as db:
            db.execute('CREATE TABLE visits(task,expression,sku,at)')
            db.executemany('INSERT INTO visits VALUES(?,?,?,?)',[(str(i),'alias','a',now-10) for i in range(5)])
        with sqlite3.connect(root/'trades.sqlite3') as db:
            db.execute('CREATE TABLE events(id,ts,kind,category,ref)')
            db.execute('INSERT INTO events VALUES(?,?,?,?,?)',('ledger:1:unit',now-5,'sale','c','a'))
            db.execute('INSERT INTO events VALUES(?,?,?,?,?)',('stale-quote',now-8,'quote','c',json.dumps({'task':'0','unit':'unit','sku':'a'})))
        (root/'checkout-index.jsonl').write_text(json.dumps({'digest':'aa','unit':'unit','item':'a','grade':'B'})+'\n')
        audit=[{'ts':now-8,'task':'other','digests':['aa'],'result':'ok'},
               {'ts':now-7,'task':'other','digests':['aa'],'result':'ok'},
               {'ts':now-7,'task':'0','digests':['aa'],'result':'filtered'}]
        (root/'checkout-delivery-audit.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in audit))
        assert [r['task'] for r in delivered_quotes(root,now-30,now)]==['other']
        def update(args,r,t):
            row,=args['candidates']
            assert row['evidence']['category_sales']==row['evidence']['category_visits']==1
            return {'ok':True}
        facts={'ledger_synced':True}
        assert len(cycle(root,now,facts,update)['disable_candidates'])==1
        assert not cycle(root,now,{**facts,'events':[]},update)['disable_candidates']
        assert not cycle(root,now,{'ledger_synced':False},update)['disable_candidates']
    return True
