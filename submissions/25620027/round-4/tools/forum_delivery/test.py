from logic import delivery,fit_preview
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

def test(run,kit):
    sent=[]
    def post(*args,**kwargs):
        sent.append(kwargs['json'])
        return SimpleNamespace(status_code=200,json=lambda:{'post':51},raise_for_status=lambda:None)
    base=Path('state/_test')
    base.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=base) as directory:
        path=Path(directory)/'s.json'
        state={'author':'SUNGJINHO'}
        state['stage']={'text':'old','thread':3,'attempt':30}
        assert delivery(SimpleNamespace(post=post),{},'new',None,[],state,path,50)['skipped']=='previous_publish_unconfirmed'
        evidence=[{'text':'old','thread':3,'author':'SUNGJINHO','ts':30,'id':5}]
        assert delivery(SimpleNamespace(post=post),{},'new',None,evidence,state,path,50)['post']==5
        assert not sent
        assert delivery(SimpleNamespace(post=post),{},'new',None,[],state,path,500)['post']==51
        assert sent==[{'text':'new'}]
        raw='계란20구 B 7,490원\nSKU Gab7c8b3d\n여러 품목'
        assert fit_preview(raw,2)==raw
        assert delivery(SimpleNamespace(post=post),{},raw,None,[],state,path,800)['post']==51
        assert sent[-1]['text'][:240].rstrip()=='계란20구 B 7,490원'
        assert sent[-1]['text'][240:]=='\nSKU Gab7c8b3d\n여러 품목'
