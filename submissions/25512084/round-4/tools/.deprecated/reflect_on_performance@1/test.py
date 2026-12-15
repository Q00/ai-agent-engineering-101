import json

def test(run,kit):
    out=json.loads(run({},kit))
    assert isinstance(out,dict)
    assert 'recent_60m' in out and 'recent_120m' in out
    assert 'sales_evidence' in out and 'log_sale_evidence' in out
    assert isinstance(out['recent_60m'],dict)
