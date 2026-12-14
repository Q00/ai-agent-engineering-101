def test(run,kit):
    import json,tempfile
    from logic import scoped_pending_cost as cost
    from pathlib import Path
    with tempfile.TemporaryDirectory(dir='state' if Path('state').is_dir() else None) as directory:
        path=Path(directory)
        row=path/'supply-payment.json'
        row.write_text(json.dumps({'sku':'Gab7c8b3d','total':9148}))
        assert cost(path,'Gab7c8b3d',10000)==9148
        assert cost(path,'G5c96ee78',10000) is None
        assert cost(path,'Gab7c8b3d',9147) is None
        assert run({},kit)['supported'].startswith('existing supply')


original_test = test


def test(run,kit):
    from pathlib import Path
    from tempfile import TemporaryDirectory
    import httpx
    from logic import transact

    original_test(run,kit)
    sku = 'Gab7c8b3d'
    marker = 'r4_egg_economic_requote_qty'

    def replay(*, end=1180, pending=False, supplied_marker=True, second=200, chosen_sku=sku):
        actions = []
        now = 1000
        with TemporaryDirectory(dir='state' if Path('state').is_dir() else None) as directory:
            root = Path(directory)
            if pending:
                (root/'supply-payment.json').write_text('{}')

            def pause(delay):
                nonlocal now
                now += delay

            def supply(quote, get, kit, scope, order, cap, clock, sleep):
                assert cap == 15000 and scope == root
                actions.append(order['qty'])
                if len(actions) == 1 or second == 422:
                    extensions = {marker:1} if supplied_marker else {}
                    return httpx.Response(422,json={'error':'floor_above_market',marker:1},extensions=extensions)
                return httpx.Response(second)

            rules = {'REQUOTE_WAIT':10.2,'retry_reason':lambda *args:None}
            result = transact({'supply':supply},None,None,kit,root,{'sku':chosen_sku,'qty':2},
                              15000,lambda:now,pause,end,rules,False,False,{},
                              lambda *_:None,root/'unused',None,root,1000)
        return result.status_code,actions

    assert replay() == (200,[2,1])
    assert replay(second=422) == (422,[2,1])
    assert replay(end=1040) == (422,[2])
    assert replay(pending=True) == (422,[2])
    assert replay(supplied_marker=False) == (422,[2])
    assert replay(chosen_sku='G82c2dc86') == (200,[2,1])
    assert replay(chosen_sku='G82c2dc86', pending=True) == (422,[2])
    assert replay(chosen_sku='G02f9f99c') == (200,[2,1])
    assert replay(chosen_sku='G045659e8') == (422,[2])
