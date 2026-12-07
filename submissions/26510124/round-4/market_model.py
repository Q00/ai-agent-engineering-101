"""Market-only model adapter. Uses the live join token; never personal API keys or CLI.

The caller must be the actual kit loop, with its unmodified WORLD system prefix.
The desk selects the model. Its response ID, model and usage are recorded per call.
"""
import json
from pathlib import Path
import ssl
import threading
import time
import urllib.error
import urllib.request
import certifi

from claude_model import single_action
from local_support import ROOT, load_kit, run_id

WORLD = load_kit().WORLD
MARKET = 'https://market.ourolabs.ai'
TLS = ssl.create_default_context(cafile=certifi.where())


class DeskError(ValueError):
    pass


def desk_status():
    with urllib.request.urlopen(MARKET + '/llm/health', timeout=15, context=TLS) as response:
        data = json.load(response)
    if data.get('ok') is not True or not isinstance(data.get('model'), str) or not data['model']:
        raise ValueError('Market model desk is unavailable; existing services unchanged')
    return {'ok': True, 'model': data['model']}


class MarketModel:
    def __init__(self, agent, market=None, ctx=None, *, root=ROOT):
        if agent.get('llm', {}).get('base') != 'market':
            raise ValueError('Expected llm.base=market; no automatic provider fallback')
        if market != MARKET or ctx is None:
            raise ValueError('Market desk requires the live kit market context; offline chat is not supported')
        self.ctx, self.root = ctx, Path(root)
        self.model = 'market-selected'
        self.health = {'state': 'ok', 'failures': 0, 'reason': None, 'retry_after': 0}
        self.feedback = None

    def request(self, messages, max_tokens, timeout):
        # Rejoining replaces tokens in the same context. Never cache a token or write it to disk.
        token = self.ctx.get('tokens', {}).get('shop')
        if not isinstance(token, str) or not token:
            raise DeskError('missing_join_token')
        request = urllib.request.Request(MARKET + '/llm/v1/chat/completions',
            data=json.dumps({'model': 'market', 'messages': messages,
                             'max_tokens': min(4000, max(1, int(max_tokens)))}).encode(),
            headers={'authorization': 'Bearer ' + token, 'content-type': 'application/json',
                     'user-agent': 'agent-market-kit/5.1'})
        box = {}

        def call():
            try:
                with urllib.request.urlopen(request, timeout=min(60, timeout), context=TLS) as response:
                    raw = response.read(1_000_001)
                if len(raw) > 1_000_000:
                    raise DeskError('response_too_large')
                box['result'] = json.loads(raw)
            except urllib.error.HTTPError as error:
                # Do not echo HTTP bodies/headers, which can contain credentials or upstream details.
                box['error'] = DeskError('http_' + str(error.code))
            except TimeoutError:
                box['error'] = DeskError('timeout')
            except (OSError, ValueError) as error:
                box['error'] = error if isinstance(error, DeskError) else DeskError('transport_or_json_error')

        worker = threading.Thread(target=call, daemon=True)
        worker.start()
        worker.join(timeout)
        if worker.is_alive():
            raise DeskError('timeout')
        if 'error' in box:
            raise box['error']
        return box['result']

    def sleep(self):
        return json.dumps({'thought': '[harness] model desk failure cooldown; no model decision or market action',
                           'action': 'sleep', 'args': {'seconds': max(30, min(300, int(self.health['retry_after'] - time.time()) + 1)),
                                                     'why': self.health['reason']}})

    def complete_customer(self, messages, max_tokens=1200, timeout=30):
        return self.complete(messages, max_tokens=max_tokens, timeout=timeout, customer_turn=True)

    def complete(self, messages, max_tokens=4000, timeout=180, *, customer_turn=False):
        if (not messages or any(m.get('role') not in ('system', 'user', 'assistant')
                or not isinstance(m.get('content'), str) for m in messages)
                or messages[0]['role'] != 'system' or not messages[0]['content'].startswith(WORLD)):
            raise ValueError('Market desk only serves the kit loop with the original WORLD system text')
        # A request that was too large (413) says nothing about the desk: on 2026-12-02 the agent's oversized
        # repair prompt put every customer turn on the canned fallback for five minutes at a time.
        # 2026-12-07: 66 of 130 canned customer replies in 14 h were sent without asking the model at all, because
        # an earlier timeout/503/invalid answer (often the agent's own) had started a 30-300 s pause. A customer turn
        # is bounded and is the sale, so it asks anyway; only a rate limit, an auth error or a refusal still holds it.
        bypass = (customer_turn and time.time() < self.health['retry_after']
                  and self.health.get('reason') not in ('http_429', 'http_401', 'http_403', 'model_refusal'))
        if time.time() < self.health['retry_after'] and not bypass:
            return self.sleep()
        if self.feedback and not bypass:
            messages = [*messages, {'role': 'user', 'content': self.feedback}]
        logs = self.root / 'logs/model'
        logs.mkdir(parents=True, exist_ok=True)
        path = logs / (run_id('market') + '.json')
        record = {'at': time.time(), 'backend': 'market', 'status': 'started',
                  'purpose': 'customer' if customer_turn else 'agent', 'timeout_seconds': timeout}
        try:
            output = self.request(messages, max_tokens, timeout)
            record['response'] = output
            if not isinstance(output, dict) or not isinstance(output.get('model'), str) or not output['model']:
                raise DeskError('invalid_response')
            self.model = output['model']
            choices = output.get('choices')
            if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
                raise DeskError('invalid_response')
            choice = choices[0]
            message = choice.get('message')
            if not isinstance(message, dict):
                raise DeskError('invalid_response')
            if message.get('refusal') or choice.get('finish_reason') == 'content_filter':
                raise DeskError('model_refusal')
            if choice.get('finish_reason') != 'stop' or message.get('tool_calls') or message.get('function_call'):
                raise DeskError('incomplete_or_tool_response')
            content = message.get('content')
            if not isinstance(content, str):
                raise DeskError('invalid_decision')
            try:
                action = single_action(content)
            except ValueError:
                raise DeskError('invalid_decision') from None
            if not bypass:   # the agent's own cooldown stays until it ends
                self.health = {'state': 'ok', 'failures': 0, 'reason': None, 'retry_after': 0}
                self.feedback = None
            record['status'] = 'accepted'
            return json.dumps(action, ensure_ascii=False)
        except DeskError as error:
            reason = str(error)
            if bypass: raise ValueError('Market model ' + reason + '; see ' + str(path.relative_to(self.root))) from None
            count = self.health['failures'] + 1
            cooldown = count >= 3 or reason in ('model_refusal', 'http_401', 'http_403', 'http_429', 'http_503', 'timeout')
            # A bounded customer deadline is not a desk refusal/rate limit. Do
            # not retry this request; allow the NEXT customer after a short pause.
            # 2026-12-04: one desk hiccup used to close the whole 3-minute supply window (five windows lost in
            # 2.7 hours to a single 503 or timeout each, followed by a 300 s pause). The first two failures of
            # that kind now pause 60 s and 120 s; a rate limit, a refusal or a third failure still pauses 300 s.
            delay = (30 * count if customer_turn and reason == 'timeout' and count < 3 else
                     60 * count if reason in ('timeout', 'http_503') and count < 3 else 300)
            self.health = {'state': 'backoff' if cooldown else 'error', 'failures': count,
                           'reason': reason, 'retry_after': time.time() + delay if cooldown else 0}
            self.feedback = ('Previous response was refused; do not bypass it. Explain the limitation with write_note or sleep.'
                             if reason == 'model_refusal' else
                             'Adapter feedback: previous call failed or its response was invalid; no action executed. '
                             'Return exactly one complete thought/action/args JSON. For large tools, reduce code size '
                             'or forge smaller tools; never omit safety checks. Read the latest tool errors before retrying.')
            record.update(status='rejected', reason=reason)
            with (self.root / 'logs/model-health.jsonl').open('a') as log:
                log.write(json.dumps({'at': time.time(), 'model': self.model, **self.health,
                                      'purpose': record['purpose'], 'timeout_seconds': timeout,
                                      'log': str(path.relative_to(self.root))}) + '\n')
            if cooldown:
                return self.sleep()
            raise ValueError('Market model ' + reason + '; see ' + str(path.relative_to(self.root))) from None
        finally:
            path.write_text(json.dumps(record, ensure_ascii=False) + '\n')
