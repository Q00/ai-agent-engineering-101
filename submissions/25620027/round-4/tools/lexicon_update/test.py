import json, os, tempfile, time
from pathlib import Path

def test(run, kit):
    assert kit.testing
    base=Path('state/_test').resolve(); base.mkdir(parents=True,exist_ok=True)
    cwd=Path.cwd()
    with tempfile.TemporaryDirectory(dir=base) as d:
        try:
            os.chdir(d); p=Path('state'); p.mkdir()
            (p/'catalog_index.json').write_text(json.dumps({'items':{'a':{},'b':{}},'aliases':{'ball pen':'b'}}))
            row={'expression':'  ＰＥＮ  ','sku':'a','reason':'observed'}
            def call(*rows): return run({'op':'update','candidates':list(rows)},kit)
            assert call(row)=={'updated':1}
            path=p/'lexicon.json'; old=path.read_bytes()
            for bad in [dict(row,expression='ball pen'),dict(row,sku='b'),dict(row,expression='x'),dict(row,expression='x'*21),dict(row,sku='missing'),dict(row,price=1),dict(row,warranty=1)]:
                assert 'error' in call(dict(row,expression='valid first'),bad) and path.read_bytes()==old
            assert 'error' in call(*[dict(row,expression='word'+str(i)) for i in range(11)])
            now=time.time()-1
            visits=[{'task_id':str(i),'at':now,'sold':False} for i in range(5)]
            def disable(v): return call(dict(row,active=False,evidence={'visits':v,'category_visits':10,'category_sales':4}))
            assert 'error' in disable(visits[:4]) and path.read_bytes()==old
            assert disable(visits)=={'updated':1}
            state=json.loads(path.read_text()); assert not state['aliases']['pen']['active'] and len(state['history'])==2
        finally: os.chdir(cwd)
