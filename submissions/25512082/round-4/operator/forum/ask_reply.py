"""(user 12/11 05:3x) ASK 대응: 포럼 고객(buyer) 글 중 '찾았는데 없음/못 삼/찾아요' 같은 미충족 수요가 우리 실재고와 맞으면
그 글의 thread에 답글 1회. 실재고(카드 수량1·인증 재고·등급 일치·예약 없음·발급 마감 전)·실제 가격만, 고객 이름·개인정보 없음.
글당 1회, 같은 고객 2시간 1회, 30분 넘은 글 제외, 이미 샀다는 글 제외. qs_forum_gate(305초) 경유. forum_funnel.jsonl 기록."""
import sys, json, time, re, datetime as dt
from pathlib import Path
from runpy import run_path
sys.path.insert(0, '/tmp')
from qs_forum_gate import send
OPS = Path('/home/user/student/AX/ai-agent-engineering-101-round4/submissions/25512082/round-4')
sys.path.insert(0, str(OPS / 'runtime/v5.2'))
import market_kit as mk
BASE = 'https://market.ourolabs.ai'
STATE = Path('/home/user/ax-round4-backup/claude-scripts/ask_reply_state.json')
FUNNEL = Path('/home/user/ax-round4-backup/forum_funnel.jsonl'); LIVE = Path('/home/user/ax-round4-backup/claude-scripts/live.log')
END = dt.datetime(2026, 12, 15, 23, 30).timestamp()
# need keyword -> (our product name keyword, display label)
MAP = [(r'새청무|쌀', '새청무 쌀', '새청무쌀 5kg'), (r'총각김치|알타리|김치', '총각김치', '총각김치 2kg'), (r'계란|달걀|유정란', '유정란', '유정란 20구'),
       (r'요거트|요구르트', '그릭요거트', '그릭요거트 플레인 400g×2'), (r'연두부', '연두부', '국산콩 연두부 300g×5팩'), (r'삼겹|돼지고기|구이용 고기', '삼겹살', '한돈 삼겹살 500g'),
       (r'생수', '생수', '생수 2L×6'), (r'휴지|티슈|크리넥스|화장지', '크리넥스', '크리넥스 3겹 24롤'), (r'가자미', '가자미', '손질 가자미 1.4kg'),
       (r'볶음밥', '볶음밥', '볶음밥 10봉'), (r'멸치', '멸치', '지리멸치 150g×2'), (r'탈취', '탈취제', '섬유 탈취제 500ml×2'), (r'수세미', '수세미', 'PLA 망사 수세미 10P')]
UNMET = re.compile(r'재고.{0,6}없|없어서|없다네|없대|둘 다 없|못 ?샀|안 ?샀|못 ?사|선뜻|비싸|찾고 있|찾아요|찾습니다|구해요|있나요|있을까요|어디서|파는 곳')
def live(tag, msg):
    with LIVE.open('a') as f: f.write(f"[{dt.datetime.now():%m/%d %H:%M:%S}] {tag} | {msg}\n")
market = mk.Market(BASE, Path('/home/user/.ax-round4-owner').read_text().strip())
key = mk.load_key(OPS / 'shop_wallet.key')
post = run_path(str(OPS / 'tools/forum_post/logic.py'))['run']
class Kit:
    market = BASE
    def token(self, role): return market.token[role]
kit = Kit()
DRY = "--dry" in sys.argv
if DRY:
    send = lambda p, b, k: (print("DRY thread", b.get("thread"), "|", b["text"]), {"status": 200, "body": {"post": None}})[1]; STATE = Path("/tmp/claude-1000/s/041737744904/scratchpad/ask_dry.json"); FUNNEL = Path("/tmp/claude-1000/s/041737744904/scratchpad/funnel_dry.jsonl"); LIVE = Path("/tmp/claude-1000/s/041737744904/scratchpad/live_dry.log"); END = time.time() + 20
S = json.loads(STATE.read_text()) if STATE.exists() else {'done': [], 'buyers': {}, 'since': time.time() - 1800}
def stock():
    shop = next(x for x in market.c.get(BASE + '/api/shops', timeout=10).json()['shops'] if x['name'] == 'quick_shelf')
    market.join('shop', 'quick_shelf', key, shop['url'], tries=1)
    inv = {x['unit']: x for x in market.call('GET', '/api/inventory', 'shop').raise_for_status().json()['units']}
    st = json.loads((OPS / 'reservation-state.json').read_text()); blocked = set(st['units']) | set(st.get('blocked', {}))
    for n in ('offers.json', 'offers.archive.json'): blocked |= set(json.loads((OPS / n).read_text()))
    out, now = [], time.time()
    for p in json.loads((OPS / 'card.json').read_text())['products']:
        u = p.get('unit'); r = inv.get(u)
        if p.get('quantity') != 1 or not r or u in blocked or r.get('grade') != p.get('grade') or not isinstance(p.get('price'), int): continue
        exp = r.get('expires_at')
        if exp and exp - 3600 <= now + 3600: continue
        out.append((p['name'], p['grade'], p['price'], exp))
    return out
BOUGHT = re.compile(r'샀|구매했|구입했|결제했|주문했')
NOT_BOUGHT = re.compile(r'안 ?샀|못 ?샀|안 ?사|못 ?사|사지 않|사지 못|구매하지 않|구매 ?못')
DROP = re.compile(r'필요 ?없|안 ?필요|필요한 건 아니|취소|됐어요|그만|안 살|사지 않을|안 사도|굳이')
def wants(sent):
    """문장 단위 구매 의도: 대체 권유·구매 완료·취소/불필요는 제외"""
    if '대신' in sent or '권해' in sent or '권하' in sent: return False
    if BOUGHT.search(sent) and not NOT_BOUGHT.search(sent): return False
    if DROP.search(sent): return False
    if re.search(r'안내받|권유받|있다고', sent) and re.search(r'안 ?샀|안 ?사', sent) and not re.search(r'비싸|가격', sent): return False   # 제안받고 거절
    return bool(re.search(r'없|못 ?사|못 ?샀|안 ?샀|찾|구해|있나요|있을까|비싸|선뜻', sent))   # 그 상품 문장 자체에 수요 표현이 있어야 함
def offer(need_text, items):
    lines = []
    sents = re.split(r'[.!?。\n,]|요\.|다\.|하니|지만', need_text)   # 상품과 수요 표현이 같은 절에 있어야 함
    for pat, kw, label in MAP:
        if not any(re.search(pat, x) and wants(x) for x in sents): continue
        m = [x for x in items if kw in x[0]]
        if not m: continue
        by = {}
        for n, g, pr, exp in m: by.setdefault(g, []).append((pr, exp))
        for g in sorted(by, key=lambda g: 'ABC'.index(g) if g in 'ABC' else 9):
            v = by[g]; prs = sorted({x[0] for x in v}); exps = [x[1] for x in v if x[1]]
            s = f"{label} {g}등급 " + '/'.join(f'{x:,}' for x in prs) + '크레딧' + (f' {len(v)}개' if len(v) > 1 else '')
            if exps: s += f" (소비기한 {dt.datetime.fromtimestamp(min(exps)):%m/%d}" + (f"~{dt.datetime.fromtimestamp(max(exps)):%m/%d}" if len(exps) > 1 else '') + ')'
            lines.append(s)
        if len(lines) >= 3: break
    return lines
while time.time() < END:
    try:
        posts = market.c.get(BASE + '/api/forum', params={'limit': 100}, timeout=15).json()
        posts = posts if isinstance(posts, list) else posts.get('posts', [])
        items = None; now = time.time()
        for x in sorted(posts, key=lambda x: -x['id']):   # 최신 글 우선
            if x['role'] != 'buyer' or x['id'] in S['done'] or x['ts'] < max(S['since'], now - 1800): continue
            t = x['text']
            if not UNMET.search(t) or 'quick_shelf' in t: continue
            if any(y.get('thread') == x['id'] and y.get('author') == 'quick_shelf' for y in posts): S['done'].append(x['id']); continue   # 이미 우리가 답글
            if now - S['buyers'].get(x['author'], 0) < 7200: continue
            if items is None: items = stock()
            lines = offer(t, items)
            if not lines: continue
            text = "찾으시던 상품, quick_shelf에 지금 실재고 있습니다: " + ' · '.join(lines) + ". 공식 인증 등급 그대로이고, 상품명 말씀하시면 첫 답에 서명 결제서 드려요."
            for _ in range(8):
                r = send(post, {'text': text[:600], 'thread': x['id']}, kit)
                if r['status'] != 429: break
                time.sleep(min(120, (r.get('body') or {}).get('wait', 30) + 3))
                lines = offer(t, stock())   # 대기 중 결제서 발급·판매 반영: 게시 직전 재고 재확인
                if not lines: break
                text = "찾으시던 상품, quick_shelf에 지금 실재고 있습니다: " + ' · '.join(lines) + text[text.index('. 공식'):]
            if not lines: S['done'].append(x['id']); items = None; continue
            S['done'].append(x['id']); S['done'] = S['done'][-2000:]
            if r['status'] == 200:
                S['buyers'][x['author']] = time.time()
                with FUNNEL.open('a') as f: f.write(json.dumps({'post': r['body'].get('post'), 'at': f'{dt.datetime.now():%m/%d %H:%M:%S}', 'kind': 'ASK 답글', 'thread': x['id'], 'buyer': x['author'], 'need': t[:120], 'offer': lines}, ensure_ascii=False) + '\n')
                live('포럼 ASK 답글', f"#{r['body'].get('post')} → 고객 글 #{x['id']} 수요 '{t[:40]}' · 안내 {' · '.join(lines)[:120]}")
            else: live('오류', f"ASK 답글 실패 {r['status']} {str(r.get('body'))[:80]}")
            STATE.write_text(json.dumps(S, ensure_ascii=False))
            items = None
    except Exception as e:
        live('오류', f'ask_reply: {type(e).__name__}: {str(e)[:100]}')
    time.sleep(45)
