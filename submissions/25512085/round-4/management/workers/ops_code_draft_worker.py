"""Isolated Codex patch-draft worker for sales_handler anomalies.

Security invariants:
- NEVER writes to project/tools/, approved-forge/, or forge.json.
- Works ONLY inside a disposable tempfile.TemporaryDirectory() copy.
- Validates py_compile, FILE_MAX <= 262144, SKU_KEYS literal AST, and full test.py.
- Publishes verified unified diffs to app/market-control/code_patch_drafts.json for operator review.
"""
import argparse, ast, difflib, hashlib, json, os, py_compile, re, runpy, shutil, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(r"C:\ProgramData\AquariumMarketApproval")
PROJ = ROOT / "project"
PROPOSALS = PROJ / "app" / "market-control" / "proposals.json"
OUT_PATH = PROJ / "app" / "market-control" / "code_patch_drafts.json"
LOGIC_SRC = PROJ / "tools" / "sales_handler" / "logic.py"
TEST_SRC = PROJ / "tools" / "sales_handler" / "test.py"
TABLES_SRC = PROJ / "app" / "market-control" / "sales_static_tables.json"
STATE_DIR = ROOT / "client-app" / "workers" / ".code_draft_state"

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["diagnosis", "target", "replacement"],
    "properties": {
        "diagnosis": {"type": "string"},
        "target": {"type": "string"},
        "replacement": {"type": "string"},
    },
}


def find_codex():
    base = Path(r"C:\Program Files\WindowsApps")
    if base.exists():
        cands = sorted(base.glob("OpenAI.Codex_*/app/resources/codex.exe"))
        if cands:
            return str(cands[-1])
    return shutil.which("codex") or ""


def extract_snippet(src: str, detail: str) -> str:
    lines = src.splitlines()
    anchors = [
        "요청하신 가격 조건과 현재 실물 가격이 일치하지 않아",
        "선택하신 상품의 규격·등급·가격·소비기한이 모두 일치하는 실물을",
        "요청하신 규격과 일치하는 실물을 확인하지 못해",
        "에 맞는 포장이 없습니다",
        "def _v87_sign_gate(",
        "def _match_skus(",
        "def _condition_failure(",
    ]
    picked = []
    for a in anchors:
        if a in detail or a.startswith("def "):
            for i, ln in enumerate(lines, 1):
                if a in ln:
                    s = max(1, i - 18)
                    e = min(len(lines), i + 35)
                    picked.append(f"--- L{s}-L{e} ---\n" + "\n".join(f"L{k}: {lines[k-1]}" for k in range(s, e + 1)))
                    break
        if len(picked) >= 3:
            break
    return "\n\n".join(picked)[:12000]


def run_codex_draft(codex_exe: str, title: str, detail: str, snippet: str) -> dict:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    schema_p = STATE_DIR / "schema.json"
    out_p = STATE_DIR / "last_out.json"
    schema_p.write_text(json.dumps(SCHEMA), encoding="utf-8")
    if out_p.exists():
        out_p.unlink()
    prompt = (
        "너는 온종일마트의 격리된 운영/개발 패치 초안 작성기다.\n"
        "아래 실시간 응대 이상 사례를 분석해 sales_handler/logic.py의 최소 수정안(exact target -> replacement)을 JSON으로 반환하라.\n"
        "규칙:\n"
        "1. target은 제공된 스니펫에 정확히 그대로 존재하는 1~15줄의 연속 코드여야 한다 (라인번호 L123: 제외).\n"
        "2. 기존 동작을 깨지 않는 최소 패치만 제안하라. 코드 수정이 불필요하면 target과 replacement를 빈 문자열로 둬라.\n"
        "3. diagnosis는 한국어 1~2문장으로 원인과 수정 내용을 요약하라.\n\n"
        f"[이상 제목] {title}\n"
        f"[사례] {detail}\n\n"
        f"[logic.py 관련 스니펫]\n{snippet}\n"
    )
    cmd = [
        codex_exe, "exec", "--sandbox", "read-only",
        "--skip-git-repo-check", "--output-schema", str(schema_p),
        "-o", str(out_p), "-",
    ]
    r = subprocess.run(cmd, input=prompt, text=True, encoding="utf-8", capture_output=True, timeout=90, cwd=str(STATE_DIR))
    if r.returncode != 0 or not out_p.exists():
        raise RuntimeError(f"codex failed rc={r.returncode}: {(r.stderr or r.stdout)[-200:]}")
    return json.loads(out_p.read_text(encoding="utf-8"))


def verify_in_sandbox(target: str, replacement: str):
    src = LOGIC_SRC.read_text(encoding="utf-8")
    if not target.strip() or target == replacement or src.count(target) != 1:
        return False, "target_not_unique_or_empty", "", len(src.encode("utf-8"))
    new_src = src.replace(target, replacement, 1)
    raw = new_src.replace("\r\n", "\n").encode("utf-8")
    if len(raw) > 262144:
        return False, f"exceeds_262144 ({len(raw)})", "", len(raw)
    diff = "\n".join(difflib.unified_diff(
        target.splitlines(), replacement.splitlines(),
        fromfile="a/tools/sales_handler/logic.py",
        tofile="b/tools/sales_handler/logic.py", n=2, lineterm="",
    ))
    with tempfile.TemporaryDirectory(prefix="ops-draft-") as td:
        tdp = Path(td)
        sh_dir = tdp / "tools" / "sales_handler"
        mc_dir = tdp / "app" / "market-control"
        sh_dir.mkdir(parents=True)
        mc_dir.mkdir(parents=True)
        (sh_dir / "logic.py").write_bytes(raw)
        shutil.copy2(TEST_SRC, sh_dir / "test.py")
        if TABLES_SRC.exists():
            shutil.copy2(TABLES_SRC, mc_dir / "sales_static_tables.json")
        # 1. py_compile
        py_compile.compile(str(sh_dir / "logic.py"), doraise=True)
        # 2. SKU_KEYS literal AST check (Tool Forge Worker invariant)
        tree = ast.parse((sh_dir / "logic.py").read_text(encoding="utf-8-sig"))
        entries = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                       and any(isinstance(t, ast.Name) and t.id == "SKU_KEYS" for t in n.targets))
        if not isinstance(entries, list) or not entries:
            return False, "sku_keys_invalid", diff, len(raw)
        # 3. Run full test.py in isolated subprocess
        runner = (
            f"import os, runpy, sys; os.chdir({str(sh_dir)!r}); "
            f"sys.path.insert(0, os.getcwd()); runpy.run_path('test.py', run_name='__main__')"
        )
        tr = subprocess.run([sys.executable, "-X", "utf8", "-c", runner], capture_output=True, text=True, timeout=45)
        if tr.returncode != 0:
            return False, f"test_py_failed: {(tr.stderr or tr.stdout)[-240:]}", diff, len(raw)
    return True, "ok", diff, len(raw)


def run_once(codex_exe: str):
    if not PROPOSALS.exists():
        return "no_proposals"
    prop = json.loads(PROPOSALS.read_text(encoding="utf-8"))
    anomalies = [a for a in (prop.get("auto_suggestions") or []) if a.get("kind") == "live_talk_anomaly"]
    if not anomalies:
        return "no_anomalies"
    doc = {"schema": 1, "updated_at": int(time.time()), "drafts": []}
    if OUT_PATH.exists():
        try:
            doc = json.loads(OUT_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    seen = {d.get("id") for d in (doc.get("drafts") or []) if isinstance(d, dict)}
    target_anom = None
    for a in anomalies:
        aid = hashlib.sha256((str(a.get("title", "")) + "|" + str(a.get("detail", ""))).encode("utf-8")).hexdigest()[:16]
        if aid not in seen:
            target_anom = (aid, a)
            break
    if not target_anom:
        return "all_anomalies_drafted"
    aid, a = target_anom
    src = LOGIC_SRC.read_text(encoding="utf-8")
    snippet = extract_snippet(src, str(a.get("detail") or ""))
    ans = run_codex_draft(codex_exe, str(a.get("title") or ""), str(a.get("detail") or ""), snippet)
    passed, note, diff, new_bytes = verify_in_sandbox(str(ans.get("target") or ""), str(ans.get("replacement") or ""))
    entry = {
        "id": aid,
        "created_at": int(time.time()),
        "title": str(a.get("title") or "")[:120],
        "diagnosis": str(ans.get("diagnosis") or "")[:400],
        "test_passed": bool(passed),
        "verify_note": note[:240],
        "new_bytes": new_bytes,
        "diff": diff[:2400] if diff else "(코드 수정 불필요 또는 타겟 미매칭)",
    }
    drafts = [entry] + [d for d in (doc.get("drafts") or []) if isinstance(d, dict) and d.get("id") != aid]
    doc = {"schema": 1, "updated_at": int(time.time()), "drafts": drafts[:8]}
    tmp = OUT_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(OUT_PATH)
    return f"drafted:{aid}:passed={passed}:{note}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--codex", default="")
    ap.add_argument("--interval", type=int, default=300)
    args = ap.parse_args()
    codex_exe = args.codex or find_codex()
    if not codex_exe:
        raise SystemExit("codex executable not found")
    if args.once:
        print(run_once(codex_exe))
        return
    while True:
        try:
            res = run_once(codex_exe)
            print(f"[ops_code_draft_worker] {int(time.time())} {res}", flush=True)
        except Exception as e:
            print(f"[ops_code_draft_worker] err: {e}", flush=True)
        time.sleep(max(60, args.interval))


if __name__ == "__main__":
    main()
