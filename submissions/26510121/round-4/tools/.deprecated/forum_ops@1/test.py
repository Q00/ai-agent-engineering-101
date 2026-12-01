def test(run,kit):
    class K:
        market='https://market.ourolabs.ai'
        def token(self,r): return 'test'
    assert run({'op':'post','text':''},K())['error']=='invalid_text'
    assert run({'op':'post','text':'x'*2001},K())['error']=='invalid_text'
    assert run({'op':'post','text':'x','refs':list(range(11))},K())['error']=='invalid_refs'
    assert run({'op':'read','limit':10},K()) is not None
