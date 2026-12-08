from logic import transform, verify, ANCHOR

def test(run,kit):
    src='import re\n# BUYER_FEE_QUOTE_V1\ndef mock():\n'+ANCHOR+'        return None\n'
    out=transform(src)
    verify(out)
    assert transform(out)==out
    assert 'refuse or not _explicit_buy(q)' in out
    assert out.count(ANCHOR)==1
