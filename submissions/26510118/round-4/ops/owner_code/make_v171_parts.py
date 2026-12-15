"""Build v17.1 as a new second library (shop_core_b2) plus a loader, leaving the registered shop_core_a untouched.

The live loader (v17) checks the hashes of shop_core_a and shop_core_b on every call, so re-forging shop_core_b would
break customer replies until a new loader is forged. Registering the changed half under a new name avoids that gap:
the new loader (v18) points at shop_core_a and shop_core_b2. Run: python make_v171_parts.py
"""
import hashlib
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
v17 = (HERE / "shop_response.v17.py").read_text(encoding="utf-8")
i = v17.index("\ndef decide(") + 1
a_cur = (HERE / "shop_core_a.logic.py").read_text(encoding="utf-8")
stub = "def run(args,kit):return {'ok':False,'error':'library: shop_response loads this file'}\n"
assert v17[:i] + stub == a_cur, "part A differs from the registered shop_core_a"
b = v17[i:]

helpers = r'''GREET='다시 찾아주셔서 감사합니다. 지난번에 구매해 주신 분께는 5% 할인해 드려요.'
def returning(name):
 if not name:return False
 try:return any(json.loads(v).get('name')==name for v in (D/'customers.jsonl').read_text(encoding='utf-8').splitlines() if v.strip())
 except (OSError,ValueError):return False
def disc(u,p,t,n):
 v=bounds(u,p,t)
 return max(v[0],n*95//100) if v and n else n
'''


def rep(s, old, new, cnt=1):
    assert s.count(old) == cnt, (old[:60], s.count(old))
    return s.replace(old, new)


b = rep(b, r" def respond(text,end=False,j=None):return out('\n'.join([text,*tail]),end,j)",
        " ret=returning(name)\n def respond(text,end=False,j=None):\n  g=GREET if ret and not m.get('greeted') else ''\n"
        "  if g:m['greeted']=True\n  return out('\\n'.join([x for x in (g,text,*tail) if x]),end,j)")
b = rep(b, "if n:A.setdefault(u['sku'],(u,n))\n", "if n:A.setdefault(u['sku'],(u,disc(u,p,t,n) if ret else n))\n", 2)
b2 = helpers + b
(HERE / "shop_core_b2.logic.py").write_text(b2, encoding="utf-8", newline="\n")

ha = hashlib.sha256(a_cur.encode()).hexdigest()
hb2 = hashlib.sha256(b2.encode()).hexdigest()
loader = ("from pathlib import Path\nfrom hashlib import sha256\n"
          f"for n,h in (('shop_core_a','{ha}'),('shop_core_b2','{hb2}')):\n"
          " b=Path('tools/'+n+'/logic.py').read_bytes()\n"
          " if sha256(b).hexdigest()!=h:raise ValueError(n+' mismatch')\n"
          " exec(compile(b,'<'+n+'>','exec'),globals())\n"
          "def run(args,kit):return _core(args,kit)\n")
if not (HERE / "shop_response_v17loader.logic.py").exists():
    shutil.copy(HERE / "shop_response.logic.py", HERE / "shop_response_v17loader.logic.py")   # rollback to v17
(HERE / "shop_response.logic.py").write_text(loader, encoding="utf-8", newline="\n")

perm = (HERE / "shop_core_b.permission.yml").read_text(encoding="utf-8")
perm = perm.replace("shop_core_b", "shop_core_b2").replace("뒤 절반(주인 쪽 v17)", "뒤 절반(주인 쪽 v17.1: 단골 인사·5% 할인)")
(HERE / "shop_core_b2.permission.yml").write_text(perm, encoding="utf-8", newline="\n")
t = (HERE / "shop_core_b.test.py").read_text(encoding="utf-8")
t = rep(t, " assert callable(g['decide'])",
        " assert g['GREET'].startswith('다시 찾아') and g['returning']('') is False\n assert callable(g['decide'])")
(HERE / "shop_core_b2.test.py").write_text(t, encoding="utf-8", newline="\n")
print("shop_core_a unchanged; b2", len(b2), "loader", len(loader))
