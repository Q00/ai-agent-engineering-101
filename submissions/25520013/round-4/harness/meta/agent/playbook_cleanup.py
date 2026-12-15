"""Merge only the named playbook entries while the shop is stopped for deployment."""
import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

IDS = frozenset({"p3", "p83", "p85", "p87", "p88", "p90", "p91", "p92"})
MERGED = "매입 억제: 재고가 쌓이고 현금이 유지되면 추가 매입보다 가격 갱신과 기존 재고 판매를 우선해 재고를 돌리고 현금을 보전한다."


def merge_playbook(path):
    path = Path(path)
    if not path.is_file():
        return {"merged": [], "kept": None}
    state = json.loads(path.read_bytes())
    chosen = [row for row in state["items"] if row.get("id") in IDS]
    if not chosen:
        return {"merged": [], "kept": None}
    if len(chosen) == 1 and chosen[0].get("text") == MERGED:
        return {"merged": [], "kept": chosen[0]["id"]}
    if any(not re.search(r"매입|재고|현금|구매|공급|판매", row.get("text", "")) for row in chosen):
        raise ValueError("an ID in the merge list is not a buying/inventory lesson")
    keeper = min(chosen, key=lambda row: int(row["id"][1:]))
    removed = {row["id"] for row in chosen if row is not keeper}
    keeper.update(text=MERGED, helpful=sum(row.get("helpful", 0) for row in chosen),
                  harmful=sum(row.get("harmful", 0) for row in chosen),
                  last_used=max(row.get("last_used", 0) for row in chosen))
    state["items"] = [row for row in state["items"] if row["id"] not in removed]
    backup = path.with_suffix(path.suffix + ".bak")
    if backup.exists():
        backup = path.with_name(f"{path.name}.{time.time_ns()}.bak")
    shutil.copy2(path, backup)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, prefix=".playbook-", delete=False,
                                     encoding="utf-8") as stream:
        json.dump(state, stream, ensure_ascii=False)
        temp = stream.name
    os.chmod(temp, path.stat().st_mode & 0o777)
    os.replace(temp, path)
    return {"merged": sorted(removed), "kept": keeper["id"], "backup": str(backup)}
