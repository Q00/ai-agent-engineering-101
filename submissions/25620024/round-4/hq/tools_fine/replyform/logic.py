"""replyform (세일즈): step 3 of an answer: the reply in its fixed form.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx
_M_replyform = True
globals().setdefault('TESTING', [False])


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())


_need('quoteline', 'carenotes')
def compose(c):
    """What we owe this customer first, then the quote lines, what we do not have, a manager's sentence, how to pay."""
    t, now, args, lines, dry, next_open = c['t'], c['now'], c['args'], c['lines'], c['dry'], c['next_open']
    d, missing, options, body, any_event, vip = c['d'], c['missing'], c['options'], c['body'], c['any_event'], c['vip']
    nth, rpct, bought, epct, ename, clines, cnotes, cseen = c['nth'], c['rpct'], c['bought'], c['epct'], c['ename'], c['clines'], c['cnotes'], c['cseen']
    if missing:
        when = ''
        try: when = time.strftime(' 다음 도매 창은 %H:%M쯤입니다.', time.gmtime(float(next_open) + 9 * 3600)) if next_open else ''
        except Exception: when = ''
        body.append(f'- {", ".join(missing)}: 지금 재고에 없습니다.{when} 들여올 품목으로 적어 두었습니다.')
        if not dry: care_add(args.get('claimed_from'), {'ts': now, 'kind': 'missing', 'wanted': missing})
        try:
            if TESTING[0]: raise RuntimeError('test')
            with open('data/asks.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps({'ts': now, 'from': args.get('claimed_from'), 'missing': missing, 'text': t[:200]}, ensure_ascii=False) + '\n')
        except Exception:
            pass
    advice = str(d.get('advice') or '').strip()[:300]
    if not options and not missing:                      # nothing to quote: the manager's own words, or the shelf
        top = [ln for ln in lines if ln['grade'] in ('A', 'B')][:6]
        body = ['지금 드릴 수 있는 것:'] + ['- ' + line_text(ln['name'], ln['grade'], ln['units'][0]['hours'], ln['units'][0]['price']).replace(' · 결제서 드립니다', '') for ln in top] + ['원하시는 것을 말씀해 주시면 바로 결제서를 드립니다.']
    head = f'오픈 기념 특가 찬스: {nth}번째 구매 10% 할인 적용\n' if any(o['promo'] for o in options) else ''
    if rpct and options: head = f'다시 찾아 주셔서 감사합니다. 지난 구매 {bought}번, 단골 할인 {rpct}%를 넣었습니다.\n' + head
    if vip and options and not args.get('history'):
        who_ = str(args.get('claimed_from')).split('-')[0]
        head = (f'{who_}님, 늘 찾아 주셔서 고맙습니다.' + (' 게시판에 남겨 주신 이야기도 잘 읽었습니다.' if vip.get('review') else '')
                + ' 같은 상품 중 남은 기한이 가장 긴 것으로 골라 두었습니다.\n') + head
    if any_event: head = f'오늘은 {ename}입니다. {ename} 특가 {epct}%를 넣었습니다.\n' + head
    if clines:                                           # what we owe this customer comes first, by code, once
        head = '\n'.join(clines) + '\n' + head
        try:
            if not TESTING[0]:
                with open('data/care_seen.json', 'w', encoding='utf-8') as f:
                    f.write(json.dumps(sorted(cseen | {f'{args.get("claimed_from")}:{n.get("kind")}:{n.get("ts")}' for n in cnotes})[-800:]))
        except Exception: pass
    reply = head + '\n'.join(body) + ('\n' + advice if advice else '')
    if len(options) > 1: reply += f'\n결제서는 첫 상품({options[0]["name"][:18]}) 것을 먼저 드립니다. 결제하신 뒤 다음 상품 이름을 말씀해 주시면 그 결제서를 바로 드립니다.'
    if options: reply += f'\n등급 {options[0]["claim"]}은 결제서에 적혀 있고, 시장이 정산할 때 맞는지 확인해 기록합니다. 보증은 구매 후 {options[0]["warranty_hours"]}시간입니다.'   # 20:20: the longer note about the empty certificate field confused a customer
    if options: reply += '\n견적은 5분간 잡아 둡니다. 결제서(checkout_jwt)는 이 답장의 데이터에 그대로 들어 있습니다. 옮겨 적지 말고 buy에 가게 이름 아마-ZONE만 넣으시면 결제됩니다.'
    c['body'] = body
    return reply


def run(args, kit):
    return {'ok': True, 'tool': 'replyform', 'has': ['compose']}
