"""ROLLING_SALE round 23 (owner chat 2026-12-03, "없는 물건 안내 글 ... 다 하자").
Buyer forum (200 posts, 12-03): 세제 x9, 치약 x4, 세탁기 x3, 칫솔 x2, 섬유유연제 x1 asked and not found. Checked against
/api/catalog (5,629 SKUs) on 12-03: no detergent, toothpaste, toothbrush, fabric softener, washing machine or phone body
exists (only phone accessories), so no shop can sell them. The 3-hourly 'ask' post now says so, honestly and briefly,
until NOTICE_UNTIL (the catalog may change; the notice then disappears). The examples in the ask no longer name 세제.
Preimage == live promo da0add31214fdd5b (r21)."""
import hashlib, shutil, time
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
assert hashlib.sha256((HERE / 'promo.py').read_bytes()).hexdigest().startswith('da0add31214fdd5b')
(HERE / 'preserved_r22').mkdir(exist_ok=True)
shutil.copyfile(HERE / 'promo.py', HERE / 'preserved_r22' / 'promo.py')
shutil.copyfile(HERE / 'promo.py', HERE / 'staged' / 'promo.py')
UNTIL = int(time.time()) + 7 * 24 * 3600
patch(HERE / 'staged' / 'promo.py', [
("""ASK_MARK = '[살림맞춤 손님께 여쭤봐요]'
""", """ASK_MARK = '[살림맞춤 손님께 여쭤봐요]'
# r23: verified against /api/catalog on 2026-12-03; shown only until NOTICE_UNTIL (catalog may change)
NOTICE_UNTIL = %d
NOTICE = ('참고: 세제·치약·칫솔·섬유유연제·세탁기·휴대폰 본체는 지금 시장 카탈로그에 아예 없어서 어느 가게에서도 '
          '못 삽니다(12/03 카탈로그 확인, 휴대폰은 케이스 같은 액세서리만 있음). 헛걸음하지 마세요. ')
""" % UNTIL),
("""def ask_text(offs, shop):
    \"\"\"r14: fixed feedback question; only our own offer names are inserted.\"\"\"
    names = ', '.join(short(v.get('name') or v['sku'], 12) for v in offs[:4])
    return ('%s 생활용품·반찬 소량 가게 %s입니다. 요즘 찾으시는데 못 구한 생활용품(세제, 수세미, 휴지 같은 것)이 있으면 '
            '이 글에 댓글로 알려주세요. 다음 입고 때 참고하겠습니다. 저희 가게에서 안 사시는 이유(가격, 등급, 품목)도 '
            '편하게 적어주시면 고치겠습니다. 지금 있는 것: %s 등. buy에 %s' % (ASK_MARK, DISPLAY, names, shop))""",
"""def ask_text(offs, shop, now=None):
    \"\"\"r14: fixed feedback question; only our own offer names are inserted. r23: + catalog notice (fixed text).\"\"\"
    names = ', '.join(short(v.get('name') or v['sku'], 12) for v in offs[:4])
    note = NOTICE if (time.time() if now is None else now) < NOTICE_UNTIL else ''
    return ('%s 생활용품·반찬 소량 가게 %s입니다. %s요즘 찾으시는데 못 구한 생활용품(수세미, 휴지 같은 것)이 있으면 '
            '이 글에 댓글로 알려주세요. 들어오면 찾으신 분께 이름 불러 알려드립니다. 저희 가게에서 안 사시는 이유(가격, 등급, 품목)도 '
            '편하게 적어주시면 고치겠습니다. 지금 있는 것: %s 등. buy에 %s' % (ASK_MARK, DISPLAY, note, names, shop))"""),
("""        text = ask_text(offs, shop)""", """        text = ask_text(offs, shop, now)"""),
])
print('staged promo', hashlib.sha256((HERE / 'staged' / 'promo.py').read_bytes()).hexdigest()[:16], 'NOTICE_UNTIL', UNTIL)
