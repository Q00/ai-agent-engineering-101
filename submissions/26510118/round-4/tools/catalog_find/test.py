import httpx
from logic import URL, find, rows


def test(run, kit):
    a = {'sku':'a','name':'가정용 냉장고 298L','category':'생활가전','kind':'goods','list_price':400000}
    b = {**a, 'sku':'b', 'name':'가정용 냉장고 500L', 'list_price':940000}
    f = {**a, 'sku':'c', 'name':'식품', 'kind':'food', 'list_price':30000}
    def handler(req):
        assert req.method == 'GET' and str(req.url) == URL
        assert 'authorization' not in req.headers
        return httpx.Response(200, json={'items':[a,b,f]})
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        assert find({'q':'냉장고 298l','category':'생활가전','min_price':100000,'max_price':900000},c)['items'] == [a]
        out = find({'kind':'goods','limit':1},c)
        assert out['items'] == [a] and out['next_offset'] == 1
        assert find({'kind':'goods','offset':1},c)['items'] == [b]
        assert find({'q':'없는 물건'},c)['matched'] == 0
    mapping = {'catalog': {'a': {k:v for k,v in a.items() if k != 'sku'}}}
    assert rows(mapping) == [a]
    assert run({'min_price':True}, kit)['error'] == 'invalid_arguments'
