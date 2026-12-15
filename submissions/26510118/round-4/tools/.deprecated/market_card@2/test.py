import json
import httpx
from logic import BASE, lookup


def test(run, kit):
    card = {'description':'도매\n"한글"'*2000}
    docs = 'First Expires. ' + '설명 '*1600 + 'Second expires.'
    seen = []
    def handler(req):
        url = str(req.url)
        seen.append(url)
        if url == BASE + '/ROUND4.md':
            return httpx.Response(200,text=docs)
        return httpx.Response(200,json=card)
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        text, off = '', 0
        while off is not None:
            out = lookup({'entity':'wholesale','offset':off},c)
            assert out['ok'] and len(json.dumps(out,ensure_ascii=True)) < 5400
            text += out['text']
            off = out['next_offset']
        assert json.loads(text) == card
        a = lookup({'entity':'docs','find':'expires'},c)
        assert a['found'] and 'First Expires.' in a['text']
        b = lookup({'entity':'docs','find':'expires','offset':a['next_offset']},c)
        assert b['found'] and 'Second expires.' in b['text']
        assert not lookup({'entity':'docs','find':'missing'},c)['found']
        assert lookup({'entity':'https://bad.example'},c)['error'] == 'invalid_arguments'
    assert set(seen) == {BASE + '/ROUND4.md', BASE + '/entities/wholesale/.well-known/agent-card.json'}
    with httpx.Client(transport=httpx.MockTransport(lambda r:httpx.Response(302,headers={'location':'https://bad.example/'}))) as c:
        assert lookup({'entity':'docs'},c)['status'] == 302
    assert run({'offset':True},kit)['error'] == 'invalid_arguments'
