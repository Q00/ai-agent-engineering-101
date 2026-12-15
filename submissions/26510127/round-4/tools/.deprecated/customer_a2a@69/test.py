def test(run, kit):
    assert kit.testing
    result=run({'text':'없는상품'},kit)
    assert 'reply' in result
    result=run({'text':'구매'},kit)
    assert 'reply' in result
    if 'data' in result:
        p=result['data']['checkout_jwt']; assert p
