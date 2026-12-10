"""Call set_intro once through the owner chat with the owner's approved text (12/06, rice removed), minus sold-out items.
Waits for a quiet moment (no supply window within 12 min, last window closed 5+ min ago, no customer for 3 min,
agent sleeping), never retries. Exit 0 when card.json holds exactly the text.
usage: intro_call.py <round-4 dir> <not after epoch>"""
import json, subprocess, sys, time, urllib.request
from pathlib import Path
R, NA = Path(sys.argv[1]), float(sys.argv[2])
HERE = Path(__file__).resolve().parent
hm = lambda t=None: time.strftime('%H:%M:%S', time.localtime(t))
def say(m): print(hm(), m, flush=True)

HEAD = "choo-chu | 물어보시면 첫 답에 결제서까지 드려요. "
RICE = ("G0467ce40", "")
ITEMS = [("삼양라면 매운맛 20개", ["Gbe9ce32d"]), ("진라면 소컵 12개", ["Gf11a31cc"]), ("빅 육개장 사발면", ["G155cfe5b"]),
         ("CURRY", []), ("짜장·짬뽕 분말", ["G68ba5fee"]), ("햇반 210g×12", ["Gca37a3a4"]), ("한우사골곰탕", ["G74a5d277"]),
         ("동원참치", ["G2d22093b"]), ("대천김 도시락김", ["G0676df8f"]), ("풀무원 생수 60병", ["Gdf79cd07", "Gaca696c2"]),
         ("청보리차 1.5L×12", ["G669b7905"]), ("UCC 코나 커피", ["G00c60e91"]), ("비나카페 아메리카노", ["G14707899"]),
         ("옛날과자 전병", ["G65291b01"])]
TAIL = "결제는 buy에 choo-chu만 넣으면 끝. 등급·소비기한 정직 표기."

def get(u, h=None):
    return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=dict({'user-agent': 'x'}, **(h or {}))), timeout=20))
def stock():
    return [s for s in get('https://market.ourolabs.ai/api/shops')['shops'] if s['name'] == 'choo-chu'][0].get('stock') or {}
def tools():
    key = (R / '.kit' / 'app.key').read_text(encoding='utf-8').strip()
    try:
        return set(get('http://127.0.0.1:8800/api/state', {'cookie': 'miniapp_access=' + key}).get('app_tools', {}))
    except Exception:
        return set()
def last_customer():
    return max((json.loads(l).get('ts') or 0) for l in open(R / 'ledger.jsonl', encoding='utf-8') if l.strip())
def agent_idle():
    X = [json.loads(l) for l in open(R / 'logs' / 'react.jsonl', encoding='utf-8') if l.strip()][-1:]
    return bool(X) and X[-1].get('action') == 'sleep'

seen_close = None
while True:
    if time.time() > NA:
        say('GAVE UP: no quiet moment before ' + hm(NA)); sys.exit(1)
    if 'app_owner_memo' not in tools():
        time.sleep(15); continue
    d = get('https://market.ourolabs.ai/api/restock')
    now = time.time()
    if d['open']:
        seen_close = d['closes_at']
    if (seen_close is not None and now - seen_close >= 300 and not d['open'] and (d['opens_at'] - now) / 60 >= 12
            and now - last_customer() >= 180 and agent_idle()):
        break
    time.sleep(20)

st = stock()
have = lambda skus: any((st.get(s) or 0) > 0 for s in skus)
cu = [n for n, s in (("오뚜기 카레", "G76a99b3f"), ("강황카레", "G6cddd42b")) if have([s])]
curry = "오뚜기 카레·강황카레" if len(cu) == 2 else (cu[0] if cu else "")
text = HEAD
left = [(curry if n == "CURRY" else n) for n, skus in ITEMS if (n == "CURRY" and curry) or (n != "CURRY" and have(skus))]
dropped = [n for n, skus in ITEMS if n != "CURRY" and not have(skus)] + [x for x in ("오뚜기 카레", "강황카레") if x not in cu]
if left:
    text += "있는 것: " + ", ".join(left) + ". "
text += TAIL
say(f'text {len(text)} chars; dropped (sold out): {dropped or "none"}')
say('TEXT ' + text)
msg = ("사장 지시(이번 한 번만): set_intro를 한 번만 호출해줘. args의 text에 아래 글을 한 글자도 바꾸지 말고 그대로 넣어. "
       "다른 도구 forge와 구매는 하지 마. 실패해도 다시 하지 말고 결과(chars 또는 에러)만 앱 채팅으로 알려줘.\n" + text)
mf = HERE / 'out' / 'msg_intro_call.txt'
mf.write_text(msg, encoding='utf-8')
card = R / 'card.json'
m0 = card.stat().st_mtime
out = subprocess.run([sys.executable, str(HERE / 'owner_chat.py'), str(R), str(mf)], capture_output=True, text=True,
                     encoding='utf-8', timeout=200).stdout
say('chat reply: ' + out.strip()[:300])
end = time.time() + 600
while time.time() < end and card.stat().st_mtime == m0:
    time.sleep(10)
desc = json.loads(card.read_text(encoding='utf-8')).get('description')
ok = desc == text
say('card.json description: ' + str(desc))
say('RESULT ' + ('SUCCESS (exact text)' if ok else ('FAIL: card.json unchanged' if card.stat().st_mtime == m0 else 'FAIL: text differs')))
sys.exit(0 if ok else 2)
