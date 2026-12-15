def test(run,kit):
    assert callable(run)
    assert 'forum_state.json' in run.__code__.co_consts
    assert '쌀다팜 시장가보다 싸게 햅쌀' in run.__code__.co_consts
