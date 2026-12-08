def test(run, kit):
    assert kit.testing
    result=run({'count':20},kit)
    assert isinstance(result,dict) and 'recent_products' in result
