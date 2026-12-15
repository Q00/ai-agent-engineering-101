import json
import httpx
from logic import URL, ask


def test(run, kit):
    args = {'purpose': 'parse', 'json': True, 'messages': [{'role': 'user', 'content': '냉장고 문의'}]}
    def call(status, body=None, err=None):
        def handler(req):
            assert str(req.url) == URL and req.method == 'POST'
            payload = json.loads(req.content)
            assert payload['purpose'] == 'parse'
            assert payload['response_format'] == {'type': 'json_object'}
            if err:
                raise err('test', request=req)
            return httpx.Response(status, json=body)
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            return ask(args, client)
    assert call(200, {'choices': [{'message': {'content': '{"item":"냉장고"}'}}]}) == {'ok': True, 'answer': {'item': '냉장고'}}
    for status, error in [(400, 'bad_request'), (429, 'quota_exceeded'), (503, 'unavailable')]:
        assert call(status, {'secret': 'do not echo'}) == {'ok': False, 'error': error, 'status': status}
    assert call(0, err=httpx.ConnectError)['error'] == 'unreachable'
    assert call(0, err=httpx.ReadTimeout)['error'] == 'timeout'
    assert call(200, {'choices': []})['error'] == 'invalid_response'
    assert call(200, {'choices': [{'message': {'content': '[]'}}]})['error'] == 'invalid_response'
    assert run({'purpose': []}, kit)['error'] == 'invalid_arguments'
