"""shop_supply with the catalog's real computer category: '컴퓨터>' becomes '컴퓨터/비디오게임>' (one line).

The catalog has no category starting with '컴퓨터>'; computers, monitors and the Samsung business TVs sit under
'컴퓨터/비디오게임>컴퓨터/비디오게임>...'. Everything else in the tool (floors, the 3만 margin, the expert review for
costs of 50만 or more, cash floor, stock cap, pay limit) is unchanged, so cheap accessories stay out on their own.
Input: the live tool files copied to shop_supply.{logic,test,permission}.py/yml (sha 2de24648). Run: python make_supply_scope.py
"""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
src = (HERE / "shop_supply.logic.py").read_text(encoding="utf-8")
assert hashlib.sha256(src.encode()).hexdigest().startswith("2de24648"), "not the live shop_supply"
old = "C=('가구/침구>','생활가전>','음향/영상/카메라>','컴퓨터>','냉방/난방>')"
assert src.count(old) == 1
(HERE / "shop_supply.v7.logic.py").write_text(
    src.replace(old, "C=('가구/침구>','생활가전>','음향/영상/카메라>','컴퓨터/비디오게임>','냉방/난방>')"), encoding="utf-8", newline="\n")

t = (HERE / "shop_supply.test.py").read_text(encoding="utf-8")
old_t = " g=run.__globals__;assert run({},N(testing=True))['error']=='use_isolated_test'\n"
assert t.count(old_t) == 1
t = t.replace(old_t, old_t + " assert '컴퓨터/비디오게임>컴퓨터/비디오게임>컴퓨터'.startswith(g['C']) and not '식품>과자'.startswith(g['C']) and '컴퓨터>' not in g['C']\n")
(HERE / "shop_supply.v7.test.py").write_text(t, encoding="utf-8", newline="\n")

perm = (HERE / "shop_supply.permission.yml").read_text(encoding="utf-8")
perm = "\n".join(x for x in perm.splitlines() if not x.startswith(("version:", "replaces:"))) + "\n"
(HERE / "shop_supply.v7.permission.yml").write_text(perm, encoding="utf-8", newline="\n")
for f in ("shop_supply.v7.logic.py", "shop_supply.v7.test.py", "shop_supply.v7.permission.yml"):
    print(f, len((HERE / f).read_text(encoding="utf-8")), hashlib.sha256((HERE / f).read_bytes()).hexdigest()[:8])
