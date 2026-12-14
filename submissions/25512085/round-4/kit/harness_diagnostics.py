"""Read-only checks for the tool forge and Gonari. Never import the inspected source."""
import ast
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
import json
import ntpath
import re

from harness_outcomes import classify

KINDS = ("permission", "suppressed", "repeated", "shared")
LEVELS = ("high", "warning", "info")
DAY, LIMIT = 86400, 3
KST = timezone(timedelta(hours=9))


def finding(kind, severity, tool, line, reason, advice, *, path="", source="logic.py", key="", **fields):
    identity = json.dumps([kind, tool.split("@")[0], source, path, key or line])
    return dict(id=hashlib.sha256(identity.encode()).hexdigest()[:20], kind=kind,
                severity=severity, tool=tool, file=source, line=line, path=path,
                reason=reason, advice=advice, **fields)


def normalize(s):
    return ntpath.normcase(ntpath.normpath(s)).replace("\\", "/")


def label(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return label(node.value)+"."+node.attr
    return ""


def value(node, env, depth=0):
    """Fold small constant paths, never eval."""
    if depth>16:
        return None
    def sub(n):
        return value(n,env,depth+1)
    if isinstance(node,ast.Constant) and isinstance(node.value,str):
        text=node.value
    elif isinstance(node,ast.Name):
        return env.get(node.id)
    elif isinstance(node,ast.BinOp) and isinstance(node.op,(ast.Add,ast.Div)):
        a,b=sub(node.left),sub(node.right)
        if a is None or b is None:
            return None
        text=a+b if isinstance(node.op,ast.Add) else ntpath.join(a,b)
    elif isinstance(node,ast.Call) and label(node.func) in ("Path","pathlib.Path","os.path.join","PurePath"):
        args=[sub(n) for n in node.args]
        if not args or None in args:
            return None
        text=ntpath.join(*args)
    elif isinstance(node,ast.JoinedStr):
        parts=[sub(n.value if isinstance(n,ast.FormattedValue) else n) for n in node.values]
        if None in parts:
            return None
        text="".join(parts)
    else:
        return None
    return text if len(text)<=512 else None


def writes(call,env):
    f=call.func
    name=label(f)
    attr=f.attr if isinstance(f,ast.Attribute) else ""
    args=call.args
    kw={p.arg:p.value for p in call.keywords}
    if name=="open" or attr=="open":
        builtin=name in ("open","io.open","builtins.open")
        if not builtin and ("timeout" in kw or label(f.value).endswith(".opener")):
            return
        index=int(builtin)
        mode=kw.get("mode",args[index] if len(args)>index else None)
        mode=value(mode,env) if mode else "r"
        if mode is None:
            yield None,"unknown"
        elif any(c in mode for c in "wax+"):
            arg=(args[0] if args else kw.get("file")) if builtin else f.value
            yield value(arg,env),"append" if "a" in mode else "write"
    elif attr in ("write_text","write_bytes","touch"):
        yield value(f.value,env),"write"
    elif name in ("os.replace","os.rename","shutil.move"):
        yield value(args[1] if len(args)>1 else kw.get("dst"),env),"move"
    elif attr in ("rename","replace") and len(args)==1:
        yield value(args[0],env),"move"


def swallowed(handler):
    # Narrow recovery, re-raises, explicit error results and logged exceptions
    # are not silent. Treat a broad fallback as advisory, not a proven failure.
    types=handler.type.elts if isinstance(handler.type,ast.Tuple) else [handler.type]
    if handler.type and not any(label(n) in ("Exception","BaseException","OSError","IOError") for n in types):
        return False
    def quiet(s):
        if isinstance(s,(ast.Pass,ast.Continue,ast.Break)):
            return True
        if isinstance(s,ast.Return):
            x=s.value
            return (x is None or isinstance(x,ast.Constant) and x.value in (None,False,"")
                    or isinstance(x,ast.Dict) and not x.keys
                    or isinstance(x,(ast.List,ast.Tuple)) and not x.elts
                    or isinstance(x,ast.Name) and x.id in ("default","fallback"))
        return False
    return all(quiet(s) for s in handler.body)


def scan_source(tool,tree,allowed,root=None):
    found=[]
    files={}
    # Track the actual call site as well as writes inside a one-level helper.
    destinations=defaultdict(set)
    unknown=set()
    permits={normalize(p) for p in allowed if isinstance(p,str) and p}
    functions={n.name:n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
    globals_={}
    def assign(stmt,env):
        for target in stmt.targets if isinstance(stmt,ast.Assign) else [stmt.target]:
            if isinstance(target,ast.Name):
                env[target.id]=value(stmt.value,env)
    for stmt in tree.body:
        if isinstance(stmt,(ast.Assign,ast.AnnAssign)):
            assign(stmt,globals_)

    class Visitor(ast.NodeVisitor):
        def __init__(self,env,caller=None):
            self.env=dict(env)
            self.caller=caller

        def visit_FunctionDef(self,node):
            scope=Visitor(self.env,self.caller)
            for arg in node.args.posonlyargs+node.args.args+node.args.kwonlyargs:
                scope.env[arg.arg]=None
            for stmt in node.body:
                scope.visit(stmt)

        visit_AsyncFunctionDef=visit_FunctionDef

        def visit_Assign(self,node):
            self.generic_visit(node)
            assign(node,self.env)

        visit_AnnAssign=visit_Assign

        def visit_Call(self,node):
            self.generic_visit(node)
            fn=functions.get(label(node.func))
            if fn and self.caller is None:
                # Follow one layer of local helpers such as save(path,tmp,data).
                params=fn.args.posonlyargs+fn.args.args
                bindings={a.arg:None for a in params+fn.args.kwonlyargs}
                bindings.update({a.arg:value(v,self.env) for a,v in zip(params,node.args)})
                bindings.update({k.arg:value(k.value,self.env) for k in node.keywords if k.arg})
                if any(v is not None for v in bindings.values()):
                    child=Visitor({**globals_,**bindings},node)
                    for stmt in fn.body:
                        child.visit(stmt)
            for raw,mode in writes(node,self.env):
                if not raw:
                    unknown.add(node.lineno)
                    continue
                path=normalize(raw)
                if root and path.startswith(normalize(str(root))+"/"):
                    path=path[len(normalize(str(root)))+1:]
                destinations[self.caller or node].add(path)
                if path not in files or files[path][1]=="append":
                    files[path]=(node.lineno,mode)

    Visitor(globals_).visit(tree)
    for path,(line,mode) in files.items():
        outside=bool(ntpath.isabs(path) or ntpath.splitdrive(path)[0] or path==".." or path.startswith("../"))
        if outside or not any(path==p or path.startswith(p+"/") or p=="." for p in permits):
            found.append(finding("permission","high",tool,line,
                "최종 이동 경로가 permission.write에 없습니다." if mode=="move" else "쓰기 경로가 permission.write에 없습니다.",
                "permission.yml과 실제 파일명·임시 경로를 대조하고 필요한 경로만 일치시키세요.",
                path="프로젝트 외부" if outside else path,key=mode))
    writers={name for name,fn in functions.items()
             if any(any(writes(c,{})) for c in ast.walk(fn) if isinstance(c,ast.Call))}
    handlers={}
    log_sites=defaultdict(set)
    for node in ast.walk(tree):
        if not isinstance(node,(ast.Try,getattr(ast,"TryStar",ast.Try))):
            continue
        for h in node.handlers:
            nested_log=any(isinstance(n,ast.ExceptHandler) and n is not h and swallowed(n)
                           for n in ast.walk(h)) and any(isinstance(n,ast.Call) and
                           label(n.func).endswith(".write") for n in ast.walk(h))
            if not swallowed(h) and not (nested_log and not any(isinstance(n,(ast.Raise,ast.Return)) for n in ast.walk(h))):
                continue
            calls=[n for s in node.body for n in ast.walk(s) if isinstance(n,ast.Call)]
            targets={destination(path,files) for c in calls for path in destinations.get(c,())}
            if len(targets)==1:
                target=next(iter(targets))
                handlers[h.lineno]=target
                if nested_log:
                    for n in ast.walk(h):
                        for path in destinations.get(n,()):
                            if path.startswith("logs/") and files[path][1]=="append":
                                log_sites[n,path].add(target)
            cleanup=calls and all(label(n.func).endswith((".unlink",".remove",".close")) for n in calls)
            unlocking=any(label(a)=="msvcrt.LK_UNLCK" for n in calls for a in n.args)
            if (cleanup or unlocking) and label(h.type) in ("OSError","IOError"):
                continue
            risk=any(any(writes(n,{})) or label(n.func) in writers or label(n.func).split(".")[-1] in
                     ("write","send","post","pay","commit","flush","fsync") for n in calls)
            found.append(finding("suppressed","warning" if risk else "info",tool,h.lineno,
                "저장 실패를 로그로만 남기며 로그 기록의 예외도 무시합니다." if nested_log else
                "저장·전송 실패가 호출자에게 전달되지 않을 수 있습니다." if risk else "넓은 예외 처리 뒤 기본값 또는 다음 단계로 넘어갑니다.",
                "정상적인 대체 처리인지 확인하고 예상 예외만 잡으세요. 실패 시 원문 대신 오류 유형을 기록하세요."))
    locks=set()
    for n in ast.walk(tree):
        if isinstance(n,ast.With):
            for ctx in n.items:
                if not isinstance(ctx.context_expr,ast.Call) or not isinstance(ctx.optional_vars,ast.Name):
                    continue
                var=ctx.optional_vars.id
                if any(isinstance(c,ast.Call) and label(c.func)=="msvcrt.locking" and c.args
                       and isinstance(c.args[0],ast.Call) and label(c.args[0].func)==var+".fileno"
                       and any(label(a) in ("msvcrt.LK_NBLCK","msvcrt.LK_LOCK") for a in c.args) for c in ast.walk(n)):
                    locks.add(ctx.context_expr.lineno)
    # An error journal must be exclusive to one operation before it can link
    # the fallback handler and its PermissionErrors back to that operation.
    links=defaultdict(set)
    for call,paths in destinations.items():
        for path in paths:
            if path.startswith("logs/"):
                links[path].update(log_sites.get((call,path)) or {None})
    journals={p:next(iter(v)) for p,v in links.items() if len(v)==1 and None not in v}
    return dict(findings=found,writes=files,locks=locks,handlers=handlers,journals=journals,
                unresolved=sorted(unknown-{line for line,_ in files.values()}))


def destination(path, files):
    if path.endswith(".tmp") and files.get(path[:-4], (None, None))[1]=="move":
        return path[:-4]
    return path


def cause_groups(items,scans):
    """Return an index over the original diagnostics. Never merge by tool alone."""
    blocked=set()
    for i in items:
        if i["kind"]=="permission" and not i.get("unverified") and i["path"]!="프로젝트 외부":
            blocked.add((i["tool"],destination(i["path"],scans[i["tool"]]["writes"])))
    groups={}
    for i in items:
        if i["severity"]=="info":
            continue
        tool=i["tool"]
        scan=scans.get(tool,{}) if not i.get("unverified") else {}
        journals=scan.get("journals",{})
        target=None
        if i["kind"]=="permission" and i["path"] in scan.get("writes",{}):
            target=destination(i["path"],scan["writes"])
        elif i["kind"]=="suppressed":
            path=scan.get("handlers",{}).get(i["line"])
            target=journals.get(path,path)
        elif i["kind"]=="repeated" and i.get("error_type")=="PermissionError":
            path=journals.get(i["file"])
            if (tool,path) in blocked:
                target=path
        if not target:
            groups[i["id"]]=dict(id=i["id"],members=[i["id"]])
            continue
        key=hashlib.sha256(json.dumps([tool,target]).encode()).hexdigest()[:20]
        if key not in groups:
            label={"app/market-control/sales_inventory_snapshot.json":"재고 스냅샷",
                   "logs/checkout_audit.jsonl":"결제서 감사 기록",
                   "reserved_units.json":"예약 정보"}.get(target,"")
            denied=(tool,target) in blocked
            title=(label+" 저장 권한 불일치").strip() if denied else (label+" 저장 누락 위험").strip()
            groups[key]=dict(id=key,title=title,members=[])
        groups[key]["members"].append(i["id"])
    return list(groups.values())


def shared_writes(scans):
    groups=defaultdict(list)
    for tool,scan in scans.items():
        for path,(line,mode) in scan["writes"].items():
            groups[path].append((tool,line,mode))
    for path,group in sorted(groups.items()):
        if len(group)<2:
            continue
        names={item[0].split("@")[0] for item in group}
        append=all(item[2]=="append" for item in group)
        known=(append and names=={"supply_batch","supply_stock"} and path=="market_input/owner_goods_usage.jsonl"
               and all(line in scans[tool]["locks"] for tool,line,_ in group))
        sites=[dict(tool=tool,line=line) for tool,line,_ in sorted(group)]
        yield finding("shared","info" if known else "warning",sites[0]["tool"],sites[0]["line"],
            "두 사입 도구의 공동 추가 기록입니다." if known else
            "여러 도구가 같은 파일에 추가 기록합니다." if append else "여러 도구가 같은 경로에 쓰며 덮어쓸 수 있습니다.",
            "공동 기록의 잠금과 중복 방지를 유지하세요." if append else
            "저장 담당을 하나로 정하거나 도구별 경로를 분리하고 동시 쓰기를 검증하세요.",
            path=path,sites=sites,key="|".join(sorted(names)),intentional=known)


def timestamp(value):
    try:
        ts=float(value)
        return ts/1000 if ts>=10**12 else ts
    except (TypeError,ValueError,OverflowError):
        try:
            d=datetime.fromisoformat(str(value).replace("Z","+00:00"))
            return (d if d.tzinfo else d.replace(tzinfo=KST)).timestamp()
        except (ValueError,OSError,OverflowError):
            return 0


def log_error(line):
    """Recognize structured errors and timestamped exception logs only."""
    if line.startswith("{"):
        try:
            row=json.loads(line)
        except (ValueError,RecursionError):
            return None
        if not isinstance(row,dict) or row.get("blocked") or row.get("rate_limited"):
            return None
        msg=row.get("exception") or row.get("error")
        if not msg and str(row.get("level","")).upper() in ("ERROR","CRITICAL"):
            msg=row.get("message")
        return (timestamp(row.get("ts",row.get("timestamp"))),str(msg)) if msg else None
    m=re.match(r"^\[?(\d{10,13}(?:\.\d+)?|\d{4}-\d\d-\d\d[ T][\d:.+Z-]+)\]?\s+(.+)",line)
    if m and re.search(r"\b(?:ERROR|CRITICAL|failed|[A-Za-z]+(?:Error|Exception))\b",m[2],re.I):
        return timestamp(m[1]),m[2]
    return None


def react_error(row):
    result=classify(row,row["action"])
    if result.kind not in ("runtime_error","business_error","transport_error"):
        return None
    for payload in (row,row.get("outcome"),row.get("observation")):
        if isinstance(payload,str):
            try:
                payload=json.loads(payload)
            except (ValueError,RecursionError):
                return result.kind,payload
        if not isinstance(payload,dict):
            continue
        for item in (payload,payload.get("result")):
            if isinstance(item,dict):
                msg=item.get("error") or item.get("exception") or item.get("blocked")
                if msg:
                    return result.kind,str(msg)
    return result.kind,result.kind


def repeat_findings(scans,project,rows,now,partial):
    groups=defaultdict(list)
    by_name={name.split("@")[0]:name for name in scans}
    def record(tool,source,line,ts,msg,category):
        if not max(now-DAY,scans[tool]["since"])<=ts<=now+1:
            return
        if re.search(r"\b(?:429|rate_limited|too_many_requests|policy_blocked)\b",msg,re.I):
            return
        # Group stable failures without putting raw messages, requests or identifiers on the board.
        text=re.sub(r"\b(?:0x[0-9a-f]+|[0-9a-f]{16,}|\d+)\b","#",msg[:512].lower())
        signature=hashlib.sha256((category+" "+text).encode()).hexdigest()[:16]
        exc=re.search(r"\b(?:PermissionError|FileNotFoundError|ValueError|OSError|KeyError|TimeoutError|TypeError|ConnectionError)\b",msg)
        title=exc[0] if exc else {"runtime_error":"실행 오류","business_error":"업무 오류",
                                  "transport_error":"통신 오류"}.get(category,"기록된 오류")
        groups[tool,source,line,signature,title].append(int(ts))
    for row in rows:
        tool=by_name.get(row.get("action")) if isinstance(row.get("action"),str) else None
        if tool:
            error=react_error(row)
            if error:
                record(tool,"logs/react.jsonl",0,timestamp(row.get("ts")),error[1],error[0])
    for tool,scan in scans.items():
        for name,(line,_) in scan["writes"].items():
            if not re.fullmatch(r"logs/[\w.-]+\.(?:log|jsonl)",name) or name in (
                    "logs/react.jsonl","logs/talk.jsonl","logs/checkout_audit.jsonl"):
                continue
            path=project/name
            try:
                if not path.is_file():
                    continue
                if path.resolve().parent!=(project.resolve()/"logs"):
                    partial.append(tool)
                    continue
                with path.open("rb") as stream:
                    stream.seek(max(0,stream.seek(0,2)-512*1024))
                    if stream.tell():
                        stream.readline()
                    data=stream.read(512*1024)
                for raw in data.decode("utf8","replace").splitlines():
                    entry=log_error(raw.strip())
                    if entry:
                        record(tool,name,line,*entry,"log")
            except OSError:
                partial.append(tool)
    for (tool,source,line,signature,title),times in groups.items():
        if len(times)>=LIMIT:
            yield finding("repeated","high" if title=="PermissionError" else "warning",tool,line,
                f"{title} 동일 유형 {len(times)}회",
                "쓰기 권한과 임시 파일 경로를 먼저 대조하세요." if title=="PermissionError" else
                "동일 입력에서 재현하고 원인을 수정한 뒤 새 기록을 확인하세요.",
                source=source,key=signature,count=len(times),last_at=max(times),error_type=title)


def report(scans,project,rows,previous,now,partial):
    issues=[i for s in scans.values() for i in s["findings"]]
    issues.extend(shared_writes(scans))
    issues.extend(repeat_findings(scans,project,rows,now,partial))
    old={i["id"]:i for i in previous.get("findings",[]) if isinstance(i,dict) and "id" in i}
    current={i["id"]:i for i in issues}
    for key,item in current.items():
        item["first_at"]=old.get(key,{}).get("first_at",now)
    cleared=[v for v in previous.get("cleared",[]) if isinstance(v,dict)
             and v.get("id") not in current and v.get("cleared_at",0)>=now-DAY]
    # A partial read does not establish that an issue went away.
    for key,item in old.items():
        if key in current:
            continue
        if partial:
            current[key]=dict(item,unverified=True)
        elif item.get("severity")!="info":
            cleared.append(dict(item,cleared_at=now))
    items=sorted(current.values(),key=lambda i:(LEVELS.index(i["severity"]),i["tool"],i["line"]))
    return dict(updated_at=now,threshold=LIMIT,partial=sorted(set(partial)),checked=len(scans),
                counts={k:sum(i["kind"]==k for i in items) for k in KINDS},
                unresolved={t:s["unresolved"] for t,s in scans.items() if s["unresolved"]},
                findings=items,groups=cause_groups(items,scans),
                cleared=sorted(cleared,key=lambda i:-i["cleared_at"])[:20])
