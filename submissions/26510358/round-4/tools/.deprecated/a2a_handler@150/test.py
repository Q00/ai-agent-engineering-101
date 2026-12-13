def test(run, kit):
    assert callable(run)
    assert run.__name__ == 'run'
    assert run({}, kit)['state'] == 'input_required'
    class BrokenKit:
        def __getattribute__(self, name):
            if name in ('market','token','sign_jwt'): raise AttributeError(name)
            return object.__getattribute__(self, name)
    result = run({'text':'계란 10구','task_id':'attribute','context_id':'attribute','claimed_from':'0x0'}, BrokenKit())
    assert isinstance(result, dict) and 'reply' in result
    class SafeKit:
        market = None
        def token(self, role): raise AttributeError('token')
        def sign_jwt(self, payload, role): return 'signed'
    result = run({'text':'계란 10구와 가자미','context_id':'mixed'}, SafeKit())
    assert isinstance(result.get('data',{}).get('missing'), list)
    assert run({'text':'','context_id':'empty'}, SafeKit())['state'] == 'input_required'
