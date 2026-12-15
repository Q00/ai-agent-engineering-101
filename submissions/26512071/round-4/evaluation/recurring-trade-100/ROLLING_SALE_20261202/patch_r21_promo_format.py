"""ROLLING_SALE round 21 (owner chat 2026-12-03 "홍보 글 형식도 상위 가게처럼 바꿔줘").
Public forum benchmark: top shops (아마-ZONE, seochanit, morethanwhatiwant ...) post a NUMBERED list, one item per line,
"name · grade · hours left · price", and close with "번호/품목명만 말씀하시면 첫 답에 결제서". Buyer posts mention 결제서
27/52 and 등급 26/52. Our stock post was one long ' · '-joined line with the expiry date only.
Change (staged promo.stock_text only): header line, then "N) name · X등급 · 남은 H시간 (or 기한 없는 생활용품) · P크레딧"
per offer, then one closing line (order by number or name -> signed checkout in the first answer, grade written in it,
buy에 shop). The r18 '원가 판매 중' lead stays inside the same window. Text still comes ONLY from the verified open sale
phase offers + authenticated inventory expiry (no invented demand names or claims). Preimage == live 578e280f11788098."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
LIVE, ST = HERE / 'promo.py', HERE / 'staged' / 'promo.py'
assert hashlib.sha256(LIVE.read_bytes()).hexdigest().startswith('578e280f11788098')
(HERE / 'preserved_r20').mkdir(exist_ok=True)
shutil.copyfile(LIVE, HERE / 'preserved_r20' / 'promo.py')
shutil.copyfile(LIVE, ST)

patch(ST, [
("""def stock_text(offs, shop, inv_units, now):""",
 """def life_text(v, inv_units, now):
    \"\"\"r21: hours left from the authenticated inventory expiry; goods without expiry say so.\"\"\"
    u = inv_units.get(v['unit'], {})
    e = u.get('expires_at')
    if isinstance(e, (int, float)) and not isinstance(e, bool):
        h = int((e - now) // 3600)
        return '남은 %d시간' % h if h > 0 else '기한 임박'
    return '기한 없는 생활용품' if u.get('kind') == 'goods' else '기한 확인 중'


def stock_text(offs, shop, inv_units, now):
    \"\"\"r21: top-shop format - numbered list, one item per line: name · grade · hours left · price.\"\"\""""),
("""    lead = '원가 판매 중(수수료만 붙인 가격, 오늘 하루) ' if now < TRAFFIC_UNTIL else ''""",
 """    lead = '원가 판매 중(수수료만 붙인 가격, 오늘 하루) · ' if now < TRAFFIC_UNTIL else ''"""),
("""    return ('[%s·%s] %s지금 재고 %s: ' % (DISPLAY, shop, lead, hhmm) + ' · '.join(line(v, inv_units) for v in offs)
            + ' — 품목명만 말씀하시면 첫 답에 서명 결제서를 드리고, 등급은 결제서에 그대로 적힙니다. '
              'buy에 %s' % shop)
""", """    rows = ['%d) %s · %s등급 · %s · %s크레딧' % (i, short(v.get('name') or v['sku'], 18), v['grade'],
                                              life_text(v, inv_units, now), format(v['price'], ','))
            for i, v in enumerate(offs, 1)]
    return ('[%s·%s] %s%s 재고\\n' % (DISPLAY, shop, lead, hhmm) + '\\n'.join(rows)
            + '\\n번호나 품목명만 말씀하시면 첫 답에 서명 결제서를 드립니다(등급 그대로 기재). buy에 %s' % shop)
"""),
])
print('staged promo', hashlib.sha256(ST.read_bytes()).hexdigest()[:16])
