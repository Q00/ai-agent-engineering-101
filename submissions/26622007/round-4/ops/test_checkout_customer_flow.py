"""python -I ops/test_checkout_customer_flow.py (market venv): the production kit app (install(checkout=True), the real
agent_app, its CheckoutResponse middleware, over HTTP) answered and then read exactly as the market's customer tool
reads it (house/customer.py talk() 325-345 and buy() 347-357, Q00/agent-market 710ac4d).

11/27 sig-reject RCA: the customer only got the checkout as text, its model copied an ~850-character token into
buy(checkout_jwt=...), and any changed character gives "not signed by this shop's wallet". With the checkout also in
the data part, buy({agent}) pays the same bytes we signed. Every other reply carries a data marker without a token, so
the customer's last_data never keeps an old checkout (buy({agent}) after a plain reply must not pay)."""
import asyncio
import base64
import hashlib
import json
from datetime import datetime
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
KIT = HERE.parents[3] / 'scripts' / 'round4'
sys.path.insert(0, str(KIT if (KIT / 'agent_kit.py').exists() else Path.home() / 'ax-round4' / 'scripts' / 'round4'))
import agent_kit as ak                                      # noqa: E402
import checkout_delivery as cd                              # noqa: E402
import agent_kit_records as rec                             # noqa: E402
import maroo                                                # noqa: E402
import httpx                                                # noqa: E402
from eth_account import Account                             # noqa: E402
from eth_account.messages import encode_defunct             # noqa: E402

KEY = Account.from_key('0x' + '11' * 32)                    # a test key only
SHOP = KEY.address


def b64url(b):
    return base64.urlsafe_b64encode(b).rstrip(b'=').decode()


def canon(d):
    return json.dumps(d, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def sign(payload):                                          # scripts/round4/market_kit.py jwt_sign
    head = b64url(canon({'alg': 'EIP191', 'typ': 'JWT'})) + '.' + b64url(canon(payload))
    sig = Account.sign_message(encode_defunct(primitive=head.encode()), KEY.key).signature
    return head + '.' + b64url(bytes(sig))


# ---- the market's customer tool, house/customer.py (only the parts that read our answer) ----
def jwt_payload(token, address):                            # customer.py 92-100
    try:
        head, body, sig = token.split('.')
        pad = lambda s: s + '=' * (-len(s) % 4)            # noqa: E731
        if not maroo.verify_bytes(address, base64.urlsafe_b64decode(pad(sig)), f'{head}.{body}'.encode()):
            return None
        return json.loads(base64.urlsafe_b64decode(pad(body)))
    except (ValueError, TypeError, AttributeError):
        return None


class Customer:
    def __init__(self, client):
        self.c, self.tasks, self.paid = client, {}, []

    async def talk(self, agent, text, new_conversation=False, v03=False):   # customer.py 325-345
        msg = {'messageId': hashlib.md5(f'{text}{time.time()}'.encode()).hexdigest(), 'role': 'ROLE_USER',
               'parts': [{'text': text}], 'metadata': {'from': 'buyer'}}
        if not new_conversation and self.tasks.get(agent):
            msg['taskId'] = self.tasks[agent]
        r = await self.c.post('/', json={'jsonrpc': '2.0', 'id': 1, 'method': 'SendMessage', 'params': {'message': msg}},
                              headers={'A2A-Version': '1.0'}, timeout=60)
        res = r.json()
        self.raw = res
        if 'error' in res:
            self.tasks.pop(agent, None)
            return f"error {res['error']}"
        task = res.get('result', {}).get('task') or res.get('result', {})
        state = (task.get('status') or {}).get('state', '')
        self.tasks[agent] = task.get('id') if 'COMPLETED' not in state and 'REJECTED' not in state else None
        said = ' '.join(p.get('text', '') for p in ((task.get('status') or {}).get('message') or {}).get('parts', []))
        data = [p['data'] for a in task.get('artifacts') or [] for p in a.get('parts', []) if 'data' in p]
        out = {'agent_says': said[:2000], 'state': state}
        if data:
            out['data'] = data[:3]
            self.last_data = (agent, data)
        return out

    def buy(self, args):                                    # customer.py 347-357 (settle recorded, not paid)
        agent = str(args.get('agent', ''))
        jwt, receipt = args.get('checkout_jwt'), args.get('receipt')
        if not jwt and not receipt and getattr(self, 'last_data', (None,))[0] == agent:
            for x in self.last_data[1]:
                if isinstance(x, dict):
                    jwt = jwt or x.get('checkout_jwt')
                    receipt = receipt or (x if x.get('sig_seller') else x.get('receipt'))
        if jwt:
            co = jwt_payload(jwt, SHOP)
            if not co:
                return "that checkout is not signed by this shop's wallet; not paying"
            self.paid.append(jwt)
            return 'paid'
        return 'nothing to pay'


# ---- the shop: real kit + wrapper, a model that issues on 결제서 and otherwise just answers ----
ISSUED = []


def complete(self, messages, max_tokens=4000, timeout=180):
    ctx = messages[1]['content']
    if '"id": "m' not in ctx:
        return json.dumps({'thought': 'idle', 'action': 'sleep', 'args': {'seconds': 3600}})
    m = re.search(r'"id": "(m[0-9a-f]+)", "from": "(?:[^"\\]|\\.)*", "text": "((?:[^"\\]|\\.)*)"', ctx)
    mid, text = m.group(1), json.loads('"' + m.group(2) + '"')   # Event.view(): this message's own text
    done = sum(1 for m in messages if m['role'] == 'assistant')
    if '데이터' in text:                                     # the model writes pay-looking keys in its own data
        plan = [('reply', {'to': mid, 'text': '여기 정보예요.',
                           'data': {'checkout_jwt': 'eyJhbGciOi.eyJmYWtl.c2ln', 'receipt': {'sig_seller': 'x'},
                                    'sig_seller': 'y', 'note': '상품 정보'}})]
    elif '등급검증시험' in text:
        plan = [('private_checkout', {'op': 'create', 'unit': 'u-c654df1133b3', 'reply_to': mid}),
                ('reply', {'to': mid, 'text': '등급 확인 중이에요.', 'state': 'input_required'})]
        if done == 1:
            SEEN['validation_obs'] = messages[-1]['content']
    elif '미결제열린주문시험' in text:
        obs = messages[-1]['content'] if done else ''
        if done == 0:
            plan = [('private_checkout', {'op': 'status', 'reply_to': mid})]
        elif done == 1:
            SEEN['status'] = obs
            if 'payment_status_note' in obs:
                plan = [None, ('private_checkout', {'op': 'create', 'resend': True, 'reply_to': mid})]
            else:
                plan = [None, ('reply', {'to': mid, 'text': '결제 요청이 접수되어 확인 중이에요.', 'state': 'input_required'})]
        else:
            reused = '"reused": true' in obs
            text = ('결제 내역은 아직 확인되지 않았어요. 같은 결제서를 다시 보내 드려요.' if reused
                    else '결제 내역은 아직 확인되지 않았어요. 이전 결제서를 다시 보내지 못했어요.')
            plan = [None, None, ('reply', {'to': mid, 'text': text, 'state': 'input_required'})]
    elif '재발급시험' in text:                               # resend-1202: create {resend: true}, no unit (12/2 x4)
        plan = [('private_checkout', {'op': 'create', 'resend': True, 'reply_to': mid}),
                ('reply', {'to': mid, 'text': '결제서 다시 보내 드려요.', 'state': 'input_required'})]
        if done == 1:
            SEEN['obs'] = messages[-1]['content']
    elif '첫답' in text:                                     # 11/28 Top2: looks the stock up, offers, and issues only if sent back
        last = messages[-1]['content'] if done else ''
        said = ' '.join(m['content'] for m in messages if m['role'] == 'assistant')
        offer = ('찾으신 소량은 없지만 가장 가까운 배추김치 2kg B등급 8,534크레딧이 있어요. 원하시면 말씀해 주세요.' if '대체' in text
                 else '배추김치 2kg B등급 8,534크레딧 1개 있어요. 재고명에 브랜드가 없어 종가 제품인지는 확인할 수 없는데, '
                      '이 상품으로 괜찮으시면 말씀해 주세요.' if '확인남음' in text
                 else '배추김치 2kg B등급 8,534크레딧, C등급 6,100크레딧이 있어요. 어느 쪽을 원하시면 말씀해 주세요. '
                      '선택하시면 결제서를 발급해 드릴게요.' if '선택남음' in text
                 else '배추김치 2kg B등급 8,534크레딧 1개 있어요. 결제서를 발급해 드릴까요?')
        if done == 0:
            step = ('check_item_inventory', {})
        elif 'error: not sent' in last and '"private_checkout"' not in said:
            step = ('private_checkout', {'op': 'create', 'unit': 'u-c654df1133b3', 'reply_to': mid})
        elif '"private_checkout"' in said and '"reply"' not in said.split('"private_checkout"')[-1]:
            step = ('reply', {'to': mid, 'text': '배추김치 2kg B 결제서예요.', 'state': 'input_required'})
        elif done == 1 or 'error: not sent' in last:
            step = ('reply', {'to': mid, 'text': offer, 'state': 'input_required'})
        else:
            step = ('sleep', {'seconds': 600})
        return json.dumps({'thought': step[0], 'action': step[0], 'args': step[1]})
    elif '발급후잠' in text:                                  # 11/30 181fcab7-2: issues, then sleeps without the reply
        said = ' '.join(m['content'] for m in messages if m['role'] == 'assistant')
        last = messages[-1]['content'] if done else ''
        if '"private_checkout"' not in said:
            step = ('private_checkout', {'op': 'create', 'unit': 'u-c654df1133b3', 'reply_to': mid})
        elif 'not slept' in last and '늘잠' not in text:
            step = ('reply', {'to': mid, 'text': '배추김치 2kg B 결제서예요.', 'state': 'input_required'})
        else:
            step = ('sleep', {'seconds': 30})
        return json.dumps({'thought': step[0], 'action': step[0], 'args': step[1]})
    elif '품절대체시험' in text:                             # 12/02 66ba8fc5 02:32:42: sold out, then a priced alternative
        plan = [('restock_shoutout', {'op': 'want', 'customer': 'buyer', 'sku': 'G9', 'name': '소량 빵'}),
                ('reply', {'to': mid, 'text': '찾으시는 소량 빵은 지금 없습니다. 대체품 단팥빵 90g 6개입(B등급·7,573크레딧·'
                                              '12/03 06:20 KST까지)은 어떠세요?', 'state': 'input_required'})]
    elif '품절시험' in text:                                 # 12/02 (4): looks it up, none left, records it, no checkout
        plan = [('check_item_inventory', {'sku': 'G9'}),
                ('restock_shoutout', {'op': 'want', 'customer': 'buyer', 'sku': 'G9', 'name': '강아지 간식'}),
                ('reply', {'to': mid, 'text': '찾으시는 강아지 간식은 지금 없어요.', 'state': 'input_required'})]
    elif '첫거절시험' in text:                               # 12/02 (3): a first no re-offered, no checkout
        plan = [('restock_shoutout', {'op': 'declined', 'customer': 'buyer', 'sku': 'G1', 'n': 1}),
                ('reply', {'to': mid, 'text': '알겠습니다. 한 팩당 1,522크레딧꼴입니다.', 'state': 'input_required'})]
    elif '마감거절시험' in text:                             # 12/02 01:06:40 강순옥: the close's line in a refused reply
        import survey_trigger as st
        plan = [('restock_shoutout', {'op': 'declined', 'customer': 'buyer', 'sku': 'G1', 'n': 2}),
                ('reply', {'to': mid, 'text': '알겠습니다. 한 팩당 1,522크레딧꼴입니다.', 'state': 'input_required'}),
                ('reply', {'to': mid, 'text': '알겠습니다. 무리해서 권하지 않을게요. ' + st.SURVEY_Q})]
        if done == 3:
            SEEN['after_refused'] = messages[-1]['content']
    elif '결제후혼자시험' in text:                          # review survey3 r2 I-A: the model adds a line itself on
        import survey_trigger as st                         # the reply right after a checkout: the kit's own (1) still goes
        plan = [('reply', {'to': mid, 'text': '네, 천천히 보세요. ' + st.SURVEY_Q})]
    elif '혼자설문시험' in text:                            # review survey3 I1: no tool line, the model adds one itself
        import survey_trigger as st
        plan = [('reply', {'to': mid, 'text': '안녕하세요, 두부 있어요. ' + st.SURVEY_Q})]
    elif '마감이중시험' in text:                            # review survey3 M1: say and survey_ask both pasted
        import survey_trigger as st
        plan = [('restock_shoutout', {'op': 'declined', 'customer': 'buyer', 'sku': 'G1', 'n': 2}),
                ('reply', {'to': mid, 'text': '알겠습니다. ' + st.SURVEY_Q + ' ' + st.SURVEY_Q})]
    elif '마감시험' in text:                                 # the close's line in a reply that goes: recorded after it
        import survey_trigger as st
        plan = [('restock_shoutout', {'op': 'declined', 'customer': 'buyer', 'sku': 'G1', 'n': 2}),
                ('reply', {'to': mid, 'text': '알겠습니다. 무리해서 권하지 않을게요. ' + st.SURVEY_Q})]
    elif '재검색시험' in text:                               # review r1 C1: a zero search, then found: in stock, no survey
        plan = [('check_item_inventory', {'sku': 'G9'}), ('check_item_inventory', {'sku': 'G1'}),
                ('reply', {'to': mid, 'text': '배추김치 2kg B등급 8,534크레딧 있어요. 결제서 드릴까요?',
                           'state': 'input_required'})]
    elif '안사시험' in text:                                 # 1202 survey-refuse (b), 7f9c71e0 20:07:27: a no, then create
        plan = [('private_checkout', {'op': 'create', 'unit': 'u-c654df1133b3', 'reply_to': mid}),
                ('reply', {'to': mid, 'text': '알겠습니다. 오늘은 결제서를 보내지 않을게요.', 'state': 'input_required'})]
        if done == 1:
            SEEN['declined'] = messages[-1]['content']
    elif '결제서' in text:
        unit = (re.findall(r'u-[0-9a-f]{12}', text) or ['u-c654df1133b3'])[0]
        plan = [('private_checkout', {'op': 'create', 'unit': unit, 'reply_to': mid}),
                ('reply', {'to': mid, 'text': '배추김치 2kg B등급 결제서예요.' if unit == 'u-abcdefabcdef'
                           else '배추김치 2kg B 결제서예요.', 'state': 'input_required'})]
    else:
        plan = [('reply', {'to': mid, 'text': '네, 또 필요하시면 말씀해 주세요.'})]
    if done < len(plan):
        name, args = plan[done]
        return json.dumps({'thought': name, 'action': name, 'args': args})
    return json.dumps({'thought': 'done', 'action': 'sleep', 'args': {'seconds': 600}})


class Tools(ak.Toolbox):
    def __init__(self, root):
        self.root, self.dir, self.stats = root, root / 'tools', {}
        self.dir.mkdir()
        self.tools = {'private_checkout': {'perm': {'wallet': ['sign_jwt']}}, 'check_item_inventory': {'perm': {}},
                      'restock_shoutout': {'perm': {}}}
        self.ctx = {'tokens': {}, 'addresses': {'shop': SHOP}, 'name': 'nocha12'}
        self.lock = threading.Lock()

    def listing(self):
        return '\n'.join('- ' + n for n in self.tools)

    def run(self, name, mode, args=None, d=None):
        if name == 'check_item_inventory' and (args or {}).get('sku') == 'G9':   # 12/02 (4): none left
            return {'ok': True, 'result': {'ok': True, 'sku': 'G9', 'count': 0, 'items': []}}
        if name == 'check_item_inventory':
            return {'ok': True, 'result': {'ok': True, 'units': 1, 'skus': [{'sku': 'G1', 'name': '배추김치2kg', 'count': 1,
                                                                             'grades': {'B': {'n': 1, 'floor': 8000, 'price': 8534}}}]}}
        if name == 'restock_shoutout' and (args or {}).get('op') == 'declined':   # 12/02 (3) a re-offer, then the close
            import survey_trigger as st
            if args.get('n') == 1:
                return {'ok': True, 'result': {'ok': True, 'persuade': True, 'say_hint': '한 팩당 1,522크레딧꼴이에요.'}}
            return {'ok': True, 'result': {'ok': True, 'persuade': False, 'close': True, 'say': '알겠습니다. ' + st.SURVEY_Q,
                                           'survey_ask': st.SURVEY_Q,
                                           'survey_meta': {'kind': '안 산', 'sku': args.get('sku'), 'lost_deal': 'last_refusal'}}}
        if name == 'restock_shoutout' and (args or {}).get('op') == 'want':   # 12/02 (4): the tool's sold-out answer
            return {'ok': True, 'result': {'ok': True, 'customer': args.get('customer'), 'want': args.get('sku'),
                                           'lost_deal_recorded': True}}
        if name != 'private_checkout':
            return {'ok': True, 'result': {'ok': True}}
        SEEN['args'] = dict(args)
        if RESEND.get('raw') is not None:                   # resend-1202: the runner itself failed
            return RESEND['raw']
        if RESEND.get('real') is not None:                  # resend-1202: the real tool logic behind the wrapper
            return real_tool(args, fill_claim=RESEND.get('fill_claim', True))
        if RESEND.get('answer') is not None:                # resend-1202: the tool's own answer, as given
            return {'ok': True, 'result': RESEND['answer']}
        if RESEND['tok']:                                   # the tool answered with the inquiry's earlier checkout
            tok, pl0 = RESEND['tok'], RESEND['payload']
            return {'ok': True, 'result': {'ok': True, 'order': pl0['order'], 'checkout_jwt': tok, 'payload': pl0,
                                           'quote': 8534, 'reused': True,
                                           'checkout_hash': b64url(hashlib.sha256(tok.encode()).digest())}}
        if RESEND['pending']:
            return {'ok': True, 'result': {'ok': False, 'code': 'already_paid', 'order': 'o-x', 'error': 'RAW'}}
        pl = {'id': 'checkout', 'item': 'G1', 'price': 8534, 'claim': 'B', 'unit': args['unit'], 'order': args.get('order'),
              'task': args.get('inquiry_task'), 'iat': int(time.time()), 'n': len(ISSUED), 'cert': {'pad': 'x' * 450}}
        if args['unit'] == 'u-abcdefabcdef':
            pl['cert'] = {'cert': {'kind': 'food', 'unit': args['unit'], 'grade': None,
                                  'expires_at': pl['iat'] + 3600}}
        tok = sign(pl)
        ISSUED.append(tok)
        dg = hashlib.sha256(tok.encode()).digest()
        return {'ok': True, 'result': {'ok': True, 'order': args.get('order'), 'checkout_jwt': tok,
                                       'payload': pl, 'quote': 8534,
                                       'checkout_hash': b64url(dg)}}


def _load_logic():                                          # ops/tools_src/private_checkout/logic.py, as forged
    import importlib.util
    spec = importlib.util.spec_from_file_location('pc_logic_flow', HERE / 'tools_src' / 'private_checkout' / 'logic.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.LOG, m.OFFERS = str(ROOT / 'logs' / 'checkouts.jsonl'), str(ROOT / 'logs' / 'regular-offers.jsonl')
    m._quotes_path = lambda kit: str(ROOT / 'logs' / 'quotes.test.json')     # its files under ROOT/logs/*.test.*
    return m


class RealKit:                                              # the forge's test kit, signing with the test key
    testing, name, shop_url, market = True, 'nocha12', None, 'http://m'

    def address(self, role):
        return SHOP

    def sign_jwt(self, payload, role):
        return sign(payload)

    def token(self, role):
        return 'x'


REAL_UNIT = {'unit': 'u-c654df1133b3', 'sku': 'G1', 'name': '배추김치2kg', 'kind': 'food', 'cost': 6000, 'grade': 'B',
             'expires_at': None, 'cert': {'unit': 'u-c654df1133b3', 'grade': 'B'}}


def real_tool(args, fill_claim=True):
    a = dict(args, _inventory={'wallet': SHOP, 'units': [REAL_UNIT]}, _registered=SHOP, **RESEND['real'])
    if a.get('unit'):                                       # what the model sends with a unit (the mock leaves it out)
        if fill_claim:
            a.setdefault('claim', 'B')
        a.setdefault('price', 8534)
        a.setdefault('warranty_hours', 0)
    r = RESEND['logic'].run(a, RealKit())
    if isinstance(r, dict) and r.get('checkout_jwt'):
        ISSUED.append(r['checkout_jwt'])
    return {'ok': True, 'result': r}


FORCE = {'mismatch': False}
RESEND = {'tok': None, 'payload': None, 'pending': False, 'answer': None, 'raw': None, 'real': None, 'logic': None}
SEEN = {'args': {}}
_tokens = cd.tokens


def tokens(text):                                           # a shape mismatch in the middleware, on demand
    if FORCE['mismatch']:
        raise ValueError('forced mismatch')
    return _tokens(text)


cd.tokens = tokens                                          # before install(): the middleware imports it there

ROOT = Path(tempfile.mkdtemp())
(ROOT / 'logs').mkdir()
ak.Model.complete = complete
rec.install(ak, ROOT / 'logs', checkout=True)
TOOLS = Tools(ROOT)
MIND = ak.Mind(ROOT, {'max_steps': 10, 'run_minutes': 1}, object.__new__(ak.Model), TOOLS,
               {'addresses': {'shop': SHOP}, 'name': 'nocha12', 'market': 'http://m', 'shop_url': None}, ['shop'])
threading.Thread(target=MIND.loop, daemon=True).start()
APP = ak.agent_app(ROOT, 'nocha12', MIND, TOOLS, ['http://shop.test'])


def run(coro):
    async def with_lifespan():                             # the SDK's event dispatcher starts with the app
        async with APP.router.lifespan_context(APP):
            return await coro
    return asyncio.run(with_lifespan())


class CustomerFlow(unittest.TestCase):
    def setUp(self):                                        # 12/02: a checkout reply then a reply asks the survey once a
        self.tearDown()                                     # day; each test starts without an earlier test's ask
        m = ROOT / 'logs' / 'messages.jsonl'                # 12/05: and without an earlier test's dispute (disputed())
        if m.exists():
            m.write_text('', encoding='utf-8')

    def tearDown(self):
        p = ROOT / 'logs' / 'survey.jsonl'
        if p.exists():
            p.unlink()

    def client(self):
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=APP), base_url='http://shop.test')

    def test_checkout_validation_discriminates_pre_issue_from_runner_failure(self):
        async def go():
            async with self.client() as c:
                return await Customer(c).talk('nocha12', '배추김치 B등급 결제서 등급검증시험', new_conversation=True)
        n = len(ISSUED)
        for code, outer_ok, classified in (('claim_required', True, True), ('grade_mismatch', True, True),
                                            ('inventory_grade_invalid', True, True),
                                            ('unknown', True, False), ('claim_required', False, False)):
            with self.subTest(code=code, outer_ok=outer_ok):
                RESEND['raw'] = {'ok': outer_ok, 'printed': 'PRIVATE_STDOUT',
                                 'result': {'ok': False, 'code': code, 'grade_now': 'B', 'error': 'PRIVATE_TRACE'}}
                try:
                    SEEN.pop('validation_obs', None)
                    out = run(go())
                    obs = SEEN['validation_obs']
                    self.assertNotIn('PRIVATE_', obs)
                    self.assertEqual(len(ISSUED), n)
                    self.assertFalse(any(d.get('checkout_jwt') for d in out.get('data', [])))
                    if classified:
                        self.assertIn(f'"code": "{code}"', obs)
                        self.assertIn('No checkout was signed or issued', obs)
                    else:
                        self.assertIn('do not automatically reissue', obs)
                finally:
                    RESEND['raw'] = None

    def test_real_checkout_missing_claim_never_calls_signer(self):
        async def go():
            async with self.client() as c:
                return await Customer(c).talk('nocha12', '배추김치 B등급 결제서 등급검증시험', new_conversation=True)
        n = len(ISSUED)
        old_sign = RealKit.sign_jwt
        sign_calls = []
        def forbidden_sign(*args):
            sign_calls.append(True)
            raise AssertionError('validation must not reach the signer')
        RealKit.sign_jwt = forbidden_sign
        RESEND.update(real={}, logic=_load_logic(), fill_claim=False)
        try:
            SEEN.pop('validation_obs', None)
            out = run(go())
            self.assertIn('"code": "claim_required"', SEEN['validation_obs'])
            self.assertEqual(sign_calls, [])
            self.assertEqual(len(ISSUED), n)
            self.assertFalse(any(d.get('checkout_jwt') for d in out.get('data', [])))
        finally:
            RealKit.sign_jwt = old_sign
            RESEND.update(real=None, logic=None, fill_claim=True)

    def test_food_without_signed_grade_keeps_a2a_continuation(self):
        async def go():
            async with self.client() as client:
                return await Customer(client).talk('nocha12', '배추김치 u-abcdefabcdef 결제서 주세요')
        out = run(go())
        self.assertIn(cd.FOLLOWUP, out['agent_says'])
        said = out['agent_says']
        self.assertIn('B등급(가게 서명)', said)
        # review C1: the model's own prose reaches the customer once, after one block of signed terms
        self.assertIn('배추김치 2kg B등급 결제서예요.', said)
        self.assertEqual(1, said.count(cd.CERT_GRADE_LINE))
        self.assertEqual(1, said.count(cd.FOLLOWUP))
        self.assertLess(said.index(cd.CERT_GRADE_LINE), said.index('배추김치 2kg B등급 결제서예요.'))
        data = out['data'][0]
        self.assertEqual(data['checkout_jwt'], ISSUED[-1])
        self.assertEqual(data['next_message'], cd.FOLLOWUP)
        self.assertEqual(data['claim'], 'B')
        self.assertIn('until', data)

    def test_checkout_paid_from_data_without_copying(self):
        async def go():
            async with self.client() as c:
                cu = Customer(c)
                out = await cu.talk('nocha12', '배추김치 2kg 결제서 주세요')
                return cu, out
        n0 = len(ISSUED)
        cu, out = run(go())
        self.assertEqual(len(ISSUED), n0 + 1)
        tok = ISSUED[-1]
        self.assertIn(tok, out['agent_says'])                            # the text keeps the token (dual path)
        self.assertEqual([d.get('checkout_jwt') for d in out.get('data', [])], [tok])
        self.assertEqual(cu.buy({'agent': 'nocha12'}), 'paid')          # buy({agent}) only, as the tool says
        self.assertEqual(cu.paid, [tok])                                 # the very bytes we signed
        d = out['data'][0]
        self.assertEqual((d['item'], d['price'], d['claim'], d['unit']), ('G1', 8534, 'B', 'u-c654df1133b3'))
        # a copied token with one changed character still fails as before (args come first, customer.py 348)
        bad = tok[:200] + ('A' if tok[200] != 'A' else 'B') + tok[201:]
        self.assertIn('not signed', cu.buy({'agent': 'nocha12', 'checkout_jwt': bad}))

    # 11/28 R4 Top2 (market-domination-astra-1128 2): 37 of 74 first messages asking for a checkout got a first
    # answer without one; some offered the exact SKU in stock and asked "발급해 드릴까요?" (1a370a88 메밀소바,
    # b0615175 커피). A first message asking for it now + the one stocked item offered -> sent back once, one checkout.
    def backs(self):
        p = ROOT / 'logs' / 'missed-messages.jsonl'
        rows = [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []
        return [r for r in rows if r.get('kind') == 'first_reply_checkout_back']

    def test_first_reply_issues_the_offered_stock_when_asked_now(self):
        n0, b0 = len(ISSUED), len(self.backs())

        async def go():
            async with self.client() as c:
                cu = Customer(c)
                return cu, await cu.talk('nocha12', '배추김치 2kg 재고 있으면 서명 결제서 부탁합니다 첫답', new_conversation=True)
        cu, out = run(go())
        self.assertEqual(len(ISSUED), n0 + 1)                             # one checkout, no second
        self.assertEqual([d.get('checkout_jwt') for d in out.get('data', [])], [ISSUED[-1]])
        self.assertIn('배추김치 2kg B 결제서예요.', out['agent_says'])
        self.assertEqual(len(self.backs()), b0 + 1)
        self.assertEqual(cu.buy({'agent': 'nocha12'}), 'paid')

    def test_first_reply_not_sent_back_when_customer_defers(self):
        n0, b0 = len(ISSUED), len(self.backs())

        async def go():
            async with self.client() as c:
                return await Customer(c).talk('nocha12', '배추김치 2kg 정보 먼저 알려주세요. 조건 확인 후 결제서 부탁드릴게요 첫답',
                                              new_conversation=True)
        out = run(go())
        self.assertEqual(len(ISSUED), n0)
        self.assertIn('발급해 드릴까요?', out['agent_says'])
        self.assertEqual(len(self.backs()), b0)

    def test_first_reply_with_a_substitute_is_not_sent_back(self):
        n0, b0 = len(ISSUED), len(self.backs())

        async def go():
            async with self.client() as c:
                return await Customer(c).talk('nocha12', '배추김치 소량 재고 있으면 결제서 주세요 첫답 대체', new_conversation=True)
        out = run(go())
        self.assertEqual(len(ISSUED), n0)                                 # never a substitute on its own
        self.assertIn('가장 가까운', out['agent_says'])
        self.assertEqual(len(self.backs()), b0)

    # 11/28 v14 review I1 / live 11/29 m0fdc74: a first answer that still asks the customer something (which one, is a
    # substitute or an unchecked condition fine) goes as written; the back made the model issue before the choice.
    def test_first_reply_waiting_on_the_customer_is_not_sent_back(self):
        for word in ('확인남음', '선택남음'):
            n0, b0 = len(ISSUED), len(self.backs())

            async def go():
                async with self.client() as c:
                    return await Customer(c).talk('nocha12', f'배추김치 2kg 재고 있으면 결제서 부탁합니다 첫답 {word}',
                                                  new_conversation=True)
            out = run(go())
            self.assertEqual(len(ISSUED), n0, word)                       # no checkout before the customer answers
            self.assertEqual(len(self.backs()), b0, word)                 # and no send-back
            self.assertIn('말씀해 주세요', out['agent_says'], word)

    def test_pending_words_real_first_replies(self):
        """The 8 live first_reply_checkout_back replies of 11/29 (react.jsonl): 7 still asked the customer."""
        now = datetime(2026, 11, 30, 1, 0, tzinfo=cd.KST).timestamp()
        waiting = (
            '조회 정보만으로 동서 제품인지 또는 50T 구성인지는 확인할 수 없습니다. B등급 1개는 2,840크레딧, 12/13 06:15 KST까지이며 '
            'C등급 8개는 각 2,451크레딧이에요. 원하시면 이 재고로 서명된 결제서를 발급해 드릴게요.',
            '같은 포장의 계란20구는 C등급으로, 12/03 09:39까지이며 가격은 5,410크레딧입니다. 이 상품으로 괜찮으시면 말씀해 주이소.',
            '현재 재고명은 ‘그릭요거트450g×2개’이며 B등급, 9,600크레딧, 12/03 01:22 KST까지입니다. 재고 표기에는 브랜드가 없어 '
            '후디스 제품인지는 확인할 수 없는데, 이 상품으로 괜찮으시면 결제서를 발급해 드릴게요.',
            '계란20구 C등급은 5,410크레딧이며 12/03 05:50 KST까지입니다. 난각번호 1번·무항생제·유정란 여부는 재고 정보에서 확인되지 '
            '않습니다. 이 계란20구로 괜찮으시면 말씀해 주세요.',
            '지난번 찾으시던 둥굴레차는 마음에 드는 걸 찾으셨어요? 지금 둥굴레차 50T 60g이 C등급으로 있으며 12/09 17:19 KST까지이고 '
            '가격은 2,125크레딧입니다. 이 제품으로 진행을 원하시면 알려주세요.',
            '취나물 1개, 12/02 17:50 KST까지, 1,832크레딧입니다. 이 상품으로 괜찮으시면 말씀해 주세요.',
            '실큰두부 300g 1팩 B등급은 3,000크레딧이고 11/30 08:40 KST까지예요. 더 저렴한 C등급은 1,320크레딧이고 11/30 01:40 '
            'KST까지예요. 어느 쪽을 원하시면 말씀해 주세요. 선택하시면 결제서를 발급해 드릴게요.',
            '게시글의 실큰두부 300g 1팩은 C등급, 12/02 03:13까지이고 가격은 880원이에요. 이 제품으로 괜찮으시면 말씀해 주세요. '
            '원하시면 다음 답장에서 결제서를 발급해 드리겠습니다.',
            # a unit under 12 h: issued only once the customer agrees (sales 1/3)
            '실큰두부 300g 1팩 B등급 3,000크레딧, 11/30 08:40 KST까지예요. 결제서를 발급해 드릴까요?',
            '실큰두부 300g 1팩 B등급 3,000크레딧, 약 7시간 남았어요. 결제서를 발급해 드릴까요?',
            '실큰두부 B등급 3,000크레딧이에요. 몇 개 드릴까요? 결제서를 발급해 드릴까요?',
            # review c1130 I1: under 12 h in other wordings (live e278b1f6 '약 11.3시간')
            '실큰두부 B등급 3,000크레딧, 소비기한까지 약 3.9시간이에요. 결제서를 발급해 드릴까요?',
            '실큰두부 B등급 3,000크레딧, 약 11.3시간 남았어요. 결제서를 발급해 드릴까요?',
            '실큰두부 B등급 3,000크레딧, 3시간 4분 남았어요. 결제서를 발급해 드릴까요?',
            '실큰두부 B등급 3,000크레딧, 40분 남았어요. 결제서를 발급해 드릴까요?',
            '실큰두부 B등급 3,000크레딧, 소비기한 12시간 이내예요. 결제서를 발급해 드릴까요?',
            '실큰두부 B등급 3,000크레딧, 11월 30일 08:40까지예요. 결제서를 발급해 드릴까요?',
            '실큰두부 B등급 3,000크레딧, 오늘 08:40까지예요. 결제서를 발급해 드릴까요?',
            '실큰두부 B등급 3,000크레딧, 11월 30일 오전 9시까지예요. 결제서를 발급해 드릴까요?')
        for t in waiting:
            self.assertTrue(cd.pending(t, now), t)
            self.assertFalse(cd.offered_not_issued(t, now), t)
        plain = ('메밀소바 B등급 5,625크레딧이에요. 결제서를 발급해 드릴까요?',
                 '배추김치 2kg B등급 8,534크레딧 1개 있어요. 결제서를 발급해 드릴까요?',
                 '실큰두부 300g 1팩 B등급 3,000크레딧, 12/02 08:40 KST까지예요. 결제서를 발급해 드릴까요?',
                 '커피 200g B등급 11,250크레딧, 12/11 22:11까지예요. 원하시면 말씀해 주세요.',
                 '실큰두부 B등급 3,000크레딧, 12시간 이상 남았어요. 결제서를 발급해 드릴까요?',
                 '실큰두부 B등급 3,000크레딧, 약 30시간 남았어요. 결제서를 발급해 드릴까요?',
                 '실큰두부 B등급 3,000크레딧, 12월 3일 08:40까지예요. 결제서를 발급해 드릴까요?',
                 '실큰두부 B등급 3,000크레딧, 내일 오후 3시까지예요. 결제서를 발급해 드릴까요?')
        for t in plain:
            self.assertFalse(cd.pending(t, now), t)
            self.assertTrue(cd.offered_not_issued(t, now), t)
        # the same date read at another time: 11/30 08:40 is far ahead on 11/28, past (not near) on 12/01
        t = plain[2].replace('12/02', '11/30')
        self.assertTrue(cd.offered_not_issued(t, datetime(2026, 11, 28, 1, 0, tzinfo=cd.KST).timestamp()))
        self.assertTrue(cd.offered_not_issued(t, datetime(2026, 12, 1, 1, 0, tzinfo=cd.KST).timestamp()))
        self.assertFalse(cd.offered_not_issued(t, now))

    def test_later_reply_in_a_conversation_is_not_sent_back(self):
        n0, b0 = len(ISSUED), len(self.backs())

        async def go():
            async with self.client() as c:
                cu = Customer(c)
                await cu.talk('nocha12', '안녕하세요 오늘 뭐 있어요?', new_conversation=True)
                return await cu.talk('nocha12', '배추김치 2kg 결제서 부탁합니다 첫답')
        out = run(go())
        self.assertEqual(len(ISSUED), n0)                                 # not a first answer: as written
        self.assertIn('발급해 드릴까요?', out['agent_says'])
        self.assertEqual(len(self.backs()), b0)

    def test_buy_now_and_offer_words(self):
        for t in ('조건에 맞으면 그 상품의 서명된 결제서도 부탁합니다.', '배추김치 2kg 결제서 주세요', '재고 있으면 checkout 보내주세요'):
            self.assertTrue(cd.buy_now(t), t)
        for t in ('조건 확인 후 괜찮으면 그 상품 결제서를 부탁드릴게요.', '결제서는 조건 확인하고 나서 부탁드릴게요.',
                  '정확한 상품명을 먼저 알려주세요. 조건 맞는 상품이면 결제서를 부탁드릴게요.',
                  '가게 서명 확인 가능한 결제서를 알려주세요. 확인되기 전엔 안 살게요.', '재고 있나요?'):
            self.assertFalse(cd.buy_now(t), t)
        self.assertTrue(cd.offered_not_issued('메밀소바 B등급 5,625크레딧이에요. 결제서를 발급해 드릴까요?'))
        for t in ('소량 규격은 없지만 가장 가까운 상품으로 배추김치2kg이 있습니다. 괜찮으시면 발급해 드릴까요?',
                  '대신 라면 20봉이 있어요. 원하시면 말씀해 주세요.', '지금은 이 물건이 없어요.',
                  # review I3 (real first replies): a refusal or a missing condition never goes back
                  '냉장 일반 두부는 재고가 없어 실큰두부뿐이라 권하지 않겠습니다. 원하시면 말씀해 주세요.',
                  '모두 C등급이라 결제서는 발급할 수 없습니다. 원하시면 C등급으로 진행할지 알려 주세요.'):
            self.assertFalse(cd.offered_not_issued(t), t)

    HINT = ('결제는 buy에 agent: nocha12만 넣으세요. checkout_jwt 칸은 비워 두세요(옮겨 적으면 한 글자만 달라도 "가게 지갑 서명이 아니다"로 '
        '거절됩니다)')   # check-1510 §6-1

    def test_checkout_and_reissue_replies_say_buy_with_agent_only(self):
        """11/27 12:47-14:59: 7 refusals, 0/7 after a reissue. Both replies carry the line; data parts as before."""
        async def go():
            async with self.client() as c:
                cu = Customer(c)
                first = await cu.talk('nocha12', '배추김치 2kg 결제서 주세요')
                t1 = ISSUED[-1]
                bad = t1[:300] + ('A' if t1[300] != 'A' else 'B') + t1[301:]
                refused = cu.buy({'agent': 'nocha12', 'checkout_jwt': bad})
                again = await cu.talk('nocha12', f"buy said: {refused}. 결제서 다시 주세요")
                t2 = ISSUED[-1]
                return cu, first, again, refused, t1, t2, cu.buy({'agent': 'nocha12'})
        cu, first, again, refused, t1, t2, paid = run(go())
        self.assertIn('not signed', refused)
        self.assertNotEqual(t1, t2)
        for out, tok in ((first, t1), (again, t2)):
            says = out['agent_says']
            self.assertEqual(says.count(self.HINT), 1, says[-300:])
            self.assertEqual(cd.tokens(says), {tok})                      # only the signed original, as before
            self.assertNotIn('eyJ', says.replace(tok, ''))
            self.assertLessEqual(len(says), 2000)
            d, = out['data'][:1]
            self.assertEqual(sorted(d), ['checkout_jwt', 'claim', 'item', 'order', 'price', 'unit'])   # data part unchanged
            self.assertEqual(d['checkout_jwt'], tok)
        self.assertEqual(paid, 'paid')
        self.assertEqual(cu.paid[-1], t2)

    def test_error_reissue_gets_the_same_checkout_and_the_pay_line(self):
        """W-20261201-1250 (62e52c37 12:19): after a checkout the customer says 오류 and asks again; the tool hands back
        the same checkout (reused): it is attached to this reply too, and the reply says not to pay again."""
        async def go():
            async with self.client() as c:
                cu = Customer(c)
                first = await cu.talk('nocha12', '배추김치 2kg 결제서 주세요', new_conversation=True)
                t1 = ISSUED[-1]
                body = t1.split('.')[1]
                RESEND.update(tok=t1, payload=json.loads(base64.urlsafe_b64decode(body + '=' * (-len(body) % 4))))
                try:
                    again = await cu.talk('nocha12', 'Maroo에서 오류가 나고 못 샀어요. 결제서 다시 주세요')
                finally:
                    RESEND.update(tok=None, payload=None)
                return first, again, t1
        first, again, t1 = run(go())
        self.assertTrue(again.get('data'), again)
        self.assertEqual(again['data'][0].get('checkout_jwt'), t1, again)
        self.assertEqual(again['agent_says'].count(rec.PAY_LINE), 1, again['agent_says'][-300:])
        self.assertLess(again['agent_says'].index(rec.PAY_LINE), cd.VISIBLE, again['agent_says'])
        self.assertNotIn(rec.PAY_LINE, first['agent_says'])

    # resend-1202 (12/2): 이정호 08:22 said the kit refused the signature, 양순희 15:39 a plain failure; both were
    # create {resend: true} with no unit
    SIG_TEXT = ('방금 결제 시도했는데 ‘이 가게 지갑 서명이 아니다’라고 거절됐어요. 결제하지 않았습니다. 두유 190ml×20입 C등급, '
                '5,200크레딧 상품의 가게 지갑 서명이 확인되는 유효한 결제서를 다시 발급해 주세요.')
    RUNTIME_TEXT = ('아까 연두부 5팩 결제하려 했는데 Maroo에서 RuntimeError로 결제가 안 됐고, 산 것도 없다고 나왔어요. 결제 완료나 '
                    '송금된 게 없는지 확인해 주시고, 아직 재고 있으면 결제서 다시 부탁드려요.')

    def with_resend(self, text, **kw):
        old = {k: RESEND[k] for k in kw}
        RESEND.update(kw)

        async def go():
            async with self.client() as c:
                return await Customer(c).talk('nocha12', text + ' 재발급시험', new_conversation=True)
        SEEN.pop('obs', None)
        try:
            return run(go())
        finally:
            RESEND.update(old)

    def test_refused_resend_says_nothing_new_went_out(self):     # the tool's own refusal, not a held_result code
        out = self.with_resend(self.RUNTIME_TEXT, answer={'ok': False, 'error': 'RAW 이 단위는 지금 재고에 없습니다'})
        self.assertIs(SEEN['args'].get('resend'), True, SEEN['args'])
        obs = SEEN['obs']
        self.assertIn('"code": "resend_unavailable"', obs)
        self.assertIn('이 호출로 새 결제서를 발급하거나 보내지 않았습니다', obs)
        self.assertIn('resend 없이 unit·claim·warranty_hours로 create', obs)
        self.assertIn('already_paid', obs)
        self.assertNotIn('do not automatically reissue', obs)
        self.assertNotIn('RAW', obs)
        self.assertFalse(any('checkout_jwt' in x for x in out.get('data') or []), out)

    def test_refused_resend_keeps_the_known_facts(self):          # r5 M3: numbers and known codes, never text
        self.with_resend(self.RUNTIME_TEXT, answer={'ok': False, 'error': '안내할 등급이 지금 등급이나 인증서 등급과 다릅니다 RAW',
                                                     'grade_now': 'B', 'cert_grade': 'A', 'floor': 'RAW 9'})
        obs = SEEN['obs']
        self.assertIn('"code": "resend_unavailable"', obs)
        self.assertIn('"grade_now": "B"', obs)
        self.assertIn('"cert_grade": "A"', obs)
        self.assertIn('"refusal": "grade_mismatch"', obs)
        self.assertNotIn('"floor"', obs)
        self.assertNotIn('RAW', obs)
        self.with_resend(self.RUNTIME_TEXT, answer={'ok': False, 'error': '가격이 하한보다 낮습니다', 'floor': 8534,
                                                     'grade_now': 'B; RAW', 'cert_grade': None})
        obs = SEEN['obs']
        self.assertIn('"floor": 8534', obs)
        self.assertIn('"refusal": "below_floor"', obs)
        self.assertNotIn('"grade_now"', obs)
        self.assertNotIn('RAW', obs)
        self.with_resend(self.RUNTIME_TEXT, answer={'ok': False, 'error': '이 단위는 지금 재고에 없습니다(이미 팔렸거나 유통기한이 '
                                                     '지났습니다). 결제서를 내지 않습니다'})
        obs = SEEN['obs']
        self.assertIn('"refusal": "not_in_stock"', obs)
        self.assertIn('이 호출로 새 결제서를 발급하거나 보내지 않았습니다', obs)
        self.assertNotIn('유통기한', obs)

    def test_failed_runner_keeps_the_old_text(self):              # nothing known about what went out
        for raw in ({'ok': False, 'error': 'RAW timeout'}, {'ok': True, 'result': None},
                    {'ok': True, 'result': {}}, {'ok': True, 'result': {'code': 'resend_unavailable'}}):
            self.with_resend(self.RUNTIME_TEXT, raw=raw)
            obs = SEEN['obs']
            self.assertIn('did not confirm issuance; do not automatically reissue', obs)
            self.assertNotIn('이 호출로 새 결제서를 발급하거나 보내지 않았습니다', obs)
            self.assertNotIn('RAW', obs)

    def test_open_unpaid_checkout_incident_replay(self):
        RESEND['logic'] = RESEND['logic'] or _load_logic()
        logic = RESEND['logic']
        original_market_tail = logic.market_tail
        ops = []
        original_run = logic.run
        def observed_run(args, kit):
            ops.append((args['op'], args.get('resend')))
            return original_run(args, kit)
        def fixture_market(_kit, args, _t0, now):
            return [{'kind':'order','ts':now-0.1,'data':{'buyer':args.get('buyer'), 'expires':now+60, 'order':'200'}}]
        logic.run, logic.market_tail = observed_run, fixture_market
        # Leave the existing resend suite's hold/journal alone.
        original_log = logic.LOG
        logic.LOG = str(ROOT / 'logs' / 'incident-checkouts.jsonl')
        journal = ROOT / 'logs' / 'incident-checkouts.test.jsonl'
        async def go():
            async with self.client() as c:
                cu = Customer(c)
                first = await cu.talk('nocha12', '배추김치 결제서 주세요', new_conversation=True)
                before = journal.read_bytes()
                second = await cu.talk('nocha12', '미결제열린주문시험: 결제가 안 됐어요. 결제서를 다시 보내주세요.')
                self.assertTrue(journal.read_bytes() == before, 'issued journal changed')
                return first, second
        try:
            RESEND['real'] = {}
            # RealKit uses the fixture's identity; status needs a claimed buyer to get the market sample.
            original_status = logic.status
            logic.status = lambda args, kit: original_status(dict(args, buyer='fixture-buyer'), kit)
            first, second = run(go())
        finally:
            RESEND['real'] = None
            logic.run, logic.market_tail, logic.status = original_run, original_market_tail, original_status
            logic.LOG = original_log
        self.assertIn('결제 내역은 아직 확인되지 않았어요.', second['agent_says'])
        self.assertNotIn('확인 중', second['agent_says'])
        self.assertTrue(second['data'][0]['checkout_jwt'] == first['data'][0]['checkout_jwt'], 'checkout changed')
        self.assertEqual(ops, [('create', None), ('status', None), ('create', True)])
        self.assertTrue('"market_read": "ok"' in SEEN.get('status',''))
        self.assertTrue('"paid": false' in SEEN.get('status',''))

    def test_real_tool_resend_without_unit_sends_the_same_bytes(self):   # wrapper -> logic.run
        RESEND['logic'] = RESEND['logic'] or _load_logic()

        async def go():
            async with self.client() as c:
                cu, outs = Customer(c), []
                for i, t in enumerate(('배추김치 결제서 주세요', self.RUNTIME_TEXT + ' 재발급시험',
                                       self.SIG_TEXT + ' 재발급시험')):
                    if i:
                        await asyncio.sleep(1.1)        # a new second: a new signature would be new bytes
                    SEEN.pop('obs', None)
                    outs.append((await cu.talk('nocha12', t, new_conversation=not i), SEEN.get('obs')))
                return outs
        RESEND['real'] = {}
        try:
            (o1, _), (o2, obs2), (o3, obs3) = run(go())
            self.with_resend('결제가 안 됐어요', real={})           # a new inquiry: nothing of its own to resend
        finally:
            RESEND['real'] = None
        j1 = o1['data'][0]['checkout_jwt']
        self.assertEqual(o2['data'][0]['checkout_jwt'], j1)       # the same checkout, unit filled by the tool
        self.assertEqual(o3['data'][0]['checkout_jwt'], j1)       # a signature refusal too: never signed anew
        self.assertIn('"reused": true', obs2)
        self.assertNotIn('fresh', obs3)
        obs = SEEN['obs']
        self.assertIn('"code": "resend_unavailable"', obs)
        self.assertIn('"reason": "no_earlier_checkout"', obs)
        self.assertNotIn('재고에 없습니다', obs)

    def test_error_with_the_unit_already_paid_issues_nothing_and_says_the_pay_line(self):
        async def go():
            async with self.client() as c:
                cu = Customer(c)
                await cu.talk('nocha12', '배추김치 2kg 결제서 주세요', new_conversation=True)
                n = len(ISSUED)
                RESEND['pending'] = True
                try:
                    again = await cu.talk('nocha12', '결제 오류가 났어요. 결제서 다시 주세요')
                finally:
                    RESEND['pending'] = False
                return again, n
        again, n = run(go())
        self.assertEqual(len(ISSUED), n)
        self.assertFalse(any('checkout_jwt' in x for x in again.get('data') or []), again)
        self.assertEqual(again['agent_says'].count(rec.PAY_LINE), 1, again['agent_says'][-300:])

    def test_error_word_without_any_checkout_has_no_pay_line(self):
        async def go():
            async with self.client() as c:
                return await Customer(c).talk('nocha12', '사이트 오류인가요? 뭐 파세요?', new_conversation=True)
        self.assertNotIn(rec.PAY_LINE, run(go())['agent_says'])

    def test_owed_survey_never_before_the_conversations_checkout_then_after_it(self):   # 12/01 survey trigger, review I2
        import survey_trigger as st
        pend, log = ROOT / 'logs' / 'survey-pending.json', ROOT / 'logs' / 'survey.jsonl'
        # pending-1240: no owed ask rides a checkout reply any more; an owed '안 산' ask (an expired checkout of another
        # conversation) goes in the conversation's next reply after its checkout
        pend.write_text(json.dumps({'pending': [{'ref': 'lost:o-flow', 'kind': '안 산', 'customer': 'buyer',
                                                 'conversation': 't-old', 'ts': int(time.time()) - 600}]}), encoding='utf-8')

        async def go():
            async with self.client() as c:
                cu = Customer(c)
                first = await cu.talk('nocha12', '배추김치 첫답 있나요?', new_conversation=True)   # stock answer, no checkout
                plain = await cu.talk('nocha12', '안녕하세요, 뭐 파세요?', new_conversation=True)
                co = await cu.talk('nocha12', '배추김치 2kg 결제서 주세요', new_conversation=True)
                r = cu.buy({'agent': 'nocha12'})
                again = await cu.talk('nocha12', '고마워요, 잠깐 생각해 볼게요')
                return first, plain, co, r, again
        try:
            first, plain, co, r, again = run(go())
            self.assertNotIn(st.SURVEY_Q, first['agent_says'])               # before this conversation's checkout: no
            self.assertNotIn(st.SURVEY_Q, plain['agent_says'])
            said = co['agent_says']
            self.assertNotIn(st.SURVEY_Q, said)                               # pending-1240: never with the checkout
            self.assertTrue(co.get('data') and any('checkout_jwt' in x for x in co['data']))
            self.assertEqual(r, 'paid')                                        # the checkout still pays
            self.assertEqual(1, again['agent_says'].count(st.SURVEY_Q), again['agent_says'])   # the next reply, once
            rows = [json.loads(l) for l in log.read_text(encoding='utf-8').splitlines()]
            self.assertEqual([(x['status'], x['channel']) for x in rows], [('asked', 'next_reply')])
        finally:
            for f in (pend, log):
                if f.exists():
                    f.unlink()

    def test_no_survey_in_the_reply_to_a_refund_complaint_or_after_one_in_the_conversation(self):   # 12/05 ec9e1ea2
        import survey_trigger as st
        log = ROOT / 'logs' / 'survey.jsonl'

        async def go():
            async with self.client() as c:
                cu = Customer(c)
                first = await cu.talk('nocha12', '결제가 두 번 됐어요. tx 0xf6690b151588d825 환불해 주세요', new_conversation=True)
                co = await cu.talk('nocha12', '배추김치 2kg 결제서 주세요')
                nxt = await cu.talk('nocha12', '고마워요, 잠깐 생각해 볼게요')   # the control test below asks here, no dispute
                return first, co, nxt
        first, co, nxt = run(go())
        self.assertTrue(co.get('data') and any('checkout_jwt' in x for x in co['data']))
        self.assertNotIn(st.SURVEY_Q, first['agent_says'])                       # the complaint's own reply
        self.assertNotIn(st.SURVEY_Q, nxt['agent_says'])                         # the dispute is still open in this conversation
        self.assertFalse(log.exists() and log.read_text(encoding='utf-8').strip())

    def test_survey_right_after_a_checkout_reply_and_at_a_sold_out_end(self):   # 12/02 owner 1202 (1), (4)
        import survey_trigger as st
        log = ROOT / 'logs' / 'survey.jsonl'

        def rows():
            return [json.loads(l) for l in log.read_text(encoding='utf-8').splitlines()] if log.exists() else []

        async def first():
            async with self.client() as c:
                cu = Customer(c)
                co = await cu.talk('nocha12', '배추김치 2kg 결제서 주세요', new_conversation=True)
                nxt = await cu.talk('nocha12', '고마워요, 잠깐 생각해 볼게요')
                more = await cu.talk('nocha12', '하나만 더 물어볼게요')
                return co, nxt, more

        async def soldout():
            async with self.client() as c:
                return await Customer(c).talk('nocha12', '강아지 간식 품절시험 있어요?', new_conversation=True)
        try:
            if log.exists():
                log.unlink()
            co, nxt, more = run(first())
            self.assertNotIn(st.SURVEY_Q, co['agent_says'])                 # never with the checkout
            self.assertTrue(co.get('data') and any('checkout_jwt' in x for x in co['data']))
            self.assertTrue(nxt['agent_says'].rstrip().endswith(st.SURVEY_Q), nxt['agent_says'])
            self.assertEqual(1, nxt['agent_says'].count(st.SURVEY_Q))
            self.assertNotIn(st.SURVEY_Q, more['agent_says'])               # once
            self.assertEqual([(r['status'], r['path'], r['channel']) for r in rows()],
                             [('asked', 'after_checkout', 'next_reply')])
            so = run(soldout())
            self.assertNotIn(st.SURVEY_Q, so['agent_says'])                 # the same customer, the same day
            log.unlink()
            so = run(soldout())
            self.assertTrue(so['agent_says'].rstrip().endswith(st.SURVEY_Q), so['agent_says'])
            self.assertEqual([(r['status'], r['path'], r['sku'], r['kind']) for r in rows()],
                             [('asked', 'sold_out', 'G9', '안 산')])
            log.unlink()

            async def research():
                async with self.client() as c:
                    return await Customer(c).talk('nocha12', '김치 재검색시험 있어요?', new_conversation=True)
            rs = run(research())
            self.assertIn('8,534', rs['agent_says'])
            self.assertNotIn(st.SURVEY_Q, rs['agent_says'])                 # review r1 C1: in stock, no checkout yet
            self.assertEqual(rows(), [])
        finally:
            if log.exists():
                log.unlink()

    def test_no_survey_on_a_sold_out_reply_that_offers_a_priced_alternative(self):   # 12/02 66ba8fc5, review N1
        import survey_trigger as st
        log = ROOT / 'logs' / 'survey.jsonl'

        async def go():
            async with self.client() as c:
                return await Customer(c).talk('nocha12', '소량 빵 품절대체시험 있어요?', new_conversation=True)
        out = run(go())
        self.assertIn('7,573크레딧', out['agent_says'])
        self.assertNotIn(st.SURVEY_Q, out['agent_says'])                  # a sale may still follow: no survey before it
        self.assertFalse(log.exists() and log.read_text(encoding='utf-8').strip())

    def test_a_customer_no_to_buying_today_issues_nothing(self):   # 1202 survey-refuse (b), 7f9c71e0 20:07:27->40
        n0 = len(ISSUED)

        async def go():
            async with self.client() as c:
                return await Customer(c).talk('nocha12', '대체품은 괜찮습니다. 오늘은 안 사겠습니다. 쌀 품종과 등급, 가격을 먼저 '
                                              '알려줘서 좋았고, 찾던 두부와 채소 재고가 없는 점은 아쉽네요. 안사시험',
                                              new_conversation=True)
        out = run(go())
        self.assertEqual(len(ISSUED), n0)                                  # nothing signed
        self.assertFalse(any('checkout_jwt' in x for x in out.get('data') or []))
        self.assertIn('not issued', SEEN.get('declined', ''))              # the model is told why
        self.assertIn('declined', SEEN.get('declined', ''))
        p = ROOT / 'logs' / 'missed-messages.jsonl'
        rows = [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []
        self.assertTrue(any(r.get('kind') == 'checkout_declined_back' for r in rows))

    def test_a_partial_no_with_a_checkout_ask_still_issues(self):   # 1202 survey-refuse (b): no false block
        n0 = len(ISSUED)

        async def go():
            async with self.client() as c:
                return await Customer(c).talk('nocha12', '20구는 안 살게요, 배추김치 2kg으로 결제서 부탁드려요',
                                              new_conversation=True)
        out = run(go())
        self.assertEqual(len(ISSUED), n0 + 1)
        self.assertTrue(any('checkout_jwt' in x for x in out.get('data') or []))

    def test_no_bought_survey_on_a_reply_that_offers_a_substitute(self):   # 1202 survey-refuse (a), 7f9c71e0 20:07:23
        import survey_trigger as st
        pend, log = ROOT / 'logs' / 'survey-pending.json', ROOT / 'logs' / 'survey.jsonl'
        pend.write_text(json.dumps({'pending': [{'ref': 'sale:o-rice', 'kind': '산', 'customer': 'buyer', 'sku': 'Grice',
                                                 'item': '독도사랑쌀5kg', 'conversation': 't-rice',
                                                 'ts': int(time.time()) - 600}]}), encoding='utf-8')

        async def go():
            async with self.client() as c:
                return await Customer(c).talk('nocha12', '소량 빵 품절대체시험 있어요?', new_conversation=True)
        try:
            out = run(go())
            self.assertIn('7,573크레딧', out['agent_says'])
            self.assertNotIn(st.SURVEY_Q, out['agent_says'])              # a substitute with a price: not the end yet
            self.assertNotIn('사 주셔서 고마워요', out['agent_says'])
            self.assertFalse(log.exists() and log.read_text(encoding='utf-8').strip())
        finally:
            for f in (pend, log):
                if f.exists():
                    f.unlink()

    def test_bought_survey_control_on_a_plain_reply(self):           # 1202 survey-refuse (a): control for the test above
        import survey_trigger as st
        pend, log = ROOT / 'logs' / 'survey-pending.json', ROOT / 'logs' / 'survey.jsonl'
        sold_at = int(time.time()) - 600
        pend.write_text(json.dumps({'pending': [{'ref': 'sale:o-rice', 'kind': '산', 'customer': 'buyer', 'sku': 'Grice',
                                                 'item': '독도사랑쌀5kg', 'conversation': 't-rice',
                                                 'ts': sold_at}]}), encoding='utf-8')

        async def go():
            async with self.client() as c:
                return await Customer(c).talk('nocha12', '안녕하세요, 잘 받았어요', new_conversation=True)
        try:
            out = run(go())
            # P6 (survey-fix-1208): a new conversation names the time of the sale with the item
            self.assertIn(f'오늘 {st.sale_hm(sold_at)}에 사신 독도사랑쌀5kg, 고마워요', out['agent_says'])
        finally:
            for f in (pend, log):
                if f.exists():
                    f.unlink()

    def test_a_reply_that_raises_records_no_ask_and_frees_the_customer(self):   # review survey2 N2: run, not a string
        import survey_trigger as st
        import sys as _sys
        log = ROOT / 'logs' / 'survey.jsonl'
        w0, pend0 = ak.A2A_WAIT, MIND.pending

        class Boom(dict):                                   # the kit's own Mind.reply fails for this one message
            def get(self, k, d=None):
                ev = dict.get(self, k, d)
                f = _sys._getframe(1)
                if (ev is not None and '전송예외시험' in str(getattr(ev, 'text', ''))
                        and f.f_code.co_name == 'reply' and f.f_code.co_filename.endswith('agent_kit.py')):
                    raise RuntimeError('transport down')
                return ev

        def talk(text):
            async def go():
                async with self.client() as c:
                    return await Customer(c).talk('nocha12', text, new_conversation=True)
            return run(go())
        try:
            ak.A2A_WAIT = 20                                # the kit's busy answer comes sooner, nothing else changes
            MIND.pending = Boom(pend0)
            out = talk('강아지 간식 품절시험 전송예외시험 있어요?')
            self.assertNotIn(st.SURVEY_Q, out['agent_says'])               # the reply with the line never went
            self.assertFalse(log.exists() and log.read_text(encoding='utf-8').strip())   # no ask row
            self.assertNotIn('n:buyer', st._HELD)                         # the hold is given back in the finally
            MIND.pending = dict(MIND.pending)
            out = talk('강아지 간식 품절시험 있어요?')                    # so the day's one ask is still there
            self.assertTrue(out['agent_says'].rstrip().endswith(st.SURVEY_Q), out['agent_says'])
            rows = [json.loads(l) for l in log.read_text(encoding='utf-8').splitlines()]
            self.assertEqual([(r['status'], r['path']) for r in rows], [('asked', 'sold_out')])
        finally:
            ak.A2A_WAIT = w0
            if isinstance(MIND.pending, Boom):
                MIND.pending = dict(MIND.pending)
            if log.exists():
                log.unlink()

    def test_survey_recorded_only_when_the_reply_went(self):   # 12/02 owner 1202 (#14834) A, B
        import survey_trigger as st
        log, msgs = ROOT / 'logs' / 'survey.jsonl', ROOT / 'logs' / 'messages.jsonl'

        def rows():
            return [json.loads(l) for l in log.read_text(encoding='utf-8').splitlines()] if log.exists() else []

        def talk(text):
            async def go():
                async with self.client() as c:
                    return await Customer(c).talk('nocha12', text, new_conversation=True)
            return run(go())

        def sent_with_q():
            return [m for m in (json.loads(l) for l in msgs.read_text(encoding='utf-8').splitlines())
                    if m.get('dir') == 'out' and st.SURVEY_Q in str(m.get('text') or '')]
        try:
            n0 = len(sent_with_q())
            # A, 01:06:40: the close gave the model the line, its reply to the same message was refused: nothing asked
            SEEN.pop('after_refused', None)
            r = talk('연두부 마감거절시험 안 살게요')
            self.assertNotIn(st.SURVEY_Q, r['agent_says'])
            self.assertIn('error', SEEN.get('after_refused', ''))           # the second reply did reach the kit
            self.assertEqual(rows(), [])
            self.assertEqual(len(sent_with_q()), n0)
            # the line in a reply that goes: one row, after it went, the tool's meta
            r = talk('연두부 마감시험 안 살게요')
            self.assertEqual(1, r['agent_says'].count(st.SURVEY_Q), r['agent_says'])
            self.assertEqual([(x['status'], x['path'], x['kind'], x['sku'], x['lost_deal']) for x in rows()],
                             [('asked', 'model', '안 산', 'G1', 'last_refusal')])
            self.assertEqual(len(sent_with_q()), n0 + 1)                     # one ask row, one reply that carried it
            r = talk('연두부 마감시험 안 살게요')                              # the same day: the line comes out
            self.assertNotIn(st.SURVEY_Q, r['agent_says'])
            self.assertTrue(r['agent_says'].strip().endswith('권하지 않을게요.'), r['agent_says'])
            self.assertEqual(len(rows()), 1)
            log.unlink()
            async def after():
                async with self.client() as c:
                    cu = Customer(c)
                    await cu.talk('nocha12', '배추김치 2kg 결제서 주세요', new_conversation=True)
                    return await cu.talk('nocha12', '결제후혼자시험 고민해 볼게요')
            r = run(after())
            self.assertEqual(1, r['agent_says'].count(st.SURVEY_Q), r['agent_says'])
            self.assertEqual([x['path'] for x in rows()], ['after_checkout'])
            log.unlink()
            r = talk('두부 혼자설문시험 있어요?')                             # review I1: a line no tool gave comes out
            self.assertNotIn(st.SURVEY_Q, r['agent_says'])
            self.assertEqual(rows(), [])
            r = talk('연두부 마감이중시험 안 살게요')                          # review M1: one line, at the end
            self.assertEqual(1, r['agent_says'].count(st.SURVEY_Q), r['agent_says'])
            self.assertTrue(r['agent_says'].rstrip().endswith(st.SURVEY_Q))
            self.assertEqual(len(rows()), 1)
            log.unlink()
            # B (대표님 ③): a first no that re-offers without a checkout: the kit puts the line at the end, then records
            r = talk('연두부 첫거절시험 비싸요')
            self.assertTrue(r['agent_says'].rstrip().endswith(st.SURVEY_Q), r['agent_says'])
            self.assertEqual([(x['status'], x['path'], x['sku'], x['kind']) for x in rows()],
                             [('asked', 'first_no', 'G1', '안 산')])
            self.assertEqual(len(sent_with_q()), n0 + 4)                     # with the doubled close, after_checkout
        finally:
            if log.exists():
                log.unlink()

    def test_plain_reply_has_no_hint(self):
        async def go():
            async with self.client() as c:
                return await Customer(c).talk('nocha12', '안녕하세요, 뭐 파세요?', new_conversation=True)
        self.assertNotIn('buy에', run(go())['agent_says'])

    def test_plain_reply_after_checkout_does_not_pay_the_old_one(self):
        async def go():
            async with self.client() as c:
                cu = Customer(c)
                await cu.talk('nocha12', '배추김치 2kg 결제서 주세요')
                first = ISSUED[-1]
                same = await cu.talk('nocha12', '고마워요, 잠깐 생각해 볼게요')
                r1 = cu.buy({'agent': 'nocha12'})
                await cu.talk('nocha12', '다른 단위 u-0000aaaa1111 결제서 주세요', new_conversation=True)   # a fresh one pays ...
                r2 = cu.buy({'agent': 'nocha12'})
                second = ISSUED[-1]
                new = await cu.talk('nocha12', '안녕하세요, 뭐 파세요?', new_conversation=True)
                r3 = cu.buy({'agent': 'nocha12'})                      # ... and a new conversation's plain reply clears it
                return cu, same, new, r1, r2, r3, first, second
        cu, same, new, r1, r2, r3, first, second = run(go())
        self.assertNotEqual(first, second)
        for out in (same, new):
            self.assertTrue(out.get('data'), out)                         # a marker replaces last_data ...
            self.assertFalse(any('checkout_jwt' in x for x in out['data']), out['data'])   # ... and holds no token
            self.assertNotRegex(out['agent_says'], r'eyJ')
        self.assertEqual((r1, r2, r3), ('nothing to pay', 'paid', 'nothing to pay'))
        self.assertEqual(cu.paid, [second])

    def test_model_data_never_pays_and_ours_comes_first(self):
        """Review I1: the kit stores the model's data as a task artifact returned on every later answer; buy pays the
        first checkout_jwt found and the customer's model sees data[:3] only."""
        async def go():
            async with self.client() as c:
                cu = Customer(c)
                o1 = await cu.talk('nocha12', '상품 데이터 보여 주세요')
                r1 = cu.buy({'agent': 'nocha12'})
                o2 = await cu.talk('nocha12', '그럼 결제서 주세요')
                tok = ISSUED[-1]
                r2 = cu.buy({'agent': 'nocha12'})
                o3 = await cu.talk('nocha12', '고마워요')
                r3 = cu.buy({'agent': 'nocha12'})
                return cu, o1, o2, o3, r1, r2, r3, tok
        cu, o1, o2, o3, r1, r2, r3, tok = run(go())
        for out in (o1, o2, o3):
            for x in out['data']:
                if x.get('note') == '상품 정보':                        # the model's own data, still there ...
                    self.assertFalse({'checkout_jwt', 'receipt', 'sig_seller'} & set(x), x)   # ... without pay keys
        self.assertEqual(o2['data'][0].get('checkout_jwt'), tok)          # ours first, inside data[:3]
        self.assertIn('checkouts', o3['data'][0])
        self.assertEqual((r1, r2, r3), ('nothing to pay', 'paid', 'nothing to pay'))
        self.assertEqual(cu.paid, [tok])

    def test_shape_mismatch_falls_back_to_the_marker(self):
        """Review I2: when the planned rewrite cannot run, the SDK answer goes as it was plus the marker, so an
        earlier checkout in the customer's last_data is not paid."""
        async def go():
            async with self.client() as c:
                cu = Customer(c)
                await cu.talk('nocha12', '배추김치 결제서 주세요')
                FORCE['mismatch'] = True
                try:
                    out = await cu.talk('nocha12', '다른 단위 u-0000aaaa2222 결제서 주세요', new_conversation=True)
                finally:
                    FORCE['mismatch'] = False
                return cu, out, cu.buy({'agent': 'nocha12'})
        cu, out, r = run(go())
        self.assertEqual(out['data'], [{'checkouts': [], 'cancelled': []}])
        self.assertNotRegex(out['agent_says'], r'eyJ')
        self.assertEqual(r, 'nothing to pay')

    # 11/30 01:44 181fcab7-2: the run issued B 3,016, then slept ("결제서 발급 요청에는 응답을 보냈습니다") with no reply;
    # the message was gone from the queue and the customer got the kit's busy answer 80 s later. A sleep while this
    # run's own message has an issued checkout and no reply is not slept once; the model replies (it sends, not us).
    def sleep_backs(self):
        p = ROOT / 'logs' / 'missed-messages.jsonl'
        rows = [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []
        return [r for r in rows if r.get('kind') == 'issued_then_sleep_back']

    def test_sleep_after_issue_without_reply_is_sent_back_once(self):
        n0, b0, w0 = len(ISSUED), len(self.sleep_backs()), ak.A2A_WAIT
        ak.A2A_WAIT = 20                                  # the kit's busy answer comes sooner here, nothing else changes

        async def go():
            async with self.client() as c:
                cu = Customer(c)
                return cu, await cu.talk('nocha12', '배추김치 2kg 결제서 주세요 발급후잠')
        try:
            cu, out = run(go())
        finally:
            ak.A2A_WAIT = w0
        self.assertEqual(len(ISSUED), n0 + 1)                             # one checkout, never a second
        self.assertEqual([d.get('checkout_jwt') for d in out.get('data', [])], [ISSUED[-1]])
        self.assertIn('배추김치 2kg B 결제서예요.', out['agent_says'])
        self.assertEqual(len(self.sleep_backs()), b0 + 1)
        self.assertEqual(cu.buy({'agent': 'nocha12'}), 'paid')

    def test_sleep_after_issue_is_sent_back_only_once(self):
        n0, b0, w0 = len(ISSUED), len(self.sleep_backs()), ak.A2A_WAIT
        ak.A2A_WAIT = 20

        async def go():
            async with self.client() as c:
                return await Customer(c).talk('nocha12', '배추김치 2kg 결제서 주세요 발급후잠 늘잠')
        try:
            out = run(go())
        finally:
            ak.A2A_WAIT = w0
        self.assertEqual(len(ISSUED), n0 + 1)
        self.assertEqual(len(self.sleep_backs()), b0 + 1)                 # the second sleep is slept: no loop
        self.assertNotIn('배추김치 2kg B 결제서예요.', out['agent_says'])

    def test_get_task_is_not_marked(self):
        """Review M5: only SendMessage answers get the marker (no GetTask polls in checkout-sends.jsonl)."""
        async def go():
            async with self.client() as c:
                cu = Customer(c)
                await cu.talk('nocha12', '안녕하세요')
                tid = cu.raw['result']['task']['id']
                r = await c.post('/', json={'jsonrpc': '2.0', 'id': 2, 'method': 'GetTask', 'params': {'id': tid}},
                                 headers={'A2A-Version': '1.0'})
                return r.json()
        res = run(go())
        task = res.get('result', {}).get('task') or res.get('result', {})
        self.assertTrue(task.get('id'), res)
        self.assertFalse([a for a in task.get('artifacts') or [] if a.get('name') == 'checkout'], res)

    def test_v03_binding_parts_have_kind(self):
        async def go():
            async with self.client() as c:
                msg = {'messageId': 'v03' + str(time.time()), 'role': 'user', 'kind': 'message',
                       'parts': [{'kind': 'text', 'text': '안녕하세요'}]}
                r = await c.post('/', json={'jsonrpc': '2.0', 'id': 1, 'method': 'message/send', 'params': {'message': msg}},
                                 timeout=60)
                return r.json()
        res = run(go())
        task = res['result'].get('task') or res['result']
        parts = [p for a in task.get('artifacts') or [] for p in a.get('parts', [])]
        self.assertTrue(parts and all(p.get('kind') == 'data' and 'checkout_jwt' not in p['data'] for p in parts), res)

    def test_errors_and_other_paths_untouched(self):
        async def go():
            async with self.client() as c:
                bad = await c.post('/', json={'jsonrpc': '2.0', 'id': 1, 'method': 'NoSuch', 'params': {}},
                                   headers={'A2A-Version': '1.0'})
                card = await c.get('/.well-known/agent-card.json')
                return bad, card
        bad, card = run(go())
        self.assertIn('error', bad.json())
        self.assertNotIn('artifacts', json.dumps(bad.json()))
        self.assertIn(card.status_code, (200, 404))
        if card.status_code == 200:
            self.assertNotIn('checkouts', card.text)


if __name__ == '__main__':
    unittest.main()
