"""(user 12/11 05시 A) 포럼 한 줄 가격표 20분 주기. 실재고(카드 수량 1·공식 인증 재고·등급 일치·예약 없음·발급 마감 전)만,
신규 입고·고수익 상품 우선, 개인정보 없음. 기존 qs_forum_gate(305초 간격) 경유. 게시마다 forum_funnel.jsonl 기록."""
import sys, json, time, datetime as dt
from pathlib import Path
from runpy import run_path
sys.path.insert(0, '/tmp')
from qs_forum_gate import send
OPS = Path('/home/user/student/AX/ai-agent-engineering-101-round4/submissions/25512082/round-4')
sys.path.insert(0, str(OPS / 'runtime/v5.2'))
import market_kit as mk
BASE = 'https://market.ourolabs.ai'
FUNNEL = Path('/home/user/ax-round4-backup/forum_funnel.jsonl'); LIVE = Path('/home/user/ax-round4-backup/claude-scripts/live.log')
INTERVAL = 10 * 60;   # (user 12/11 06:3x) 10분 시험 확대
END = dt.datetime(2026, 12, 15, 23, 30).timestamp()
SHORT = [('새청무 쌀', '새청무쌀 5kg'), ('씻어나온쌀', '씻어나온쌀 5kg'), ('총각김치', '총각김치 2kg'), ('유정란', '유정란 20구'), ('구운계란', '구운계란 30구'),
         ('연두부', '국산콩 연두부 300g×5'), ('그릭요거트', '그릭요거트 400g×2'), ('삼겹살', '한돈 삼겹살 500g'), ('생수', '생수 2L×6'), ('가자미', '손질 가자미 1.4kg'),
         ('새우5', '볶음밥 10봉(새우·낙지)'), ('햄야채볶음밥', '햄야채볶음밥 10봉'), ('멸치', '지리멸치 150g×2'), ('크리넥스', '크리넥스 3겹 24롤'),
         ('탈취제', '섬유 탈취제 500ml×2'), ('수세미', 'PLA 망사 수세미 10P'), ('케이블', 'PD 25W C타입 케이블 2M×2')]
PRIO = ['새청무쌀 5kg', '총각김치 2kg', '유정란 20구', '손질 가자미 1.4kg', '그릭요거트 400g×2', '국산콩 연두부 300g×5', '한돈 삼겹살 500g', '생수 2L×6', '볶음밥 10봉(새우·낙지)', '씻어나온쌀 5kg']
def short(n): return next((s for k, s in SHORT if k in n), n[:14])
def live(tag, msg):
    with LIVE.open('a') as f: f.write(f"[{dt.datetime.now():%m/%d %H:%M:%S}] {tag} | {msg}\n")
market = mk.Market(BASE, Path('/home/user/.ax-round4-owner').read_text().strip())
key = mk.load_key(OPS / 'shop_wallet.key')
post = run_path(str(OPS / 'tools/forum_post/logic.py'))['run']
class Kit:
    market = BASE
    def token(self, role): return market.token[role]
kit = Kit()
def text_now():
    shop = next(x for x in market.c.get(BASE + '/api/shops', timeout=10).json()['shops'] if x['name'] == 'quick_shelf')
    market.join('shop', 'quick_shelf', key, shop['url'], tries=1)
    inv = {x['unit']: x for x in market.call('GET', '/api/inventory', 'shop').raise_for_status().json()['units']}
    st = json.loads((OPS / 'reservation-state.json').read_text()); blocked = set(st['units']) | set(st.get('blocked', {}))
    for n in ('offers.json', 'offers.archive.json'): blocked |= set(json.loads((OPS / n).read_text()))
    groups, newest, now = {}, {}, time.time()
    for p in json.loads((OPS / 'card.json').read_text())['products']:
        u = p.get('unit'); r = inv.get(u)
        if p.get('quantity') != 1 or not r or u in blocked or r.get('grade') != p.get('grade') or not isinstance(p.get('price'), int): continue
        if r.get('expires_at') and r['expires_at'] - 3600 <= now + 600: continue
        k = (short(p['name']), p['grade']); groups.setdefault(k, []).append(p['price'])
        newest[k] = max(newest.get(k, 0), r.get('acquired_at') or 0)
    if not groups: return None
    order = sorted(groups, key=lambda k: (k[1] != 'B' and k[1] != 'A', PRIO.index(k[0]) if k[0] in PRIO else 99, k[1]))
    parts = []
    for k in order:
        pr = sorted(set(groups[k])); n = len(groups[k])
        parts.append(f"{k[0]} {k[1]} " + '/'.join(f'{x:,}' for x in pr) + (f' ({n}개)' if n > 1 else ''))
    return f"[quick_shelf {dt.datetime.now():%H:%M}] " + ' · '.join(parts) + " — 공식 인증 실재고, 상품명 말씀하시면 첫 답에 서명 결제서 드려요"
if "--dry" in sys.argv: print(text_now()); sys.exit()
while time.time() < END:
    t0 = time.time()
    try:
        text = text_now()
        try:   # 1시간 재고 안내 글과 겹치지 않게: 그 글 예정 시각 ±5분이면 이번 차례 건너뜀
            nx = json.loads(Path('/home/user/student/AX/quick_shelf_forum_promo_state.json').read_text()).get('next_at') or 0
            if abs(nx - time.time()) < 300 or abs(nx - 3600 - time.time()) < 300: text = None
        except Exception: pass
        if text:
            for _ in range(8):
                r = send(post, {'text': text[:900]}, kit)
                if r['status'] != 429: break
                time.sleep(min(120, (r.get('body') or {}).get('wait', 30) + 3))
            if r['status'] == 200:
                pid = r['body'].get('post')
                with FUNNEL.open('a') as f: f.write(json.dumps({'post': pid, 'at': f'{dt.datetime.now():%m/%d %H:%M:%S}', 'kind': '20분 가격표', 'text': text[:400]}, ensure_ascii=False) + '\n')
                live('포럼 가격표', f'#{pid} 게시 · {text[:120]}')
            else: live('오류', f"포럼 가격표 게시 실패 {r['status']} {str(r.get('body'))[:80]}")
    except Exception as e:
        live('오류', f'forum20: {type(e).__name__}: {str(e)[:100]}')
    time.sleep(max(60, INTERVAL - (time.time() - t0)))
