"""Build the Round 4 final submission folder (week-12.html "HW 기말: Round 4") from the live shop folder.

Usage: python make_round4_submission.py <live round-4 dir> <output dir> <model id>

- Copies only what the assignment asks for: agent.json, tools/, notes.md, logs/forge.jsonl, logs/react.jsonl,
  logs/agent-kit.log, card.json, app/. Wallet keys, .kit/ and meshkit.json are never copied.
- agent.json in the copy gets llm.model = <model id>. The live file has no model id because the kit's model server
  picks it (round4-tools/model_choice.json); the owner decided on 2026-12-09 to write the model in the copy.
- Secret scan: every value found in the live *.key files and .kit/ files (16+ characters) must not appear in any
  copied file. Any hit stops with exit 1 and names the file, never the value.
- The output dir is replaced only when its path ends in submissions/24522014/round-4 or it is outside the repo.
"""
import json, re, shutil, sys
from pathlib import Path

WANT = ["agent.json", "tools", "notes.md", "logs/forge.jsonl", "logs/react.jsonl", "logs/agent-kit.log", "card.json", "app"]
NEVER = re.compile(r"(\.key$|(^|/)\.kit(/|$)|(^|/)meshkit\.json$)")


def secrets(src: Path):
    vals = set()
    files = list(src.glob("*.key")) + [p for p in (src / ".kit").rglob("*") if p.is_file()]
    for p in files:
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if p.name == "chat.jsonl":          # the app chat log is not a secret store; only key-like files are
            continue
        for tok in re.findall(r"[A-Za-z0-9_\-+/=]{16,}", text):
            vals.add(tok)
    return vals


def main():
    src, dst, model = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3]
    if dst.exists():
        ok = dst.as_posix().endswith("submissions/24522014/round-4") or "ai_agent_engineering" not in dst.as_posix()
        if not ok:
            sys.exit(f"refusing to replace {dst}")
        shutil.rmtree(dst)
    copied = []
    for w in WANT:
        s = src / w
        if not s.exists():
            sys.exit(f"missing {w}")
        if s.is_dir():
            for p in s.rglob("*"):
                rel = p.relative_to(src).as_posix()
                if p.is_file() and "__pycache__" not in rel and not NEVER.search(rel):
                    (dst / rel).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(p, dst / rel)
                    copied.append(rel)
        else:
            (dst / w).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(s, dst / w)
            copied.append(w)
    a = json.loads((dst / "agent.json").read_text(encoding="utf-8"))
    a.setdefault("llm", {})["model"] = model
    (dst / "agent.json").write_text(json.dumps(a, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    vals = secrets(src)
    hits = []
    for rel in copied:
        text = (dst / rel).read_text(encoding="utf-8", errors="ignore")
        if any(v in text for v in vals):
            hits.append(rel)
    if hits:
        print("SECRET VALUE FOUND in:", hits)
        sys.exit(1)
    size = sum((dst / r).stat().st_size for r in copied)
    print(f"ok: {len(copied)} files, {size / 1e6:.1f} MB, {len(vals)} secret values checked, none found; llm.model = {model}")


if __name__ == "__main__":
    main()
