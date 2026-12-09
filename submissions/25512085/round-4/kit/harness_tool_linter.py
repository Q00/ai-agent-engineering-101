"""Harness 3: Tool quality linter ('fix excessive regex / monolithic tools' harness feedback)."""
import ast, json, re, time
from pathlib import Path

REGEX_CALLS = {"compile", "search", "match", "fullmatch", "sub", "subn", "findall", "finditer", "split"}
WARN_REGEX_COUNT = 30
WARN_LINES = 600
WARN_BYTES = 120_000
WARN_FUNC_LINES = 150


def lint_tool_source(name: str, src: str) -> dict:
    raw_bytes = len(src.encode("utf-8"))
    lines = src.splitlines()
    line_count = len(lines)
    regex_count = 0
    max_func_lines = 0
    max_func_name = ""
    func_count = 0
    try:
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                func_count += 1
                flen = (getattr(node, "end_lineno", node.lineno) - node.lineno + 1)
                if flen > max_func_lines:
                    max_func_lines = flen
                    max_func_name = node.name
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if isinstance(node.func.value, ast.Name) and node.func.value.id == "re" and node.func.attr in REGEX_CALLS:
                    regex_count += 1
    except SyntaxError as e:
        return {"tool": name, "status": "error", "feedback": [f"구문 오류: {e}"], "bytes": raw_bytes, "lines": line_count}

    # Also count compiled regex objects in sales_static_tables.json if tool references _TB
    external_regex = 0
    if "_TB[" in src:
        external_regex = len(re.findall(r'_TB\["[^"]+"\]', src))

    warnings = []
    if regex_count >= WARN_REGEX_COUNT:
        warnings.append(f"정규식 호출이 {regex_count}회로 과도합니다(기준 {WARN_REGEX_COUNT}회 미만). 과한 정규식 분기를 줄이고 ReAct 루프가 판단하도록 단순화하세요.")
    if line_count >= WARN_LINES or raw_bytes >= WARN_BYTES:
        warnings.append(f"단일 도구가 {line_count}줄 / {raw_bytes:,}B로 비대합니다. 조회·검증·발급 등 작은 단일 책임 도구로 분리하세요.")
    if max_func_lines >= WARN_FUNC_LINES:
        warnings.append(f"함수 `{max_func_name}`가 {max_func_lines}줄로 너무 깁니다(기준 {WARN_FUNC_LINES}줄 미만). 역할을 쪼개 고치세요.")

    status = "needs_refactor" if warnings else "healthy"
    return {
        "tool": name,
        "status": status,
        "bytes": raw_bytes,
        "lines": line_count,
        "functions": func_count,
        "regex_calls": regex_count,
        "external_table_refs": external_regex,
        "max_func": {"name": max_func_name, "lines": max_func_lines},
        "feedback": warnings,
    }


def lint_all_tools(project: Path, tool_stats: dict = None, live_anomalies: list = None) -> dict:
    tools_dir = project / "tools"
    reports = []
    if tools_dir.exists():
        for d in sorted(tools_dir.iterdir()):
            if not d.is_dir() or d.name.startswith("."):
                continue
            lp = d / "logic.py"
            if lp.is_file():
                reports.append(lint_tool_source(d.name, lp.read_text(encoding="utf-8", errors="ignore")))
    # Also lint active versioned tools (e.g. supply_batch)
    act_dir = tools_dir / ".active"
    if act_dir.exists():
        for ptr in sorted(act_dir.glob("*.json")):
            try:
                meta = json.loads(ptr.read_text(encoding="utf-8"))
                tname, sha = meta.get("name"), meta.get("bundle_sha")
                vp = tools_dir / ".versions" / str(tname) / str(sha) / "logic.py"
                if vp.is_file():
                    rep = lint_tool_source(f"{tname}@v{meta.get('version')}", vp.read_text(encoding="utf-8", errors="ignore"))
                    reports.append(rep)
            except Exception:
                continue
    # Attach live runtime failure rates (react.jsonl) & real-time talk anomalies (proposals/semantic audit)
    tstats = tool_stats or {}
    anoms = live_anomalies or []
    for r in reports:
        base_name = r["tool"].split("@")[0]
        st = tstats.get(base_name)
        if st and st.get("calls", 0) >= 3:
            r["calls"] = st["calls"]
            r["success_rate"] = st["success_rate"]
            if st["success_rate"] < 70.0:
                r["feedback"].append(f"실시간 호출 성공률이 {st['success_rate']}%({st['ok']}/{st['calls']}회)로 낮습니다. 실패 원인을 확인해 도구를 고치세요.")
                r["status"] = "needs_refactor"
        if base_name == "sales_handler" and anoms:
            r["live_anomaly_count"] = len(anoms)
            sample_titles = ", ".join(str(a.get("title") or "")[:36] for a in anoms[:2])
            r["feedback"].append(f"실시간 응대 이상 {len(anoms)}건 감지({sample_titles}) — 매칭·응대 분기를 점검해 고치세요.")
            r["status"] = "needs_refactor"
    needs = [r for r in reports if r["status"] != "healthy"]
    return {
        "schema": 1,
        "updated_at": int(time.time()),
        "total_tools": len(reports),
        "needs_refactor_count": len(needs),
        "reports": sorted(reports, key=lambda r: (r["status"] == "healthy", -r["regex_calls"], -r["bytes"])),
    }
