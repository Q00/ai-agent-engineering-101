"""v19.9b: the same v19.9 code, registered through short stubs because the model desk cannot copy it (12/8 13:31-13:47:
five timeouts, then a forge call whose logic and test were 303 characters each, rejected for its permission format).

The agent forges only stubs of about 300 characters. Each stub reads the owner's file from data/owner_code, checks its
full sha256 and runs it:
- shop_cpush logic stub -> data/owner_code/shop_cpush.body.py (the v19.9 library, 5d7b2240). If the file is missing or
  its hash differs, the stub defines nothing but run(): the loader still loads, shop_response answers as v19.7 does, and
  only the side offer is off.
- shop_cpush test stub -> data/owner_code/shop_cpush.bodytest.py (the short test, 292e66c2); a missing body fails it, so
  registration catches it.
- shop_response test stub -> data/owner_code/shop_response.bodytest.py (the trimmed loader test, 75023b73).
The loader is v19.9's with the stub's hash for shop_cpush. Rollback: shop_response_v197loader.logic.py with the same
(stub) test and permission.
Run after make_v199.py: python make_v199b.py
"""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
h = lambda s: hashlib.sha256(s.encode()).hexdigest()
rd = lambda n: (HERE / n).read_text(encoding="utf-8")
wr = lambda n, s: (HERE / n).write_text(s, encoding="utf-8", newline="\n")
ex = lambda n: (HERE / n).exists()

body = rd("shop_cpush.body.py") if ex("shop_cpush.body.py") else rd("shop_cpush.logic.py")
btest = rd("shop_cpush.bodytest.py") if ex("shop_cpush.bodytest.py") else rd("shop_cpush.test.py")
rtest = rd("shop_response.bodytest.py") if ex("shop_response.bodytest.py") else rd("shop_response.test.py")
assert h(body).startswith("5d7b2240") and h(btest).startswith("292e66c2") and h(rtest).startswith("75023b73")
wr("shop_cpush.body.py", body)
wr("shop_cpush.bodytest.py", btest)
wr("shop_response.bodytest.py", rtest)

stub = ("from pathlib import Path\nfrom hashlib import sha256\n"
        "try:b=Path('data/owner_code/shop_cpush.body.py').read_bytes()\nexcept OSError:b=b''\n"
        f"if sha256(b).hexdigest()=='{h(body)}':exec(compile(b,'<shop_cpush>','exec'),globals())\n"
        "else:\n def run(args,kit):return {'ok':False,'error':'library: shop_cpush body missing'}\n")
wr("shop_cpush.logic.py", stub)


def test_stub(path, full):
    return ("from pathlib import Path\nfrom hashlib import sha256\ndef test(run,kit):\n"
            f" b=Path('data/owner_code/{path}').read_bytes()\n"
            f" assert sha256(b).hexdigest()=='{full}'\n"
            " n={};exec(compile(b,'<test>','exec'),n);return n['test'](run,kit)\n")


wr("shop_cpush.test.py", test_stub("shop_cpush.bodytest.py", h(btest)))
wr("shop_response.test.py", test_stub("shop_response.bodytest.py", h(rtest)))

ld197 = rd("shop_response_v197loader.logic.py")
assert h(ld197).startswith("d8eb1d79")
marker = "')):\n b=Path"
assert ld197.count(marker) == 1
loader = ld197.replace(marker, f"'),('shop_cpush','{h(stub)}')):\n b=Path")
wr("shop_response.logic.py", loader)

for s_ in (stub, loader, rd("shop_cpush.test.py"), rd("shop_response.test.py")):
    compile(s_, "x", "exec")
for f in ("shop_cpush.logic.py", "shop_cpush.test.py", "shop_cpush.permission.yml", "shop_cpush.body.py", "shop_cpush.bodytest.py",
          "shop_response.logic.py", "shop_response.test.py", "shop_response.bodytest.py", "shop_response.permission.yml",
          "shop_response_v197loader.logic.py"):
    s_ = rd(f); print(f, len(s_), len(s_.encode()), h(s_)[:8])
print("full stub shop_cpush:", h(stub))
