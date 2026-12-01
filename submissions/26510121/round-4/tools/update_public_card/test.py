def test(run, kit):
    import json, sys
    from pathlib import Path
    from types import SimpleNamespace
    import shop.negotiation_bridge as bridge
    response = SimpleNamespace(raise_for_status=lambda:None, json=lambda:{'round': 4, 'units': [
        {'sku':'G123','name':'rice','unit':'a','grade':'B'}, {'sku':'G456','name':'kimchi','unit':'b','grade':'C'}]})
    sys.modules['httpx'] = SimpleNamespace(get=lambda *args, **kwargs:response)
    bridge.prepare_store = lambda:SimpleNamespace(reserved_units=lambda units:['b'])
    bridge.local_public_prices = lambda inventory,now:[]
    writes = []
    original = Path.write_text
    try:
        Path.write_text = lambda path, text, **kwargs:writes.append((path, text))
        card = run({}, SimpleNamespace(market='https://fixture.invalid', shop_url='https://fixture.invalid/shop',
                                       token=lambda role:'fixture'))
    finally:
        Path.write_text = original
    assert 'G123' in card['description'] and 'G456' not in card['description']
    assert writes[0][0] == Path('card.json') and json.loads(writes[0][1]) == card

    assert {row['id'] for row in card['skills']} == {'stock-quote','stock-checkout','order-support'}
