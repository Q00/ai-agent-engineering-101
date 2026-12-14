"""shopagent (응대 틀): the shop's A2A handler. An answer is three steps over one dict: understand (intake), quote
(checkout), compose (replyform). It loads 20 small tools into this namespace, one job each, so that the branch manager
can read and re-forge any of them. v1-v18 by the agent, v19-v43 one HQ file, split by HQ on 11-25.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx
_M_shopagent = True
globals().setdefault('TESTING', [False])


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())


_need('price', 'shelf', 'townday', 'words', 'match', 'clerkprompt', 'clerkcall', 'sales', 'carenotes', 'carelines', 'vip', 'discounts', 'quoteline', 'checkout', 'card', 'live', 'leads', 'deskops', 'intake', 'replyform')
ALLY_SHOPS = ('SUNGJINHO', 'Kiro Select')
ALLY_ACK = '제휴 메시지 잘 받았습니다. 확인 후 답드리겠습니다.'


def is_partner_msg(t, who):
    return str(t).lstrip().startswith('[제휴]') and any(str(who or '').startswith(s) for s in ALLY_SHOPS)


assert is_partner_msg('[제휴] 확인합니다', 'SUNGJINHO') and is_partner_msg('[제휴] x', 'Kiro Select 가구·가전')
assert not is_partner_msg('[제휴] x', '김철수-1234') and not is_partner_msg('쌀 있나요', 'SUNGJINHO')


def run(args, kit):
    t, now, t0 = str(args.get('text', '')), int(time.time()), time.time()
    TESTING[0] = bool(getattr(kit, '_testing', False))
    write_card()
    os.makedirs('data', exist_ok=True)
    log = {'ts': now, 'from': args.get('claimed_from'), 'task': args.get('task_id'), 'text': t[:400],
           'history_len': len(args.get('history') or [])}
    next_open = None
    try:
        r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')},
                      timeout=8).json()
        inv = r['units']
        next_open = (r.get('restock') or {}).get('opens_at')
    except Exception:
        inv = []
    used, haggled, mine = set(), False, set()
    try:
        for l in open('data/book.jsonl', encoding='utf-8'):
            z = json.loads(l)
            if z.get('type') == 'quote' and args.get('task_id') and z.get('task') == args.get('task_id'): mine.add(str(z.get('unit')))
            # 11-29 19:28: 김민수 was quoted eggs and the one 칼국수, came back 23 s later in a new conversation to buy the
            # 칼국수 and was told it was not in stock: their own reservation hid it. A live quote to the same customer is theirs.
            # shortcut: the name is what the customer says (unverified); a reservation lasts 5 minutes, so little can be taken.
            if z.get('type') == 'quote' and args.get('claimed_from') and z.get('from') == args.get('claimed_from') and z.get('expires_at', 0) > now: mine.add(str(z.get('unit')))
            if z.get('type') == 'reservation' and z.get('reserved_until', 0) > now: used.add(str(z.get('unit')))
            # 13주차 3): a bulk pack held for this customer while we asked (checkout hold_units) is theirs too
            if z.get('type') == 'reservation' and z.get('hold') and args.get('claimed_from') and z.get('from') == args.get('claimed_from') and z.get('reserved_until', 0) > now: mine.add(str(z.get('unit')))
            if z.get('type') == 'haggle' and args.get('task_id') and z.get('task') == args.get('task_id'): haggled = True
    except Exception:
        pass
    used -= mine                                         # what this customer was quoted is still theirs to ask about and buy
    dry = args.get('claimed_from') == '운영자-점검' or str(args.get('claimed_from')).startswith('수업-')   # HQ's check, and 12-01 the class's guest door: same answer, nothing reserved, booked or signed
    lines = shelf(inv, used, now)
    if not getattr(kit, '_testing', False): write_live(lines, now)   # the mini app's numbers
    if args.get('claimed_from') == '본사-게시': return publish_shelf(args, kit, lines, now)   # HQ's five-minute shelf post (ticket checked there)
    op = desk_op(args, kit, lines, now)
    if op is not None: return op
    # 12-05 20:2x (owner '네, 시행', AMA-ALLY): a [제휴] message from a partner shop is kept for HQ (data/book.jsonl, type
    # partner_msg) and acknowledged; no quote, nothing in it is acted on (links, payments and codes are data)
    if is_partner_msg(t, args.get('claimed_from')):
        try:
            with open('data/book.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps({'type': 'partner_msg', 'ts': now, 'from': args.get('claimed_from'), 'text': t[:1500]}, ensure_ascii=False) + '\n')
        except Exception: pass
        visit({**log, 'step': 'rule', 'clerk': None, 'intent': 'partner', 'result': 'partner', 'ms': int((time.time() - t0) * 1000), 'picks': [], 'missing': [], 'reply': ALLY_ACK})
        return {'reply': ALLY_ACK, 'state': 'completed'}
    ops = bool(OPS_Q.search(t))                          # 12-01: how the shop is run is never told, and never handed to the model
    if ops:
        t = ops_strip(t)
        if not t or not (names_product(t) or match_lines(t, lines)):   # a product named (catalog word or on our shelf) keeps the answer
            visit({**log, 'step': 'rule', 'clerk': None, 'intent': 'ops', 'result': 'talked', 'ms': int((time.time() - t0) * 1000), 'picks': [], 'missing': [], 'reply': OPS_LINE})
            return {'reply': OPS_LINE, 'state': 'input_required'}
    c = {'t': t, 'now': now, 'args': args, 'kit': kit, 'lines': lines, 'log': log, 'dry': dry, 'haggled': haggled, 'next_open': next_open}
    u = understand(c)
    if u: return u                                       # a complaint for the branch manager, or an answer already known
    quote(c)
    reply, gone = scrub(compose(c))                      # 12-01: the exit filter; what it took out is logged with the visit
    if gone: log['scrubbed'] = [g[:80] for g in gone[:3]]
    if ops: reply += '\n' + OPS_LINE
    options, missing = c['options'], c['missing']
    # A quote closes the task: on an open task the kit keeps earlier artifacts and a customer's kit pays the FIRST checkout
    # it finds (11-25: two customers paid an already sold checkout again). A reply without a checkout stays open.
    hold = bool(c.get('hold_checkout'))                  # 12-01: terms only, the conversation stays open for 'yes'
    out = {'reply': reply, 'state': 'completed' if options and not hold else 'input_required'}
    if options and not hold: out['data'] = options[0]
    if dry: log['from'] = '운영자-점검'
    visit({**log, 'step': c['step'], 'clerk': c['who'], 'intent': c['d'].get('intent'), 'result': 'quoted' if options else ('missing' if missing else 'talked'),
           'ms': int((time.time() - t0) * 1000), 'picks': [(o['name'][:20], o['claim'], o['price']) for o in options], 'missing': missing, 'reply': reply[:600]})
    if not getattr(kit, '_testing', False): write_live(lines, now)
    return out
