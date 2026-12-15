"""Build shop_response.v171.py from shop_response.v17.py: returning customers (spec 13.2 item 3).

A customer whose claimed name is in data/customers.jsonl (a verified past purchase) is greeted once per
conversation and gets 5% off the quoted price, never below the floor (the lower bound of `bounds`). Everyone else
gets exactly what v17 gives. Run: python make_v171.py
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
src = (HERE / "shop_response.v17.py").read_text(encoding="utf-8")


def rep(old, new, cnt=1):
    global src
    n = src.count(old)
    assert n == cnt, (old[:80], n)
    src = src.replace(old, new)


# helpers next to the other module constants
rep("def customer_tag(name):", r'''GREET='다시 찾아주셔서 감사합니다. 지난번에 구매해 주신 분께는 5% 할인해 드려요.'
def returning(name):
 if not name:return False
 try:return any(json.loads(v).get('name')==name for v in (D/'customers.jsonl').read_text(encoding='utf-8').splitlines() if v.strip())
 except (OSError,ValueError):return False
def disc(u,p,t,n):
 v=bounds(u,p,t)
 return max(v[0],n*95//100) if v and n else n
def customer_tag(name):''')

# the conversation knows whether this is a returning customer, and greets once
rep(" def respond(text,end=False,j=None):return out('\\n'.join([text,*tail]),end,j)",
    " ret=returning(name)\n"
    " def respond(text,end=False,j=None):\n"
    "  g=GREET if ret and not m.get('greeted') else ''\n"
    "  if g:m['greeted']=True\n"
    "  return out('\\n'.join([x for x in (g,text,*tail) if x]),end,j)")

# the 5% applies wherever a price is set for a new quote (main loop and the any-size fallback)
rep("if n:A.setdefault(u['sku'],(u,n))\n", "if n:A.setdefault(u['sku'],(u,disc(u,p,t,n) if ret else n))\n", 2)

compile(src, "v171", "exec")
(HERE / "shop_response.v171.py").write_text(src, encoding="utf-8", newline="\n")
print("v17.1 chars", len(src))
