"""Forum v7 in three pieces (12/7): the market's model desk cannot write the 5.9k-character forum file in one forge call
(14:05 the agent shortened it and dropped policy keys from the test; 14:09-14:11 three model-call timeouts). The response
tool already loads hash-checked libraries, and its loader with test (4.8k bytes) registered at 14:03. The forum code is
cut, not changed: shop_pub_a = lines 1-28 (imports, constants, card, fail, first_price), shop_pub_b = lines 30-52
(make), and shop_publicity = a loader that checks both hashes, execs them, and keeps run().
Run: python make_v7split.py
"""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
h = lambda s: hashlib.sha256(s.encode()).hexdigest()
rd = lambda n: (HERE / n).read_text(encoding="utf-8")
wr = lambda n, s: (HERE / n).write_text(s, encoding="utf-8", newline="\n")
full = rd("shop_publicity.v7c.logic.py")
assert h(full).startswith("6e5b9440")
L = full.split("\n")
assert L[28] == "" and L[29].startswith("def make(") and L[52].startswith("def run(a,k):")
stub = "def run(args,kit):return {'ok':False,'error':'library: shop_publicity loads this file'}\n"
a = "\n".join(L[:28]) + "\n" + stub
b = "\n".join(L[29:52]) + "\n" + stub
wr("shop_pub_a.logic.py", a)
wr("shop_pub_b.logic.py", b)
wr("shop_pub_a.test.py", "def test(run,kit):\n g=run.__globals__;p={'fixed':{},'adjustable':{}}\n"
   " assert g['first_price'](dict(sku='G84e88e11',list_price=767250,cost=498405,supplied_at=1,grade='C'),p,2)==383625\n"
   " assert g['card']()['name']==g['NAME'] and g['CAP']=={'G4e4eabdb':558140}\n"
   " return run({},kit)['ok'] is False\n")
wr("shop_pub_b.test.py", "def test(run,kit):\n assert callable(run.__globals__['make'])\n return run({},kit)['ok'] is False\n")
perm = rd("shop_cgrade.permission.yml")
for n, d in (("shop_pub_a", "가게 카드와 포럼 첫 값(first_price: C등급은 정가 50%)"), ("shop_pub_b", "포럼 글 고르기(make: C등급은 '현재 C등급(보관 중 하락·할인)')")):
    pm = perm.replace("name: shop_cgrade", "name: " + n)
    pm = pm.split("description: ")[0] + f"description: 라이브러리. 포럼 도구 shop_publicity v7이 지문을 확인하고 불러 쓰는 {d}. 직접 부르지 않는다.\n" + "permission:" + pm.split("permission:")[1]
    wr(n + ".permission.yml", pm)
loader = ("from pathlib import Path\nfrom hashlib import sha256\n"
          f"for n,h in (('shop_pub_a','{h(a)}'),('shop_pub_b','{h(b)}')):\n"
          " b=Path('tools/'+n+'/logic.py').read_bytes()\n"
          " if sha256(b).hexdigest()!=h:raise ValueError(n+' mismatch')\n"
          " exec(compile(b,'<'+n+'>','exec'),globals())\n"
          + "\n".join(L[52:]))
wr("shop_publicity.v7split.logic.py", loader)
# the same code: the three pieces run together are the 12/7 forum v7 line for line
assert a.replace(stub, "") + "\n" + b.replace(stub, "") + "\n".join(L[52:]) == full
compile(a, "a", "exec"); compile(b, "b", "exec"); compile(loader, "ld", "exec")
wr("shop_publicity.logic.py", loader)
for f in ("shop_pub_a.logic.py", "shop_pub_a.test.py", "shop_pub_a.permission.yml", "shop_pub_b.logic.py", "shop_pub_b.test.py",
          "shop_pub_b.permission.yml", "shop_publicity.logic.py", "shop_publicity.test.py"):
    s = rd(f); print(f, len(s), len(s.encode()), h(s)[:8])
print("full shop_pub_a:", h(a)); print("full shop_pub_b:", h(b))
