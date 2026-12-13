import json

import httpx

URL = 'http://127.0.0.1:9100/v1/chat/completions'
TIMEOUTS = {'parse': 9, 'radar': 55, 'review': 170, 'strategy': 170, 'emergency': 170, 'buy_check': 110}


def failure(error, status=None):
    out = {'ok': False, 'error': error}
    if status is not None:
        out['status'] = status
    return out


def ask(args, client):
    purpose = args.get('purpose')
    messages = args.get('messages')
    want_json = args.get('json', False)
    if not isinstance(purpose, str) or purpose not in TIMEOUTS or type(want_json) is not bool:
        return failure('invalid_arguments')
    if not isinstance(messages, list) or not 1 <= len(messages) <= 8:
        return failure('invalid_messages')
    for m in messages:
        if not isinstance(m, dict) or set(m) != {'role', 'content'} or m['role'] not in ('system', 'user') or not isinstance(m['content'], str) or not m['content'].strip():
            return failure('invalid_messages')
    if sum(len(m['content']) for m in messages) > 16000:
        return failure('messages_too_long')
    payload = {'purpose': purpose, 'messages': messages}
    if want_json:
        payload['response_format'] = {'type': 'json_object'}
    try:
        r = client.post(URL, json=payload, timeout=TIMEOUTS[purpose])
    except httpx.TimeoutException:
        return failure('timeout')
    except httpx.RequestError:
        return failure('unreachable')
    if r.status_code != 200:
        return failure({400: 'bad_request', 429: 'quota_exceeded', 503: 'unavailable'}.get(r.status_code, 'http_error'), r.status_code)
    try:
        content = r.json()['choices'][0]['message']['content']
        if not isinstance(content, str) or not content.strip():
            return failure('invalid_response')
        if len(content) > 3200:
            return failure('answer_too_long')
        answer = json.loads(content) if want_json else content
        if want_json and not isinstance(answer, dict):
            return failure('invalid_response')
    except (ValueError, KeyError, TypeError, IndexError, RecursionError):
        return failure('invalid_response')
    return {'ok': True, 'answer': answer}


def run(args, kit):
    with httpx.Client(trust_env=False, follow_redirects=False) as client:
        return ask(args, client)
