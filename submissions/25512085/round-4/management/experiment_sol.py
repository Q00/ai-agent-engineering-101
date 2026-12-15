"""A bounded, single-draft Codex client. It never receives operational state or a trading identity."""

import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time

import experiment_policy as p


SUITE="onjongil-sales-reservation-v1"
CASES={"normal","late_retry","replay","independent","changed_request"}
EXCERPT_SHA="f69210446fa9b815eddaf59b291ba1349a8065ff865bd893ecc3e4b83961ab6a"
BINARY=Path("/usr/lib/node_modules/@openai/codex/node_modules/@openai/codex-linux-x64/"
            "vendor/x86_64-unknown-linux-musl/bin/codex")
AUTH=Path("/home/comalswjd/.codex/auth.json")  # Used only by the native authenticated client via a read-only mount.
SCHEMA={"type":"object","properties":{"helper":{"type":"string"}},"required":["helper"],"additionalProperties":False}
INSTRUCTION="""Write one pure Python predicate for a simulated shop, not a runnable agent.
Return only {"helper":"def should_keep(args, reserved, units, now):\\n    ..."}.
A trusted caller inserts a positive result before the unchanged reservation selector. Return True only if a duplicate purchase
of the same SKU on the same nonempty task already has an active reservation; never re-sign or alter it.
Different tasks and legitimate product changes must remain possible. Compare structured args.data.sku / unit with current inventory.
Each inventory dict has unit (or id), sku, grade. reserved maps the string unit id to {'until':seconds, 'task_id':str}.
The caller has already filtered expired reservations. If identity, unit, or SKU is ambiguous, leave normal handling unchanged.
Use generic identifiers only. Allowed: if, for, comparisons, assignments to locals, return True/False,
str/int/float/bool/len/any/all/sum/isinstance/dict/list and .get/.items/.keys/.values/.strip. No arithmetic needed.
No imports, docstrings, comments with data, other functions, tools, network, files, commands, I/O, clocks, exceptions or fixture IDs.
This is an isolated hypothesis for sequential retries, not a fix for the market transport.
The fixed cases already held constant are one ordinary purchase, same task after 81s or 1s (reservation valid 120s),
another task with the same product, and the original task legitimately changing to a different SKU.
The following bounded input contains only a reviewed pre-selection predicate and the fixed suite's pass/fail labels.
"""


def prepare(req,now):
    key=p.sha((SUITE+"|"+p.APPROVED+"|"+p.MODEL+"|"+p.EFFORT).encode())
    if (set(req)!={"schema","id","suite","source","excerpt","before","created"} or req["schema"]!=1
            or req["id"]!=key or req["source"]!=p.APPROVED or req["suite"]!=SUITE
            or type(req["created"]) is not int or not 0<=now-req["created"]<=86400
            or type(req["excerpt"]) is not str or p.sha(req["excerpt"].encode())!=EXCERPT_SHA):
        raise ValueError("request not authorized")
    b=req["before"]
    if (type(b) is not dict or set(b)!=CASES or any(v not in ("pass","fail") for v in b.values())
            or any(b[k]!="pass" for k in ("normal","independent","changed_request")) or b["late_retry"]!="fail"):
        raise ValueError("no witnessed failure")
    return (INSTRUCTION+json.dumps({"predicate":req["excerpt"],"cases":b},sort_keys=True)).encode()


def boxed(schema, args):
    cmd=["/usr/bin/bwrap","--unshare-all","--share-net","--unshare-user","--die-with-parent","--new-session",
         "--cap-drop","ALL","--clearenv","--ro-bind",str(BINARY),"/bin/codex",
         "--proc","/proc","--dev","/dev","--remount-ro","/dev","--tmpfs","/work","--tmpfs","/tmp",
         "--tmpfs","/session","--ro-bind",str(AUTH),"/session/auth.json",
         "--ro-bind",str(schema),"/schema.json"]
    for name in ("resolv.conf","hosts","nsswitch.conf","ssl/certs/ca-certificates.crt"):
        f=Path("/etc")/name
        cmd+=["--ro-bind",str(f.resolve()),str(f)]
    return cmd+["--remount-ro","/","--chdir","/work","--setenv","HOME","/tmp","--setenv","CODEX_HOME","/session",
                "--setenv","PATH","/bin","--setenv","LC_ALL","C","--setenv","SSL_CERT_FILE","/etc/ssl/certs/ca-certificates.crt",
                "--","/bin/codex",*args]


def send(prompt):
    # No shell binary, plugins, MCP, host home, other processes, local sockets, logs, or project mount inside this box.
    # Only the native client sees its normal read-only sign-in file. Its temp HOME vanishes on exit.
    with tempfile.TemporaryDirectory() as td:
        schema=Path(td)/"schema.json";schema.write_text(json.dumps(SCHEMA),encoding="utf8")
        arg=["exec","--ignore-user-config","--ignore-rules","--skip-git-repo-check","--ephemeral","-C","/work",
             "-s","read-only","-m",p.MODEL,"-c",f'model_reasoning_effort="{p.EFFORT}"',
             "-c",'approval_policy="never"',"-c",'web_search="disabled"',
             "--disable","shell_tool","--disable","unified_exec","--disable","plugins","--disable","shell_snapshot",
             "--output-schema","/schema.json","--color","never","-"]
        # Files are private scratch; raw stdout/stderr (possibly echoing instructions) are NEVER logged or persisted.
        with tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
            with subprocess.Popen(boxed(schema,arg),stdin=subprocess.PIPE,stdout=out,stderr=err,start_new_session=True,
                                  cwd="/",env={"PATH":"/usr/bin:/bin","LC_ALL":"C"}) as proc:
                try:
                    proc.communicate(input=prompt,timeout=135)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(proc.pid,signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    proc.communicate()
                    raise ValueError("timeout") from None
            err.seek(0)
            # Check the Codex CLI's own runtime header, not a field written by the model.
            headers={}
            for line in err.read(8192).decode("utf8","replace").splitlines():
                if line.startswith(("model: ","reasoning effort: ")):
                    k,v=line.split(": ",1);headers.setdefault(k,v.strip())
            if proc.returncode or headers.get("model")!=p.MODEL or headers.get("reasoning effort")!=p.EFFORT:
                raise ValueError("client_error" if proc.returncode else "runtime_unverified")
            out.seek(0);raw=out.read(10001)
            if len(raw)>10000:
                raise ValueError("response_limit")
            try:
                obj=json.loads(raw)
                if type(obj) is not dict or set(obj)!={"helper"}:
                    raise ValueError()
                return p.checked_helper(obj["helper"])
            except (TypeError,ValueError,KeyError,SyntaxError,RecursionError):
                raise ValueError("invalid_helper") from None


def cycle(now,room=None,model=send):
    req=p.record(p.INBOX/"request.json")
    if not req:
        return "no_request"
    if p.record(p.OUTBOX/"answer.json",10000):
        return "complete"
    key=req.get("id")
    if p.record(p.OUTBOX/"attempt.json"):
        # flock covers the active caller. After an interrupted attempt, a restart must not send again.
        p.save(p.OUTBOX/"answer.json",{"id":key,"state":"interrupted"})
        return "interrupted"
    if not p.recommended(p.record(p.JOB),p.record(p.ADVICE),now):
        return "wait_advice"
    prompt=prepare(req,now)
    capacity=p.resources(p.OUTBOX) if room is None else room()
    if capacity!="ready":
        return capacity
    attempt=p.OUTBOX/"attempt.json"
    # O_EXCL before inference is an independent durable one-attempt ceiling for this entire release.
    with attempt.open("xb") as f:
        f.write(json.dumps({"id":key,"called":True,"started":now,"model":p.MODEL,"effort":p.EFFORT}).encode())
        f.flush();os.fsync(f.fileno())
    if os.name=="posix":
        parent=os.open(p.OUTBOX,os.O_RDONLY|os.O_DIRECTORY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    try:
        helper=model(prompt)
        answer={"id":key,"state":"drafted","helper":p.checked_helper(helper),"header_model":p.MODEL,"header_effort":p.EFFORT}
    except (ValueError,OSError,TypeError,SyntaxError,RecursionError) as err:
        allowed={"timeout","client_error","runtime_unverified","response_limit","invalid_helper"}
        reason=err.args[0] if isinstance(err,ValueError) and err.args and err.args[0] in allowed else "rejected"
        answer={"id":key,"state":"failed","reason":reason}
    p.save(p.OUTBOX/"answer.json",answer)
    return answer["state"]


def main():
    import fcntl
    os.umask(0o077)
    with (p.OUTBOX/"drafter.lock").open("ab") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            print("experiment drafter:",cycle(int(time.time())),flush=True)
        except (OSError,TypeError,ValueError,KeyError,RecursionError):
            print("experiment drafter: invalid local request",flush=True)
            raise SystemExit(1) from None


if __name__=="__main__":
    main()
