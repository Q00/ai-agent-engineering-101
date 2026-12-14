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
        def __init__(self,env,follow=True):
            self.env=dict(env)
            self.follow=follow

        def visit_FunctionDef(self,node):
            scope=Visitor(self.env,self.follow)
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
            if fn and self.follow:
                # Follow one layer of local helpers such as save(path,tmp,data).
                params=fn.args.posonlyargs+fn.args.args
                bindings={a.arg:None for a in params+fn.args.kwonlyargs}
                bindings.update({a.arg:value(v,self.env) for a,v in zip(params,node.args)})
                bindings.update({k.arg:value(k.value,self.env) for k in node.keywords if k.arg})
                if any(v is not None for v in bindings.values()):
                    child=Visitor({**globals_,**bindings},False)
                    for stmt in fn.body:
                        child.visit(stmt)
            for raw,mode in writes(node,self.env):
                if not raw:
                    unknown.add(node.lineno)
                    continue
                path=normalize(raw)
                if root and path.startswith(normalize(str(root))+"/"):
                    path=path[len(normalize(str(root)))+1:]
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
    for node in ast.walk(tree):
        if not isinstance(node,(ast.Try,getattr(ast,"TryStar",ast.Try))):
            continue
        for h in node.handlers:
            if not swallowed(h):
                continue
            calls=[n for s in node.body for n in ast.walk(s) if isinstance(n,ast.Call)]
            cleanup=calls and all(label(n.func).endswith((".unlink",".remove",".close")) for n in calls)
            if cleanup and label(h.type) in ("OSError","IOError"):
                continue
            risk=any(any(writes(n,{})) or label(n.func).split(".")[-1] in
                     ("write","send","post","pay","commit","flush","fsync") for n in calls)
            found.append(finding("suppressed","warning" if risk else "info",tool,h.lineno,
                "저장·전송 실패가 호출자에게 전달되지 않을 수 있습니다." if risk else "넓은 예외 처리 뒤 기본값 또는 다음 단계로 넘어갑니다.",
                "정상적인 대체 처리인지 확인하고 예상 예외만 잡으세요. 실패 시 원문 대신 오류 유형을 기록하세요."))
    return dict(findings=found,writes=files,unresolved=sorted(unknown-{line for line,_ in files.values()}))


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
        known=append and names=={"supply_batch","supply_stock"} and path=="market_input/owner_goods_usage.jsonl"
        sites=[dict(tool=tool,line=line) for tool,line,_ in sorted(group)]
        yield finding("shared","info" if append else "warning",sites[0]["tool"],sites[0]["line"],
            "두 사입 도구의 공동 추가 기록입니다." if known else
            "여러 도구가 같은 파일에 추가 기록합니다." if append else "여러 도구가 같은 경로에 쓰며 덮어쓸 수 있습니다.",
            "공동 기록의 잠금과 중복 방지를 유지하세요." if append else
            "저장 담당을 하나로 정하거나 도구별 경로를 분리하고 동시 쓰기를 검증하세요.",
            path=path,sites=sites,key="|".join(sorted(names)),intentional=known)
