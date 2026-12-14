import json, sqlite3, tempfile
from pathlib import Path
from logic import process, checkout_key, record

def test(run,kit):
    key=checkout_key('55'*32)
    row={'kind':'settle','ts':110,'seq':10,'data':dict(shop='https://mine',sku='food',unit='u',amount=80,checkout_hash=key,order='o')}
    index={key:dict(sku='food',unit='u',price=80,cost=100,seconds=200,ts=100)}
    rows=[row,{**row,'data':dict(row['data'],shop='other')},
          {'kind':'expire','seq':11,'ts':111,'data':{'shop':'ours','cost':230}}]
    events,waste=process(rows,index,'ours','https://mine/')
    assert len(events)==1 and waste==230
    assert json.loads(events[0][7])=={'kind':'food_clearance','sku':'food','remaining_seconds':190,'cost':100,'price':80}
    base=Path('state/_test');base.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as d:
        root=Path(d)
        with sqlite3.connect(root/'trades.sqlite3') as db:
            db.execute('create table events(id text primary key,ts,kind,category,grade,price,units,reason,remark,ref)')
            item={'sku':'G0102056d','price':12500,'unit':'u-kim','grade':'C','category':'김치','ladder':3}
            unrelated={'sku':'G00000000','price':365,'unit':'u-junk'}
            args=(root,100,'task','test',0,'김치 (G0102056d) 단가 12500\n두부은 지금 재고가 없습니다.',[item,unrelated])
            assert record(*args)==2 and record(*args)==0
            assert db.execute('select kind,price from events order by kind').fetchall()==[('miss',None),('quote',12500)]
