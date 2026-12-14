"""quoteline (세일즈): the line a customer reads for a quote: name, certified grade, shelf life, price, and the notes.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx
_M_quoteline = True
globals().setdefault('TESTING', [False])


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())



def line_text(name, grade, hours, price, note=''):
    """Step 3. The one fixed form of a quote line."""
    rem = '남은 기한 정보 없음' if hours is None else f'남은 기한 {hours}시간(약 {hours / 24:.1f}일)'
    return f'{name} · 시장 인증 {grade}등급 · {rem} · {int(price):,}크레딧 · 결제서 드립니다{note}'



def quote_line(c, k, ln, u, price, took):
    """The quote line of pick k, with what applies to it (C grade, clearance, discounts) said in words."""
    note = ''
    if ln['grade'] == 'C': note += ' (A·B등급은 지금 없어 C등급으로 안내드립니다. 기한이 짧습니다)' if not any(
        x['sku'] == ln['sku'] and x['grade'] in ('A', 'B') for x in c['lines']) else ' (C등급: 기한이 짧은 대신 쌉니다)'
    if u.get('clear'): note += ' (기한 임박 떨이: 오늘 드실 분께 크게 내린 가격입니다)'   # 12-01: no word about cost
    if took.get('bundle'): note += ' · A·B와 같이 사셔서 15% 할인 적용'
    if took['promo']: note += ' · 오픈 기념 10% 할인 적용'
    if took['haggle']: note += f' · 흥정 {c["pct"]:g}% 적용'
    elif c.get('pct'): note += ' · 지금 드릴 수 있는 가장 좋은 가격입니다'   # 12-01: '하한' told how prices are made   # a discount is said only when the checkout carries it
    if took['regular']: note += f' · 단골 {c["rpct"]}% 할인 적용'
    if took['event']: note += f' · {c["ename"]} 특가 {c["epct"]}% 적용'
    line = line_text(ln['name'], ln['grade'], u['hours'], price, f' · 지금 재고 {len(ln["units"])}개' + note)
    return line if not k else line.replace(' · 결제서 드립니다', ' · 5분간 잡아 두었습니다')


def run(args, kit):
    try: return {'ok': True, 'line': line_text(str(args['name']), str(args['grade']), args.get('hours'), int(args['price']))}
    except (KeyError, ValueError, TypeError): return {'ok': False, 'error': 'name, grade, price'}
# 12-01: retest after golden_ops (the old golden still wanted the floor wording)
