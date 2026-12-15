"""Audit optional analysis tools and record reversible dispositions."""
import json
import time

import autonomy
import toolsource
from harness import metrics


def inventory(root, data):
    agent = root / "agent"
    tools = agent / "tools"
    sources = toolsource.read(agent / "toolsrc")
    parse = autonomy.parser(root / "market-kit/forge_runner.py")
    recent = {row.get("action"): row for row in data["react"]}
    out = []
    for path in sorted(tools.iterdir()):
        name = path.name
        if name.startswith(".") or not path.is_dir() or name in sources:
            continue
        if autonomy.analysis_errors(path, parse):
            continue
        last = recent.get(name)
        used = time.strftime("%H:%M", time.localtime(last["ts"])) if last else "미사용"
        if last:
            state = "실패 관측" if metrics.failure(metrics.observation(last)) else "결과 기록"
        else:
            state = "표본 없음"
        out.append({"name": name, "last": used, "outcome": state,
                    "logic_sha256": toolsource.sha((path / "logic.py").read_bytes())})
    return out


def decide(root, run, observed, now):
    request = run / "out/forged_tools.json"
    if request.is_symlink() or not request.is_file() or request.stat().st_size > 4000:
        return []
    rows = json.loads(request.read_text())
    if not isinstance(rows, list) or len(rows) > 5:
        raise ValueError("forged tool review must be a list of at most five entries")
    live = {r["name"]: r for r in observed}
    state = root / "meta/agent/forged_reviews.json"
    old = json.loads(state.read_text()) if state.is_file() else {}
    notes = []
    for row in rows:
        if not isinstance(row, dict) or row.get("name") not in live:
            continue
        name = row["name"]
        method = row.get("action")
        reason = row.get("reason")
        if method not in {"keep", "merge", "retire"} or not isinstance(reason, str) or not 1 <= len(reason) <= 240:
            continue
        reviewed = dict(live[name], ts=now, action=method, reason=reason)
        if method == "merge":
            target = row.get("target")
            if target not in {"look", "customers", "note"}:
                continue
            patch = run / "out/toolsrc" / target / "logic.py"
            if patch.is_symlink() or not patch.is_file() or patch.stat().st_size > 40000:
                continue
            reviewed.update(target=target, merge_sha256=toolsource.sha(patch.read_bytes()))
        old[name] = reviewed
        notes.append(reviewed)
    if notes:
        tmp = state.with_suffix(".pending")
        tmp.write_text(json.dumps(old, ensure_ascii=False, indent=1) + "\n")
        tmp.replace(state)
    return notes


def archive_candidates(root, installed, changed):
    # A managed retirement removes one optional analysis source. Archive its exact
    # installed copy through the existing reversible move, never another tool.
    active = toolsource.read(root / "agent/toolsrc") or {}
    retired = [n for n in active.keys()-installed.keys() if n.startswith("meta_")]
    if retired:
        folder = root / "agent/tools" / retired[0]
        if changed or len(retired)!=1 or not toolsource.verify(folder,active[retired[0]]):
            raise ValueError("optional retirement requires one unchanged installed tool")
        return [folder]
    if changed:
        queue = root / "meta/agent/queue.json"
        entries = json.loads(queue.read_text()).get("entries",[]) if queue.is_file() else []
        if any(e.get("draft_by")=="meta" and e.get("status")=="queued" and
               set(e.get("tools",[]))==set(changed) for e in entries):
            return []
    reviews = root / "meta/agent/forged_reviews.json"
    data = json.loads(reviews.read_text()) if reviews.is_file() else {}
    parse = autonomy.parser(root / "market-kit/forge_runner.py")
    selected = []
    for name, review in data.items():
        if (not toolsource.NAME.fullmatch(name) or name in installed or review.get("action") == "keep"):
            continue
        folder = root / "agent/tools" / name
        if not folder.is_dir() or autonomy.analysis_errors(folder, parse):
            continue
        if toolsource.sha((folder / "logic.py").read_bytes()) != review.get("logic_sha256"):
            continue
        if review["action"] == "merge":
            target = review.get("target")
            if (target not in changed
                    or toolsource.sha(installed[target]["logic"].encode()) != review.get("merge_sha256")):
                continue
        elif review["action"] != "retire":
            continue
        selected.append(folder)
    return selected
