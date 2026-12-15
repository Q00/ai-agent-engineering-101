def test(run,kit):
    f=run.__globals__["summary"]
    data={"items":[{"id":1,"text":"가"*380+"나"*2000}]}
    out=f(data,{"id":1})
    assert len(out)<600 and "inspect_mentions" in out and "나" not in out
    assert "나" in f(data,{"id":1,"offset":380})
    assert "0건" in f(data,{"id":2})
    return "bounded post with continuation"
