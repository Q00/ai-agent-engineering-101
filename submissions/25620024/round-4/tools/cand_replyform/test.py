def test(run, kit):
    g = run.__globals__
    guard = g['_guard_packs']
    e = ({'sku':'e','name':'한계란 계란 20구'}, {'unit':'1'})
    r = ({'sku':'r','name':'쌀 5kg'}, {'unit':'2'})
    def check(text, picks, row):
        c = {'t':text,'picks':picks}
        called = []
        guard(c, lambda ctx: called.extend(ctx['picks']), lambda: {'skus':{'e':row}})
        return called, c.get('_pack_notices')
    assert check('계란 한 팩에 10개 이하, 그리고 쌀도 주세요', [e,r], {'spec':'20구'})[0] == [r]
    assert check('계란 20구 이하', [e], {'spec':'20구'}) == ([e], [])
    assert '확인할 수 없어' in check('계란 20구 이하', [e], {'spec':'500g'})[1][0]
    assert check('계란 20구 미만', [e], {'spec':'20구'})[0] == []
    assert check('계란 10개 주세요', [e], {}) == ([e], None)
    assert g['_pack_count']({'name':'생수 2L×6병(1팩)'}) == 6
    assert set(g['JUDGE']) == {'metric','baseline','success','stop','verdict_at'}
