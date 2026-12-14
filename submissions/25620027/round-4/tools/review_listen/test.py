from logic import scan,summarize,review_threshold
from pathlib import Path
import tempfile

def test(run,kit):
    t=1800000000
    egg='Gab7c8b3d'
    fish='G82c2dc86'
    catalog={egg:{'name':'계란 20구'},fish:{'name':'고등어'}}
    posts=[{'id':1,'role':'buyer','author':'A','ts':t-2,'text':'SUNGJINHO에는 계란이 품절입니다.'},
      {'id':2,'role':'buyer','author':'A','ts':t-1,'text':'SUNGJINHO에서는 계란이 없어요.'},
      {'id':3,'role':'buyer','author':'B','ts':t-1,'text':'SUNGJINHO에서 고등어 결제서를 못 받았어요.'},
      {'id':4,'role':'buyer','author':'C','ts':t-1,'text':'다른 가게 계란 품절. SUNGJINHO는 계란 있습니다.'}]
    rec=summarize(scan(posts,[],catalog,set(),t-3600,t))
    assert rec[egg]['unique_stockout_buyers']==1 and rec[egg]['stockout']==2
    assert rec[fish]['unique_stockout_buyers']==0 and rec[fish]['no_checkout']==1
    with tempfile.TemporaryDirectory(dir='state') as d:
        assert review_threshold(Path(d)) is None
