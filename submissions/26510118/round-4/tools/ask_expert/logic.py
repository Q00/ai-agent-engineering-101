import asyncio
import json

import httpx

URL = 'http://127.0.0.1:9100/v1/chat/completions'
LIMIT = 65536
DEADLINES = {'parse': 8, 'radar': 55, 'review': 170, 'strategy': 170, 'emergency': 170, 'buy_check': 110}
STATUS = {400: 'bad_request', 429: 'quota_exceeded', 503: 'unavailable'}


def fail(error, status=None):
    out = {'ok': False, 'error': error}
    if status is not None:
        out['status'] = status
    return out


async def receive(client, payload, deadline):
    async with client.stream('POST', URL, json=payload, headers={'Accept-Encoding': 'identity'}, timeout=deadline) as response:
        code = response.status_code
        if code != 200:
            return fail(STATUS.get(code, 'http_error'), code)
        if response.headers.get('content-encoding', 'identity').lower() != 'identity':
            return fail('unsupported_encoding')
        body = bytearray()
        async for chunk in response.aiter_bytes():
            if len(body) + len(chunk) > LIMIT:
                return fail('response_too_large')
            body.extend(chunk)
    try:
        content = json.loads(body)['choices'][0]['message']['content']
        if not isinstance(content, str) or not content.strip():
            return fail('invalid_response')
        if len(content) > 3200:
            return fail('answer_too_long')
        answer = json.loads(content) if 'response_format' in payload else content
        if 'response_format' in payload and not isinstance(answer, dict):
            return fail('invalid_response')
    except (ValueError, KeyError, TypeError, IndexError, RecursionError):
        return fail('invalid_response')
    return {'ok': True, 'answer': answer}


async def ask(args, client):
    purpose = args.get('purpose')
    messages = args.get('messages')
    want_json = args.get('json', False)
    if not isinstance(purpose, str) or purpose not in DEADLINES or type(want_json) is not bool:
        return fail('invalid_arguments')
    if not isinstance(messages, list) or not 1 <= len(messages) <= 8:
        return fail('invalid_messages')
    for m in messages:
        if not isinstance(m, dict) or set(m) != {'role', 'content'} or m['role'] not in ('system', 'user') or not isinstance(m['content'], str) or not m['content'].strip():
            return fail('invalid_messages')
    if sum(len(m['content']) for m in messages) > 16000:
        return fail('messages_too_long')
    payload = {'purpose': purpose, 'messages': messages}
    if want_json:
        payload['response_format'] = {'type': 'json_object'}
    deadline = DEADLINES[purpose]
    loop = asyncio.get_running_loop()
    end = loop.time() + deadline
    try:
        result = await asyncio.wait_for(receive(client, payload, deadline), timeout=deadline)
        return result if loop.time() < end else fail('timeout')
    except (asyncio.TimeoutError, httpx.TimeoutException):
        return fail('timeout')
    except httpx.RequestError:
        return fail('unreachable')
    except UnicodeError:
        return fail('invalid_messages')


async def main(args):
    async with httpx.AsyncClient(trust_env=False, follow_redirects=False) as client:
        return await ask(args, client)


def run(args, kit):
    return asyncio.run(main(args))
