#!/usr/bin/env python3
"""Builds owner_decisions.json for the web app's approve tab from the git history of spec.md (12/15, after the close).

Each commit that touched spec.md is one owner decision made with Claude Code. Nothing is invented:
  - at, hash: the commit's own time and hash
  - ver, date, note: the version line of spec.md at that commit and the note it gives for that version (in Korean)
  - call, said: when the owner decided and the words the commit message quotes from "(the user's call 12/10, "...")"
  - subject: the commit's first line, kept as the source
A commit that does not change the version (a typo or time fix) is folded into the entry before it; a commit that goes
back to an earlier version is marked revert.

Run from anywhere inside the worktree:  python make_decisions.py > owner_decisions.json
"""
import json
import re
import subprocess
import sys

SPEC = "submissions/26510118/round-4/spec.md"
TOP = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True).stdout.strip()


def git(*args):
    return subprocess.run(["git", "-C", TOP, *args], capture_output=True, text=True, encoding="utf-8", check=True).stdout


def version_line(top):
    """('1.5', '2026-11-28', '13장 단골 만들기(락인)를 새로 넣음') from '판: v1.5 (2026-11-28, ...). ...', brackets balanced."""
    m = re.search(r"판:\s*v(\d+(?:\.\d+)?)\s*", top)
    if not m:
        return None, None, None
    ver, k = m.group(1), m.end()
    if k >= len(top) or top[k] != "(":
        return ver, None, None
    depth, j = 0, k
    for j in range(k, len(top)):
        depth += {"(": 1, ")": -1}.get(top[j], 0)
        if depth == 0:
            break
    date, _, rest = top[k + 1:j].partition(",")
    # the older specs chain the notes of earlier versions after this one ("... v1.1: ..."): keep this version's only
    rest = re.split(r"\s+v\d+(?:\.\d+)?:", rest, maxsplit=1)[0].strip().rstrip(".")
    return ver, date.strip(), rest or None


def head(text):
    """(version, date, note) for the version a spec is at, from the lines above its first chapter."""
    top = text.split("\n## ", 1)[0]
    ver, date, note = version_line(top)
    if ver and not note:
        for line in top.splitlines():
            for v, n in re.findall(r"(?:^|\s)v(\d+(?:\.\d+)?):\s*(.*?)(?=\s+v\d+(?:\.\d+)?:|$)", line):
                if v == ver:
                    note = n.strip()
    return ver, date, note


def owner_call(msg):
    """When the owner decided and the words they used, from '(the user's call 12/10, "제안대로 줄여 줘")'."""
    when, said = None, []
    for m in re.finditer(r"(?:user's|owner's) call([^)]{0,160})", msg):
        seg = m.group(1)
        t = re.match(r"[ ,:]*(\d{1,2}/\d{1,2})?[ ,]*(\d{1,2}:\d{2})?", seg)
        if when is None and t and (t.group(1) or t.group(2)):
            when = " ".join(x for x in t.groups() if x)
        for q in re.findall(r"[“\"]([^”\"]{2,200})[”\"]", seg):
            q = re.sub(r"\s*\n\s*", "", q).strip()
            if re.search(r"[가-힣]", q) and q not in said:
                said.append(q)
    return when, said


def vnum(v):
    return [int(x) for x in str(v).split(".")] if v else []


def main():
    log = git("log", "--reverse", "--format=%H%x1f%at%x1f%B%x1e", "--", SPEC)
    entries = []
    for rec in log.split("\x1e"):
        rec = rec.strip()
        if not rec:
            continue
        h, at, msg = rec.split("\x1f", 2)
        try:
            text = git("show", f"{h}:{SPEC}")
        except subprocess.CalledProcessError:
            continue
        ver, date, note = head(text)
        subject = msg.strip().splitlines()[0]
        when, said = owner_call(msg)
        e = {"at": int(at), "hash": h[:7], "ver": ver, "date": date, "note": note, "call": when, "said": said,
             "subject": subject[:300], "source": "주인 결정 · Claude Code와 정함"}
        if entries and ver and entries[-1]["ver"] == ver:
            prev = entries[-1]                       # same version: a fix to the entry before
            prev.setdefault("fixes", []).append({"at": e["at"], "hash": e["hash"], "subject": e["subject"]})
            prev["said"] += [q for q in said if q not in prev["said"]]
            prev["note"] = prev["note"] or note
            prev["call"] = prev["call"] or when
            continue
        if entries and ver and vnum(ver) < vnum(entries[-1]["ver"]):
            e["revert"] = entries[-1]["ver"]          # went back to an earlier version
        entries.append(e)
    json.dump({"made_at": int(git("log", "-1", "--format=%at", "--", SPEC).strip() or 0),
               "from": f"git log -- {SPEC}", "entries": entries}, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    main()
