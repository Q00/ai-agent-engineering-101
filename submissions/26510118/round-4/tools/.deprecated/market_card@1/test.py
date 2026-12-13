import json

import httpx
from logic import BASE, lookup


def test(run, kit):
    card = {'name': '도매 시장', 'description': ('재고\n"한글"' * 2000)}
    seen = []
    def handler(req):
        seen.append(str(req.url))
        return httpx.Response(200, json=card)
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        merged = ''
        offset = 0
        while offset is not None:
            out = lookup({'entity': 'wholesale', 'offset': offset}, c)
            assert out['ok'] and len(json.dumps(out, ensure_ascii=True)) < 5400
            merged += out['text']
            offset = out['next_offset']
        assert json.loads(merged) == card
        assert set(seen) == {BASE + '/entities/wholesale/.well-known/agent-card.json'}
        assert lookup({'entity': 'https://other.example'}, c)['error'] == 'invalid_arguments'
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(302, headers={'location': 'https://other.example/'}))) as c:
        assert lookup({'entity': 'bank'}, c)['status'] == 302
    assert run({'offset': True}, kit)['error'] == 'invalid_arguments'
