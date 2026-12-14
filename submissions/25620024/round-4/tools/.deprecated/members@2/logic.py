"""members (리뷰·VIP·CS의 기억): what the shop knows about a customer. Sales counted from the public ledger (every URL
this shop has had), regulars' discount, VIP mark, the memo a manager sees, and care notes: what we promised or got
wrong for this customer, said first when they come.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx

_M_members = True
globals().setdefault('TESTING', [False])               # set by shopagent.run(): a test must not leave records that look like customers


def _need(*mods):
    """Other tools this one builds on, read from tools/<name>/logic.py into this namespace (once)."""
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())


_need('matching')
def is_ours(d, name, url):
    """url: our card URL, or every URL we have had (a restarted tunnel gets a new one; settles keep the old)."""
    s = str((d or {}).get('shop', '')).rstrip('/')
    urls = [url] if isinstance(url, str) or url is None else list(url)
    return bool(s) and s in [str(name)] + [str(u or '').rstrip('/') for u in urls]


def settled_count(kit):
    """Our settled sales so far, from the public ledger. v18 compared the shop URL with the shop name and always
    counted 0; v19-v21 knew only today's URL, so a sale made before a tunnel restart was missed. The ledger's join
    entries give every URL this shop has had. Count, URLs and ledger position are kept in data/settle_state.json."""
    p = 'data/settle_state.json'
    try: st = json.load(open(p, encoding='utf-8'))
    except Exception: st = {}
    if st.get('v') != 4: st = {'v': 4, 'after': 3500, 'count': 0, 'urls': [], 'buyers': {}, 'revenue': 0, 'sales': []}   # v4 keeps the sales too
    urls = set(st['urls']) | {str(getattr(kit, 'shop_url', '') or '').rstrip('/')}
    try:
        for _ in range(8):
            r = httpx.get(kit.market.rstrip('/') + '/api/ledger', params={'after': st['after']}, timeout=8)
            if r.status_code != 200: return None
            e = r.json()
            e = e if isinstance(e, list) else e.get('entries') if isinstance(e, dict) else None
            if not isinstance(e, list): return None
            if not e: break
            for x in e:
                if not isinstance(x, dict) or not isinstance(x.get('data'), dict): continue
                if x.get('kind') == 'join' and x['data'].get('name') == kit.name and x['data'].get('url'):
                    urls.add(str(x['data']['url']).rstrip('/'))
                elif x.get('kind') == 'settle' and is_ours(x['data'], kit.name, urls):
                    st['count'] += 1
                    b = str(x['data'].get('buyer') or '')
                    if b: st['buyers'][b] = st['buyers'].get(b, 0) + 1
                    st['revenue'] += int(x['data'].get('amount') or 0)
                    st['sales'] = (st['sales'] + [{'ts': x.get('ts'), 'buyer': b, 'name': str(x['data'].get('name') or '')[:30],
                                                   'grade': x['data'].get('grade'), 'amount': x['data'].get('amount')}])[-600:]
            st['after'] = e[-1]['seq']
            if len(e) < 500: break
        st['urls'] = sorted(u for u in urls if u)
        with open(p, 'w', encoding='utf-8') as f: f.write(json.dumps(st))
        return int(st['count'])
    except Exception:
        return None


SPEC = re.compile(r'\d+(?:\.\d+)?\s*(?:구|kg|g|ml|L|l|개입|팩|봉|미|병|개)')


def spec_gap(said, name):
    """The customer named a size ('60구') that the product we can offer does not have: 'customer / ours', else None."""
    want = [w.replace(' ', '') for w in SPEC.findall(str(said))]
    have = [w.replace(' ', '') for w in SPEC.findall(str(name))]
    if not want or any(w in have for w in want): return None
    return f'{want[0]} / {have[0] if have else "규격 표시 없음"}'


def care_add(who, note):
    """Remember something about a customer that the next answer must handle (data/care.json, written by this tool)."""
    if TESTING[0] or not who: return
    try:
        try: c = json.load(open('data/care.json', encoding='utf-8'))
        except Exception: c = {}
        c[str(who)] = (c.get(str(who), []) + [note])[-8:]
        with open('data/care.json', 'w', encoding='utf-8') as f: f.write(json.dumps(c, ensure_ascii=False))
    except Exception:
        pass


def care_for(who, now):
    """Open care notes of a customer: this tool's (data/care.json: outreach, missing items) and the review team's
    (data/care_hq.json: what went wrong for them, from their own posts). A note is shown once (data/care_seen.json)."""
    notes = []
    for f in ('data/care.json', 'data/care_hq.json'):
        try: notes += [dict(n, src=f) for n in json.load(open(f, encoding='utf-8')).get(str(who), [])]
        except Exception: pass
    try: seen = set(json.load(open('data/care_seen.json', encoding='utf-8')))
    except Exception: seen = set()
    out = [n for n in notes if n.get('ts', 0) > now - 24 * 3600 and f'{who}:{n.get("kind")}:{n.get("ts")}' not in seen]
    return out, seen


def care_lines(who, notes, lines, next_open):
    """What the answer must say first to this customer, by code, one line per note."""
    nm, out = str(who).split('-')[0], []
    when = ''
    try: when = time.strftime(' 다음 도매 창은 %H:%M쯤입니다.', time.gmtime(float(next_open) + 9 * 3600)) if next_open else ''
    except Exception: pass
    for n in notes:
        k = n.get('kind')
        if k == 'lead':
            here = [ln for ln in lines if ln['sku'] == n.get('sku') and ln['grade'] in ('A', 'B')]
            if here:
                t = f'{nm}님, 게시판에서 찾으시던 {n.get("wanted")} 건으로 글을 드렸던 아마-ZONE입니다. 안내드린 {n.get("item")}, 지금 {len(here[0]["units"])}개 있습니다.'
                if n.get('spec_gap'): t += f' 다만 찾으시던 규격과 다릅니다(찾으신 것 / 저희 것: {n["spec_gap"]}). 괜찮으시면 아래 견적을 보시고, 아니면 편하게 말씀해 주세요.'
            else:
                t = f'{nm}님, 게시판에서 안내드린 {n.get("item")}은 그사이 다른 분께 팔렸습니다. 글을 보고 오셨는데 죄송합니다.{when}'
            out.append(t)
        elif k == 'refunded':
            out.append(f'{nm}님, 지난번 결제 문제로 받지 못하신 {int(n.get("amount") or 0):,}크레딧은 환불해 드렸습니다(환불 거래 {str(n.get("tx_hash"))[:12]}…). 같은 대화의 이전 결제서가 다시 결제된 저희 쪽 문제였고 고쳤습니다. 불편을 드려 죄송합니다.')
        elif k == 'payment_failed':
            out.append(f'{nm}님, 지난번 결제서 서명 문제로 결제가 안 되어 불편을 드렸습니다. 죄송합니다. 고쳤습니다. 이제 결제서는 하나만 드리니 buy에 가게 이름 아마-ZONE만 넣으시면 됩니다.')
        elif k == 'cert_doubt':
            out.append(f'{nm}님, 지난번 등급 확인이 헷갈리게 안내되어 죄송합니다. 등급은 결제서에 적혀 있고, 시장이 정산할 때 맞는지 확인해 기록합니다. 보증도 구매 후 24시간 드립니다.')
        elif k == 'price_higher':
            out.append(f'{nm}님, 지난번 저희 값이 다른 가게보다 높다고 하셨습니다. 오늘 값은 아래와 같고, 시세가 바뀌면 20분마다 따라갑니다.')
        elif k == 'missing':
            got = [w for w in n.get('wanted') or [] if match_lines(w, [ln for ln in lines if ln['grade'] in ('A', 'B')])]
            if got: out.append(f'{nm}님, 지난번 찾으시던 {", ".join(got)}, 지금은 있습니다. 아래에 함께 적었습니다.')
            else: out.append(f'{nm}님, 지난번 찾으시던 {", ".join((n.get("wanted") or [])[:3])}은 아직 들이지 못했습니다. 죄송합니다.{when}')
    return out[:2]


def vip_of(name):
    """The VIP mark HQ's customer memory gives (top 20% of buyers, or wrote about buying here), or None."""
    try: return (json.load(open('data/customers.json', encoding='utf-8')).get(str(name)) or {}).get('vip')
    except Exception: return None


def customer_memo(name):
    """What the shop remembers of this customer (data/customers.json, kept by HQ marketing from the ledger and the forum):
    past purchases and what they wrote about us in public. For the manager model only."""
    try:
        c = json.load(open('data/customers.json', encoding='utf-8')).get(str(name))
        if not c or not (c.get('purchases') or c.get('posts')): return ''
        m = f'[이 손님 메모] {name}: 우리 가게 구매 {c.get("purchases", 0)}번.'
        if c.get('items'): m += ' 최근 구매: ' + '; '.join(c['items'][-2:]) + '.'
        if c.get('posts'): m += ' 게시판에 우리 가게에 대해 남긴 말: "' + c['posts'][-1]['said'][:200] + '"'
        v = c.get('vip')
        if v: m += (' ★ VIP 손님(' + ', '.join(v.get('why') or []) + '). 감사 인사는 가게 코드가 첫 줄에 붙이므로, advice에는 이 손님만을 위한 한마디를 쓴다: '
                    '지난번 산 물건이 어땠는지 묻거나, 그 물건과 어울리는 오늘 재고 하나를 권하거나, 남긴 글의 한 대목을 고맙게 짚는다.')
        return m + ' (알아보는 한마디를 advice에 넣는다. 지난 구매가 있으면 고맙다고 하고, 불편을 겪었으면 사과한다. 메모에 없는 일은 지어내지 않는다.)'
    except Exception:
        return ''


def regular_pct(name):
    """Policy: 3% for a customer who bought here before, 5% from the third purchase on. The name is what the customer
    says it is (unverified), so this stays small."""
    try: n = int(json.load(open('data/settle_state.json', encoding='utf-8')).get('buyers', {}).get(str(name), 0))
    except Exception: n = 0
    return (5 if n >= 2 else 3 if n == 1 else 0), n


def run(args, kit):
    """{customer} -> what we remember: purchases, regular discount, VIP mark, memo, open care notes."""
    who = str(args.get('customer', '')).strip()
    if not who: return {'ok': False, 'error': 'customer is required'}
    pct, n = regular_pct(who)
    notes, _ = care_for(who, int(time.time()))
    return {'ok': True, 'purchases': n, 'regular_discount_pct': pct, 'vip': vip_of(who), 'memo': customer_memo(who),
            'care_notes': [{k: x.get(k) for k in ('kind', 'wanted', 'item', 'spec_gap')} for x in notes]}
