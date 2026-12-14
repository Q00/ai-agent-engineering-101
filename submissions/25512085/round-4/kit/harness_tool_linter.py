"""Harness 3: Tool quality linter ('fix excessive regex / monolithic tools' harness feedback)."""
import ast, json, re, time
from pathlib import Path
from harness_outcomes import result_counts
import harness_diagnostics as diagnostics

REGEX_CALLS = {"compile", "search", "match", "fullmatch", "sub", "subn", "findall", "finditer", "split"}
WARN_REGEX_COUNT = 30
WARN_LINES = 600
WARN_BYTES = 120_000
WARN_FUNC_LINES = 150


def lint_tool_source(name: str, src: str, permission=None, *, scan=None, root=None) -> dict:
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
        return {"tool": name, "status": "error", "feedback": [f"구문 오류 {e.lineno}행"], "bytes": raw_bytes,
                "lines": line_count, "regex_calls": 0}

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

    if permission is not None:
        extra = diagnostics.scan_source(name, tree, permission.get("write") or [], root)
        if scan is not None:
            # Gonari reports operational issues separately from code quality.
            scan.update(extra)
        else:
            for item in extra["findings"]:
                if item["severity"] == "info":
                    continue
                warnings.append(f"{item['file']}:{item['line']} {item['path']} {item['reason']} {item['advice']}")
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


def publication_check(name, source, permission, root):
    """A publication decision needs affirmative evidence, including permission checks."""
    try:
        report = lint_tool_source(name, source, permission=permission, root=root)
        status, feedback = report["status"], report["feedback"]
        if (report["tool"] != name or status not in ("healthy", "needs_refactor", "error")
                or not isinstance(feedback, list) or not all(isinstance(s, str) for s in feedback)
                or (status == "healthy" and feedback)):
            raise ValueError("inconsistent lint report")
        return status, [s[:240] for s in feedback[:4]]
    except Exception:
        return "unavailable", []


def tool_sources(project):
    """Select one source per tool, preferring the active approved bundle."""
    tools=project/"tools"
    if not tools.is_dir():
        return
    names={d.name for d in tools.iterdir() if not d.name.startswith(".") and (d/"logic.py").is_file()}
    names.update(ptr.stem for ptr in (tools/".active").glob("*.json"))
    for name in sorted(names):
        try:
            if not re.fullmatch(r"[a-zA-Z0-9_-]+",name):
                raise ValueError("tool name")
            pointer=tools/".active"/(name+".json")
            folder=tools/name
            title=name
            activation=0
            if pointer.is_file():
                if pointer.resolve().parent!=tools.resolve()/".active":
                    raise ValueError("pointer")
                meta=json.loads(pointer.read_bytes())
                if (not isinstance(meta,dict) or meta.get("name")!=name
                        or type(meta.get("version")) is not int
                        or not re.fullmatch("[a-f0-9]{64}",str(meta.get("bundle_sha","")))):
                    raise ValueError("active tool")
                folder=tools/".versions"/name/meta["bundle_sha"]
                title=f"{name}@v{meta['version']}"
                activation=pointer.stat().st_mtime
            lp=folder/"logic.py"
            pp=folder/"permission.yml"
            if any(path.resolve()!=tools.resolve()/path.relative_to(tools) for path in (lp,pp)):
                raise ValueError("unexpected path")
            yield title,lp,pp,activation
        except (OSError,ValueError,TypeError,RuntimeError):
            yield name,None,None,0


def source_stamp(project):
    """Small metadata sample for the Gonari watcher. No tool code runs."""
    def stamp(path):
        if path is not None and path.is_file():
            s=path.stat()
            return s.st_mtime_ns,s.st_size
        return None
    return [(name,stamp(lp),stamp(pp),activation) for name,lp,pp,activation in tool_sources(project)]


def lint_all_tools(project: Path, tool_stats: dict = None, live_anomalies: list = None, previous=None) -> dict:
    from forge_runner import parse_permission
    reports=[]
    scans={}
    partial=[]
    for name,lp,pp,activation in tool_sources(project):
        if lp is None:
            partial.append(name)
            continue
        try:
            scan={}
            if pp.is_file():
                perm=parse_permission(pp.read_text(encoding="utf-8-sig")).get("permission") or {}
                if not isinstance(perm,dict) or not isinstance(perm.get("write",[]),list):
                    raise ValueError("permission format")
            else:
                perm={}
                partial.append(name)
            rep=lint_tool_source(name,lp.read_text(encoding="utf-8-sig"),perm,scan=scan,root=project)
            rep["_mtime"]=lp.stat().st_mtime
            if scan:
                scan["since"]=max(rep["_mtime"],activation,pp.stat().st_mtime if pp.is_file() else 0)
                scans[name]=scan
            else:
                partial.append(name)
            reports.append(rep)
        except (OSError,ValueError,TypeError,RecursionError):
            partial.append(name)
    # Attach live runtime failure rates (only calls AFTER each tool's current logic.py mtime) & post-mtime anomalies
    tstats = tool_stats or {}
    anoms = live_anomalies or []
    react_rows = []
    react_p = project / "logs" / "react.jsonl"
    if react_p.is_file():
        try:
            with react_p.open("rb") as stream:
                stream.seek(max(0, stream.seek(0, 2) - 4 * 1024 * 1024))
                if stream.tell():
                    stream.readline()
                lines = stream.read().decode("utf-8", "replace").splitlines()[-400:]
            for ln in lines:
                if ln.strip():
                    try:
                        event=json.loads(ln)
                        if isinstance(event,dict) and type(event.get("ts")) in (int,float):
                            react_rows.append(event)
                    except (ValueError,RecursionError):
                        continue
        except OSError:
            partial.append("logs/react.jsonl")
            react_rows = []
    for r in reports:
        base_name = r["tool"].split("@")[0]
        mtime = float(r.pop("_mtime", 0) or 0)
        if react_rows and mtime > 0:
            recent = [
                x for x in react_rows
                if x.get("action") == base_name
                and float(x.get("ts") or 0) >= mtime
            ]
            if recent:
                st = result_counts(recent, base_name)
                r["metrics"] = st
            else:
                st = None
        else:
            st = None if base_name == "supply_batch" else tstats.get(base_name)
        if st:
            r["calls"] = st["calls"]
            r["success_rate"] = st["success_rate"]
            if st.get("uncertain", 0):
                r["feedback"].append(f"미확정 송금 {st['uncertain']}건의 원장 대조가 필요합니다.")
                r["status"] = "needs_refactor"
            if st.get("measured", st["calls"]) >= 3 and st["success_rate"] is not None and st["success_rate"] < 70.0:
                r["feedback"].append(f"실행 성공률 {st['success_rate']}% (성공 {st['ok']}, 실패 {st.get('fail', 0)}). 정책 보류와 대기, 미확정, 판정 불가는 제외했습니다.")
                r["status"] = "needs_refactor"
        if base_name == "sales_handler" and anoms:
            fresh_anoms = [a for a in anoms if float(a.get("ts") or a.get("talk_ts") or 0) >= mtime] if mtime > 0 else anoms
            if fresh_anoms:
                r["live_anomaly_count"] = len(fresh_anoms)
                sample_titles = ", ".join(str(a.get("title") or "")[:36] for a in fresh_anoms[:2])
                r["feedback"].append(f"실시간 응대 이상 {len(fresh_anoms)}건 감지({sample_titles}) — 매칭·응대 분기를 점검해 고치세요.")
                r["status"] = "needs_refactor"
    needs = [r for r in reports if r["status"] != "healthy"]
    audit = diagnostics.report(scans,project,react_rows,previous or {},int(time.time()),partial)
    return {
        "schema": 1,
        "updated_at": int(time.time()),
        "total_tools": len(reports),
        "diagnostics": audit,
        "needs_refactor_count": len(needs),
        "reports": sorted(reports, key=lambda r: (r["status"] == "healthy", -r["regex_calls"], -r["bytes"])),
    }
