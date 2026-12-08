def test(run,kit):
    assert kit.testing
    result=run({'limit':2},kit)
    assert isinstance(result,dict)
    if result.get('ok'):
        assert len(result['buyer_posts'])<=2
