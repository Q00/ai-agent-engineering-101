import asyncio
import json
import time

import httpx
from logic import DEADLINES, LIMIT, URL, ask


def test(run, kit):
    args = {'purpose': 'parse', 'json': True, 'messages': [{'role': 'user', 'content': '냉장고 문의'}]}

    class Slow(httpx.AsyncByteStream):
        async def __aiter__(self):
            for i in range(50):
                await asyncio.sleep(.01)
                yield b' '

    def call(status, body=None, err=None, stream=None):
        async def handler(req):
            assert str(req.url) == URL and req.method == 'POST'
            payload = json.loads(req.content)
            assert payload['purpose'] == 'parse' and payload['response_format'] == {'type': 'json_object'}
            if err:
                raise err('test', request=req)
            if stream is not None:
                return httpx.Response(status, stream=stream)
            return httpx.Response(status, json=body)
        async def invoke():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                return await ask(args, client)
        return asyncio.run(invoke())

    assert call(200, {'choices': [{'message': {'content': '{"item":"냉장고"}'}}]}) == {'ok': True, 'answer': {'item': '냉장고'}}
    for status, error in [(400, 'bad_request'), (429, 'quota_exceeded'), (503, 'unavailable')]:
        assert call(status, {'secret': 'do not echo'}) == {'ok': False, 'error': error, 'status': status}
    assert call(0, err=httpx.ConnectError)['error'] == 'unreachable'
    assert call(0, err=httpx.ReadTimeout)['error'] == 'timeout'
    assert call(200, {'choices': []})['error'] == 'invalid_response'
    assert call(200, 'x' * LIMIT)['error'] == 'response_too_large'
    assert call(200, {'choices': [{'message': {'content': '[]'}}]})['error'] == 'invalid_response'
    assert DEADLINES['parse'] < 10
    previous = DEADLINES['parse']
    try:
        DEADLINES['parse'] = .05
        start = time.monotonic()
        assert call(200, stream=Slow())['error'] == 'timeout'
        assert time.monotonic() - start < .4
    finally:
        DEADLINES['parse'] = previous
    assert run({'purpose': []}, kit)['error'] == 'invalid_arguments'
