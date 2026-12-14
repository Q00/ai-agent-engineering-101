"""carelines (CS): what an answer says first to a customer who has a care note: the promise kept, the apology, the refund.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx
_M_carelines = True
globals().setdefault('TESTING', [False])


def stock_grades(here):
    """12-12 (김동규, 형다희, 김준택: 'A등급으로 1개' over a B quote): every A/B grade on the shelf, not the first line's only."""
    n = {}
    for ln in here: n[ln['grade']] = n.get(ln['grade'], 0) + len(ln['units'])
    if len(n) == 1: g, k = next(iter(n.items())); return f'{g}등급으로 {k}개'
    return ', '.join(f'{g}등급 {n[g]}개' for g in sorted(n))


assert stock_grades([{'grade': 'A', 'units': [1]}, {'grade': 'B', 'units': [1, 2, 3]}]) == 'A등급 1개, B등급 3개'
assert stock_grades([{'grade': 'B', 'units': [1, 2]}]) == 'B등급으로 2개'


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())


_need('match', 'carenotes')
def josa(w, a='은', b='는'):
    """12-11 (diagnosis): '800g 내외은'. The particle after the last Hangul letter: a if it has a final consonant, else b;
    a word ending in no Hangul letter (a digit, a bracket) gets ' 건' first so the particle is always right."""
    w = str(w); h = [ch for ch in w if '가' <= ch <= '힣']
    if not h or not ('가' <= w.rstrip()[-1:] <= '힣'): return f'{w} 건{a}'
    return w + (a if (ord(h[-1]) - 0xAC00) % 28 else b)


assert josa('두부') == '두부는' and josa('취나물') == '취나물은' and josa('자반고등어 800g 내외') == '자반고등어 800g 내외는' and josa('쌀 2kg') == '쌀 2kg 건은'
assert josa('쌀 2kg', '을', '를') == '쌀 2kg 건을' and josa('세제', '을', '를') == '세제를' and josa('김치', '을', '를') == '김치를' and josa('된장', '을', '를') == '된장을'


def care_lines(who, notes, lines, next_open):
    """What the answer must say first to this customer, by code, one line per note."""
    nm, out = str(who).split('-')[0], []
    when = ''
    try: when = time.strftime(' 다음 도매 창은 %H:%M쯤입니다.', time.gmtime(float(next_open) + 9 * 3600)) if next_open else ''
    except Exception: pass
    last_lead = {}                                       # 12-11 16:29 유효숙-6df5: five lead notes of one SKU said the same line twice
    for n in notes:
        if n.get('kind') == 'lead': last_lead[n.get('sku')] = n
    notes = [n for n in notes if n.get('kind') != 'lead' or last_lead.get(n.get('sku')) is n]
    for n in notes:
        k = n.get('kind')
        if k == 'lead':
            here = [ln for ln in lines if ln['sku'] == n.get('sku') and ln['grade'] in ('A', 'B')]
            if here:
                t = f'{nm}님, 게시판에서 찾으시던 {n.get("wanted")} 건으로 글을 드렸던 아마-ZONE입니다. 안내드린 {n.get("item")}, 지금 {len(here[0]["units"])}개 있습니다.'
                if n.get('spec_gap'): t += f' 다만 찾으시던 규격과 다릅니다(찾으신 것 / 저희 것: {n["spec_gap"]}). 괜찮으시면 아래 견적을 보시고, 아니면 편하게 말씀해 주세요.'
            else:
                t = f'{nm}님, 게시판에서 안내드린 {josa(n.get("item"))} 그사이 다른 분께 팔렸습니다. 글을 보고 오셨는데 죄송합니다.{when}'
            out.append(t)
        elif k == 'staple':                              # only good news: said when an A/B unit of it is on the shelf
            here = [ln for ln in lines if ln['sku'] == n.get('sku') and ln['grade'] in ('A', 'B')]
            if here: out.append(f'{nm}님, 자주 찾으시는 {n.get("item")}, 지금 {stock_grades(here)} 있습니다.')
        elif k == 'refunded':
            out.append(f'{nm}님, 지난번 결제 문제로 받지 못하신 {int(n.get("amount") or 0):,}크레딧은 환불해 드렸습니다({refund_evidence(n)}). ' + (str(n['why'])[:120] if n.get('why') else '같은 대화의 이전 결제서가 다시 결제된 저희 쪽 문제였고 고쳤습니다.') + ' 불편을 드려 죄송합니다.')   # 12-06: the reason of this refund, not the 12-01 one
        elif k == 'payment_failed':
            out.append(f'{nm}님, 지난번 결제서 서명 문제로 결제가 안 되어 불편을 드렸습니다. 죄송합니다. 고쳤습니다. 이제 결제서는 하나만 드리니 buy에 가게 이름 아마-ZONE만 넣으시면 됩니다.')
        elif k == 'cert_doubt':
            out.append(f'{nm}님, 지난번 등급 확인이 헷갈리게 안내되어 죄송합니다. 등급은 결제서에 적혀 있고, 시장이 정산할 때 맞는지 확인해 기록합니다. 보증도 구매 후 24시간 드립니다.')
        elif k == 'price_higher':
            out.append(f'{nm}님, 지난번 저희 값이 다른 가게보다 높다고 하셨습니다. 오늘 값은 아래와 같고, 시세가 바뀌면 20분마다 따라갑니다.')
        elif k == 'coupon':                              # 12-04: the price-gap coupon, said once with its real amount and date
            if n.get('say'): out.append(f'{nm}님, ' + str(n['say'])[:200]); continue   # 12-06: the late-refund apology coupon says its own reason
            out.append(f'{nm}님, 지난번 {n.get("item") or "상품"} 가격이 부담되셨다니 죄송합니다. 다른 상품을 사실 때 {int(n.get("amount") or 0):,}크레딧을 빼 드리는 쿠폰을 넣어 두었습니다'
                       + time.strftime('(%m-%d까지, 1회). 결제서에 자동으로 반영됩니다.', time.gmtime(float(n.get('ts') or 0) + 7 * 86400 + 9 * 3600)))
        elif k == 'say':                                 # HQ's own words for one customer after a fault of ours (once: care_for marks it seen)
            out.append(f'{nm}님, ' + str(n.get('say'))[:200])
        elif k == 'correction':                          # we said we would bring in what the wholesale market does not carry
            out.append(f'{nm}님, 지난번 {josa(", ".join((n.get("wanted") or [])[:3]), "을", "를")} 들여올 품목으로 적어 두었다고 말씀드렸는데, 시장 도매에 들어오지 않는 품목이라 저희도 들여올 수 없습니다. 잘못 안내해 죄송합니다.')
        elif k == 'missing':
            got = [w for w in n.get('wanted') or [] if match_lines(w, [ln for ln in lines if ln['grade'] in ('A', 'B')])]
            if got: out.append(f'{nm}님, 지난번 찾으시던 {", ".join(got)}, 지금은 있습니다. 아래에 함께 적었습니다.')
            else:
                w = (n.get('wanted') or [])[:3]; gone = [x for x in w if in_catalog(x) is None]; rest = [x for x in w if x not in gone]
                if rest: out.append(f'{nm}님, 지난번 찾으시던 {josa(", ".join(rest))} 아직 들이지 못했습니다. 죄송합니다.{when}')
                if gone: out.append(f'{nm}님, 지난번 찾으시던 {josa(", ".join(gone))} 시장 도매에 들어오지 않는 품목이라 저희도 들여올 수 없습니다.')
    return list(dict.fromkeys(out))[:2]                 # the same sentence once


_c = care_lines('가나-1', [{'kind': 'refunded', 'amount': 4400, 'tx_hash': '0x' + 'a' * 64, 'why': '재고 부족으로 정산이 거절된 송금이었고 늦게 돌려드렸습니다.'},
                         {'kind': 'coupon', 'say': '다음 방문 첫 상품 5% 할인(최대 2,000크레딧)을 넣어 두었습니다.', 'amount': 2000, 'pct': 5}], [], None)
assert '재고 부족' in _c[0] and '이전 결제서' not in _c[0] and _c[1] == '가나님, 다음 방문 첫 상품 5% 할인(최대 2,000크레딧)을 넣어 두었습니다.', _c


_d = care_lines('유효숙-6df5', [{'kind': 'lead', 'sku': 'gx', 'item': '자반고등어 800g 내외', 'wanted': '생선', 'ts': t} for t in (1, 2, 3)], [], None)
assert len(_d) == 1 and '자반고등어 800g 내외는 그사이' in _d[0], _d


def run(args, kit):
    return {'ok': True, 'tool': 'carelines', 'has': ['care_lines']}
