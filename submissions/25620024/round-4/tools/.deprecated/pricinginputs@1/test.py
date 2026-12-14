import sys


def test(run, kit):
    logic = sys.modules[run.__module__] if run.__module__ in sys.modules and hasattr(sys.modules[run.__module__], 'read_inputs') else None
    read_inputs = logic.read_inputs if logic else run.__globals__['read_inputs']
    files = {'policy.json': {'version': 3, 'price': {'mode': 'dynamic'}}, 'data/prices.json': {'skus': {'oat': {'A': {'min': 900, 'median': 950, 'n': 2}}}}}
    result = read_inputs(files.__getitem__)
    assert result['policy.json']['price']['mode'] == 'dynamic'
    assert result['data/prices.json']['sample'][1]['A']['min'] == 900
