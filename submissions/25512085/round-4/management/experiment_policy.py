"""One reviewed target and one family of offline experiments. No install or forge interface."""

import ast
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

ROOT = Path("/home/comalswjd/round4-work/submissions/25512085/round-4")
BASE = ROOT/".kit/shop_experiment"
LIVE = ROOT/"tools/sales_handler/logic.py"
REPORT = ROOT/"app/shop-management/experiments/data/report.json"
INBOX, OUTBOX, STATE = BASE/"input", BASE/"output", BASE/"state"
ADVICE = Path("/run/onjongil-mgmt-adviser/advice.json")
JOB = Path("/run/onjongil-mgmt-input/job.json")
APPROVED = "0e6b0cfb6b36e7f315368d914712ee15ee5c17299231e75be76a496d2630ed93"
MODEL, EFFORT = "gpt-6.2-sol", "medium"
RAM_MIN, DISK_MIN = 1024, 1024  # MiB available, not total capacity
MIB = 1024**2
MANDATE = ("delivery_repeats","late_reply")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path, cap):
    if path.is_symlink() or not path.is_file():
        raise ValueError("expected regular artifact")
    with path.open("rb") as f:
        b = f.read(cap+1)
    if len(b)>cap:
        raise ValueError("artifact too large")
    return b


def record(path, cap=8192):
    if not path.exists():
        return {}
    obj = json.loads(read(path,cap))
    if type(obj) is not dict:
        raise ValueError("not a record")
    return obj


def write(path, data, mode=0o600, cap=32768):
    if len(data)>cap or path.is_symlink():
        raise ValueError("invalid output")
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
            tmp = Path(f.name)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        tmp.chmod(mode)
        os.replace(tmp,path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def save(path, obj, mode=0o600, cap=16384):
    write(path,(json.dumps(obj,ensure_ascii=True,allow_nan=False,separators=(",",":"))+"\n").encode(),mode,cap)


def recommended(job, adv, now):
    def fresh(obj, field, seconds):
        v=obj.get(field)
        return type(v) is int and 0<=now-v<=seconds
    options=job.get("options")
    return (job.get("schema")==adv.get("schema")==1 and job.get("ready") is True
            and type(options) is list and 1<=len(options)<=16
            and all(type(x) is str and x.isascii() and len(x)<=64 for x in options)
            and MANDATE[0] in options
            and sha(json.dumps(options,separators=(",",":")).encode())==job.get("ticket")==adv.get("ticket")
            and adv.get("state")=="model_confirmed" and (adv.get("code"),adv.get("test"))==MANDATE
            and fresh(job,"observed",300) and fresh(adv,"updated",300) and fresh(adv,"decision_at",86400))


def resources(path):
    """Admit only if the sales bridge exists and has no established client. No network calls."""
    try:
        mem=next(int(line.split()[1])//1024 for line in Path("/proc/meminfo").read_text().splitlines()
                 if line.startswith("MemAvailable:"))
        disk=shutil.disk_usage(path).free//MIB
        if disk<DISK_MIN or mem<RAM_MIN:
            return "capacity_wait"
        listening=False
        for f in (Path("/proc/net/tcp"),Path("/proc/net/tcp6")):
            if f.exists():
                for line in f.read_text().splitlines()[1:]:
                    a=line.split()
                    if a[1].endswith(":2328"):
                        if a[3]=="01":
                            return "sales_busy"
                        listening |= a[3]=="0A"
        return "ready" if listening else "sales_busy"
    except (OSError,ValueError,IndexError,StopIteration):
        return "capacity_wait"


_NODES = (ast.Module,ast.FunctionDef,ast.arguments,ast.arg,ast.If,ast.For,ast.Continue,ast.Break,
          ast.Assign,ast.Return,ast.Name,ast.Load,ast.Store,ast.Constant,ast.BoolOp,ast.And,ast.Or,
          ast.UnaryOp,ast.Not,ast.Compare,ast.Eq,ast.NotEq,ast.In,ast.NotIn,ast.Is,ast.IsNot,
          ast.Gt,ast.GtE,ast.Lt,ast.LtE,ast.Call,ast.Attribute,ast.Subscript,ast.Dict,ast.List,
          ast.Tuple,ast.GeneratorExp,ast.ListComp,ast.SetComp,ast.comprehension,ast.IfExp)
_METHODS = {"get","items","values","keys","strip"}
_FUNCS = {"str","int","float","bool","len","any","all","sum","isinstance","dict","list"}
_FIELDS = {"","task","task_id","data","sku","unit","id","until","qty","min_grade","grade",
           "history","context_id","text","you","them","checkouts","total_price"}


def checked_helper(text):
    if type(text) is not str or not 1<=len(text.encode())<=5000:
        raise ValueError("helper size")
    tree=ast.parse(text)
    if len(tree.body)!=1 or not isinstance(tree.body[0],ast.FunctionDef):
        raise ValueError("one predicate required")
    fn=tree.body[0]; a=fn.args
    if (fn.name!="should_keep" or [v.arg for v in a.args]!=["args","reserved","units","now"] or
        a.posonlyargs or a.kwonlyargs or a.vararg or a.kwarg or a.defaults or a.kw_defaults or
        fn.decorator_list or fn.returns or any(v.annotation for v in a.args)):
        raise ValueError("wrong predicate interface")
    nodes=list(ast.walk(tree))
    if len(nodes)>520 or not any(isinstance(n,ast.Return) for n in nodes):
        raise ValueError("predicate limit")
    for n in nodes:
        if type(n) not in _NODES or (isinstance(n,ast.FunctionDef) and n is not fn):
            raise ValueError("not a bounded data predicate")
        if isinstance(n,ast.Name) and (not n.id.isascii() or n.id.startswith("_") or n.id=="should_keep"
                                       or (isinstance(n.ctx,ast.Store) and n.id in _FUNCS)):
            raise ValueError("invalid name")
        if isinstance(n,ast.Attribute) and (n.attr not in _METHODS or not isinstance(n.ctx,ast.Load)):
            raise ValueError("invalid attribute")
        if isinstance(n,ast.Call) and not (isinstance(n.func,ast.Name) and n.func.id in _FUNCS or
                                         isinstance(n.func,ast.Attribute) and n.func.attr in _METHODS):
            raise ValueError("invalid call")
        if isinstance(n,ast.Subscript) and not isinstance(n.ctx,ast.Load):
            raise ValueError("mutation not allowed")
        if isinstance(n,ast.Constant) and not (n.value is None or type(n.value) is bool
                or type(n.value) is int and n.value in (0,1) or type(n.value) is str and n.value in _FIELDS):
            raise ValueError("non-contract literal")
    return ast.unparse(fn)+"\n"


def splice(source, helper):
    if sha(source)!=APPROVED:
        raise ValueError("source requires manual review")
    text=source.decode("utf-8")
    run=next(n for n in ast.parse(text).body if isinstance(n,ast.FunctionDef) and n.name=="run")
    marker=next(n for n in run.body if isinstance(n,ast.FunctionDef) and n.name=="ok")
    lines=text.splitlines(keepends=True)
    indent=lines[marker.lineno-1][:marker.col_offset]
    if not (1<=len(indent)<=8 and indent==" "*len(indent)
            and lines[marker.lineno-1][len(indent):].startswith("def ok(")):
        raise ValueError("insertion point changed")
    lines[marker.lineno-1:marker.lineno-1]=[
        indent+"if should_keep(args, reserved, us, now) is True:\n",
        indent+"    return {'state':'completed','reply':'같은 요청의 기존 예약을 유지합니다.'}\n"]
    candidate="".join(lines)+"\n\n"+checked_helper(helper)
    ast.parse(candidate)
    return candidate


def excerpt(source):
    """Only this reviewed, data-independent part of the source goes to the external model."""
    if sha(source)!=APPROVED:
        raise ValueError("unreviewed input")
    run=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=="run")
    return ast.unparse(next(n for n in run.body if isinstance(n,ast.FunctionDef) and n.name=="ok"))
