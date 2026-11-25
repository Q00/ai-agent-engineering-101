"""Guarded first install of the internal acceptance gate. Not an install/promotion utility for shop tools."""

import argparse
import asyncio
import fcntl
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import urlopen

import acceptance_worker as w
from acceptance_archive import Archive
from acceptance_rules import need, sha, strict_json


ST=Path(__file__).resolve().parent
ROOT=w.ROOT
WEB=w.FEED.parent.parent
MENU=WEB.parent/"index.html"
LAB=w.qa.RELEASE/"experiment_lab.py"
ADVISER=ROOT/".kit/shop_management/release/adviser.py"
ADVUNIT="onjongil-mgmt-adviser.service"
NAMES=("onjongil-acceptance.service","onjongil-acceptance.timer","onjongil-acceptance-attest.service")
OTHER=("onjongil-mj-observer.service","onjongil-mgmt-evidence.service")
RUNTIME=w.MEM.parent
INTAKE=Path("/var/lib/onjongil-acceptance-intake")
CODE=("acceptance_archive.py","acceptance_rules.py","acceptance_gate.py","acceptance_worker.py","acceptance_attest.py",
      "acceptance_nomination.py",
      "experiment_policy.py","experiment_cases.py","codedesk_sandbox.py","codedesk_test_runner.py",
      "check_saved.py","fixture.py","oracle.py","CONTRACT.md")
FILES={*CODE,*NAMES,"index.html","queue.js","menu.html","experiment_lab.py","adviser.py","install_acceptance.py","upgrade_acceptance.py",
       "evidence_worker.py","ledger_evidence.py","log_evidence.py",
       "experiment_policy.py","experiment_cases.py","manager_policy.py","test_acceptance_gate.py",
       "test_acceptance_archive.py","test_acceptance_feedback.py","test_acceptance_nomination.py","test_seed.json"}
OLDHASH={MENU:"0b0623561d782835fb6335e2a72ac21ba1332ac43c8b01295ff8964c5129ba0e",
         LAB:"a97efc5093748d88a0bcc2f65f63d66940549b49e2d89cd5447cc2e68b51118e",
         ADVISER:"57ca3018ce41b15b345a15ae50a62f89d8a2871e0fd4e4ee22614d29b1459851"}


def cmd(*a,data=None,check=True,timeout=330):
    z=subprocess.run(a,input=data,capture_output=True,timeout=timeout)
    if check and z.returncode:
        raise RuntimeError(f"{Path(a[0]).name} exit={z.returncode}; inspect named service only")
    return z.stdout.decode().strip()


def prop(n,k):
    return cmd("systemctl","show",n,"-p",k,"--value",check=False)


def ctl(action,*names):
    need(all(n in NAMES or (n==ADVUNIT and action=="restart") for n in names))
    cmd("sudo","-n","systemctl",action,*names)


def rootunit(n,h,add):
    need(n in NAMES)
    code="""import hashlib,os,sys
n,h,op=sys.argv[1:];assert n in ('onjongil-acceptance.service','onjongil-acceptance.timer','onjongil-acceptance-attest.service')
p='/etc/systemd/system/'+n
if op=='add':
 d=sys.stdin.buffer.read(8193);assert len(d)<=8192 and hashlib.sha256(d).hexdigest()==h
 with os.fdopen(os.open(p,os.O_WRONLY|os.O_NOFOLLOW|os.O_CREAT|os.O_EXCL,0o644),'wb') as f:
  f.write(d);f.flush();os.fsync(f.fileno())
else:
 assert not os.path.islink(p) and hashlib.sha256(open(p,'rb').read()).hexdigest()==h;os.unlink(p)
"""
    cmd("sudo","-n","/usr/bin/python3","-I","-B","-S","-c",code,n,h,"add" if add else "rollback",
        data=(ST/n).read_bytes() if add else b"")


def provision_registry(code_hash):
    # No privilege policy is added. The only privileged operation later is a deliberate offline evaluation nomination.
    import base64
    baseline=w.fixed_base()
    bundle=json.dumps([base64.b64encode((ST/"acceptance_nomination.py").read_bytes()).decode(),
                       base64.b64encode(baseline).decode()]).encode()
    code="""import os,sys,base64,json,hashlib,pathlib
p=pathlib.Path('/var/lib/onjongil-acceptance-intake')
assert p.parent.resolve()==p.parent and not os.path.lexists(p) and p.parent.stat().st_uid==0
b,base=[base64.b64decode(x,validate=True) for x in json.loads(sys.stdin.buffer.read(100_000))]
assert hashlib.sha256(b).hexdigest()==sys.argv[1] and len(b)<=55000
assert hashlib.sha256(base).hexdigest()=='0e6b0cfb6b36e7f315368d914712ee15ee5c17299231e75be76a496d2630ed93'
for d in (p,p/'jobs',p/'objects'):
 d.mkdir(mode=0o700);os.chown(d,0,1002);d.chmod(0o750)
for name,data,g,mode in [('register.py',b,0,0o555),('baseline.py',base,1002,0o440)]:
 with (p/name).open('xb') as f:
  f.write(data);f.flush();os.fchown(f.fileno(),0,g);os.fchmod(f.fileno(),mode);os.fsync(f.fileno())
"""
    cmd("sudo","-n","/usr/bin/python3","-I","-B","-S","-c",code,code_hash,data=bundle)


def archive_registry(code_hash):
    # Roll back only a newly installed, still-empty registry. Preserve any submitted operator records.
    code="""import os,sys,hashlib,pathlib,time
p=pathlib.Path('/var/lib/onjongil-acceptance-intake')
assert p.resolve()==p and p.stat().st_uid==0 and hashlib.sha256((p/'register.py').read_bytes()).hexdigest()==sys.argv[1]
assert not (p/'current').exists() and not any((p/'jobs').iterdir()) and not any((p/'objects').iterdir())
dst=p.with_name(p.name+'.not-activated-'+str(time.time_ns()));assert not os.path.lexists(dst);p.rename(dst)
"""
    cmd("sudo","-n","/usr/bin/python3","-I","-B","-S","-c",code,code_hash)


def actors():
    matches=[]
    for d in Path("/proc").glob("[0-9]*"):
        try:
            if (d/"cwd").resolve()!=ROOT.parents[2]:continue
            args=(d/"cmdline").read_bytes().split(b"\0")
            if b"run" in args and b"submissions/25512085/round-4" in args and any(x.endswith(b"/agent_kit.py") for x in args):
                matches.append((int(d.name),(d/"stat").read_text().rsplit(") ",1)[1].split()[19]))
        except OSError:continue
    need(len(matches)==1,"shop_identity")
    ids=tuple(prop(n,"MainPID") for n in OTHER)
    need(all(x.isdigit() and int(x)>1 for x in ids),"existing_manager_inactive")
    return matches[0],ids


def write(path,data):
    with path.open("xb") as f:
        f.write(data);f.flush();os.fsync(f.fileno())


def replace(path,before,after):
    need(path.resolve()==path and path.read_bytes()==before,"existing file changed")
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        f.write(after);f.flush();os.fsync(f.fileno());tmp=Path(f.name)
    try:
        tmp.chmod(stat.S_IMODE(path.stat().st_mode));need(path.read_bytes()==before);os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)


def replace_lab(before,after):
    with (w.qa.BASE/"state/lab.lock").open("rb") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);replace(LAB,before,after)


def unauth():
    vals=[]
    for n in ("index.html","queue.js","data/queue.json","data/check.json","data/attest.json",
              "data/proof/0/begin.json","data/proof/0/k01.json","data/proof/0/answer.json"):
        try:
            with urlopen("http://127.0.0.1:8800/shop-management/approval-review/"+n,timeout=4) as out:vals.append(out.status)
        except HTTPError as e:vals.append(e.code)
    need(vals==[401]*8,"live gate")
    return vals


async def owner():
    import httpx
    sys.path.insert(0,str(ROOT.parents[2]/"scripts/round4"))
    import miniapp
    with tempfile.TemporaryDirectory(dir=ST) as d:
        p=Path(d);(p/"app").symlink_to(ROOT/"app",target_is_directory=True)
        key=secrets.token_urlsafe(20)
        app=miniapp.app(p,SimpleNamespace(app_tools={}),SimpleNamespace(tools={}),None,key=key)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://localhost") as c:
            base="/shop-management/approval-review/"
            need((await c.get(base+"data/queue.json")).status_code==401,"test gate")
            c.cookies.set(miniapp.COOKIE,key)
            for n in ("index.html","queue.js","data/queue.json"):
                z=await c.get(base+n);need(z.status_code==200 and z.content==(WEB/n).read_bytes(),"owner resource")
            m=await c.get("/shop-management/index.html");need(m.status_code==200 and b"./approval-review/index.html" in m.content)
            for lane in (0,1,2,3):
                url=base+f"data/proof/{lane}/"
                prior=await c.get(url+"answer.json");need(prior.status_code==200)
                serial=prior.json()["serial"]; numbers=sorted(secrets.SystemRandom().sample(range(256),16))
                expected=bytes(numbers).hex()
                for marker in ["begin",*(f"k{x:02x}" for x in numbers),"end"]:
                    z=await c.get(url+marker+".json");need(z.status_code==200 and z.json()=={"schema":1})
                for _ in range(40):
                    att=await c.get(url+"answer.json");val=att.json()
                    if att.status_code==200 and val["serial"]!=serial and val.get("nonce")==expected and val["id"] is None:break
                    await asyncio.sleep(.05)
                else:raise RuntimeError("authenticated per-read challenge did not bind")


def observed():
    mem=strict_json(w.MEM.read_bytes());feed=strict_json(w.FEED.read_bytes())
    need(mem["state"]=="hold" and mem["reasons"]==["recovery","qty","grade"] and
         0<=time.time()-mem["checked_at"]<=300 and feed["items"]==[] and feed["checked_at"]==mem["checked_at"],"wrong decision")
    uri=(w.STATE/"history.sqlite3").as_uri()+"?mode=ro"
    with sqlite3.connect(uri,uri=True) as db:
        need(db.execute("PRAGMA quick_check").fetchone()[0]=="ok")
        rows=db.execute("SELECT outcome,reasons,basic_count,extra_count,origin FROM decisions").fetchall()
        need(len(rows)==1 and rows[0][:4]==("hold",'["recovery","qty","grade"]',5,1)
             and db.execute("SELECT count(*) FROM requests").fetchone()[0]==0 and
             db.execute("SELECT count(*) FROM intake WHERE disposition='hold'").fetchone()[0]==1,"private history mismatch")
    files=list((w.HOME/"archive/results").glob("*.jsonl"));need(len(files)==1)
    raw=files[0].read_bytes();lines=[strict_json(x) for x in raw.splitlines()]
    need(len(lines)==len({x["id"] for x in lines}) and sum(x["data"]["step"]=="decision" for x in lines)==1)
    seed=strict_json(w.LEGACY.read_bytes());tr=[x["data"] for x in lines if "trial" in x["data"]];need(len(tr)==6)
    for x in tr:need(x["observed"]==seed["supplement"][x["side"]]["concurrent"]["trials"][x["trial"]-1])
    for s in ("baseline","candidate"):
        for k in w.EXTRA:
            found=[v["data"] for v in lines if v["data"]["step"]==f"extra:{s}:{k}"]
            need(len(found)==1 and (found[0].get("observed")==seed["supplement"][s][k] if k!="concurrent" else
                                   found[0]["result"]==seed["supplement"][s][k]["status"]))
    objs=sorted((w.HOME/"archive/objects").glob("*"))
    need(all(w.qa.digest(x)==x.name for x in objs) and {w.SRC,w.qa.CAND,w.SEED}.issubset({f.name for f in objs}))
    need(all(not f.stat().st_mode&0o077 for f in [*objs,*files,w.STATE/"history.sqlite3"]))
    return {"rows":len(lines),"size":len(raw),"file":files[0].name,"file_sha":sha(raw),"trials":len(tr),
            "objects":len(objs),"object_bytes":sum(x.stat().st_size for x in objs),"queue":len(feed["items"])}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--manifest",required=True)
    opts=parser.parse_args();os.umask(0o077)
    need(os.getuid()==1001 and ST.parent==ROOT/".deploy" and ST.name.startswith("acceptance-ro-"),"unexpected deploy path")
    manifest=w.read(ST/"manifest.json",16384);need(sha(manifest)==opts.manifest)
    h=strict_json(manifest);need(set(h)==FILES)
    for n,v in h.items():need(w.qa.digest(ST/n)==v,"stage changed")
    for src,oldhash in OLDHASH.items():need(w.qa.digest(src)==oldhash,"release preflight hash")
    seedpath=ROOT/".deploy/owner-recheck-20261125-01/summary.json"
    seed=w.read(seedpath,8192);need(sha(seed)==w.SEED==h["test_seed.json"])
    seedmeta=strict_json(seed);need(seedmeta["candidate"]==w.qa.CAND and seedmeta["source"]==w.SRC)
    need(not any(os.path.lexists(d) or d.resolve()!=d for d in (w.HOME,WEB,w.INCOMING,RUNTIME,INTAKE)),"destination exists")
    for n in NAMES:
        need(prop(n,"LoadState")=="not-found" and not os.path.lexists(Path("/etc/systemd/system")/n))
    need(prop(ADVUNIT,"ActiveState")=="active" and w.qa.digest(ADVISER)==OLDHASH[ADVISER])
    old={p:p.read_bytes() for p in OLDHASH};new={MENU:(ST/"menu.html").read_bytes(),
         LAB:(ST/"experiment_lab.py").read_bytes(),ADVISER:(ST/"adviser.py").read_bytes()}
    link=[s for s in new[MENU].splitlines(keepends=True) if b'href="./approval-review/index.html"' in s]
    need(len(link)==1 and new[MENU].replace(link[0],b"",1)==old[MENU],"not a link-only menu update")
    for p,n in ((MENU,"before-menu.html"),(LAB,"before-lab.py"),(ADVISER,"before-adviser.py")):write(ST/n,old[p])
    ref=actors();proof=w.qa.fingerprints();previous_html=w.qa.digest(WEB.parent/"experiments/owner-review-20261125-01.html")
    unauth()
    made=[];units=[];changed=[];registry=False
    try:
        provision_registry(h["acceptance_nomination.py"]);registry=True
        for d in (w.HOME,WEB,w.INCOMING):
            d.mkdir(mode=0o700);made.append(d)
        for d in (w.HOME/"release",w.HOME/"archive",w.STATE,w.HOME/"scratch",w.FEED.parent):d.mkdir(mode=0o700)
        for n in CODE:
            f=w.HOME/"release"/n;write(f,(ST/n).read_bytes());f.chmod(0o400)
        for n in ("index.html","queue.js"):write(WEB/n,(ST/n).read_bytes())
        write(w.FEED.parent/"check.json",b'{"schema":1}\n')
        import acceptance_attest
        acceptance_attest.layout(w.FEED.parent/"proof")
        a=Archive(w.HOME/"archive")
        try:need(a.blob(seed)==w.SEED,"seed archival failure")
        finally:a.close()
        cmd("systemd-analyze","verify",*(str(ST/n) for n in NAMES))
        for n in NAMES:rootunit(n,h[n],True);units.append(n)
        ctl("daemon-reload");ctl("start",NAMES[0])
        first=observed();print("First decision: hold; candidate basic 5/5, supplementary 1/4; owner requests 0.",first,flush=True)
        replace_lab(old[LAB],new[LAB]);changed.append(LAB)
        prior_adviser=prop(ADVUNIT,"MainPID")
        replace(ADVISER,old[ADVISER],new[ADVISER]);changed.append(ADVISER)
        ctl("restart",ADVUNIT)
        until=time.monotonic()+40;advice=None
        while time.monotonic()<until:
            try:advice=strict_json(Path("/run/onjongil-mgmt-adviser/advice.json").read_bytes())
            except (OSError,ValueError):advice=None
            if advice and advice.get("history_gate")=={"state":"hold","blocked":True}:break
            time.sleep(1)
        need(advice and advice.get("history_gate")=={"state":"hold","blocked":True} and
             (advice.get("code"),advice.get("test"))!=("delivery_repeats","late_reply"),"adviser did not consume private history")
        ctl("start",NAMES[0]);second=observed();need(first==second,"duplicate evidence on service restart")
        ctl("start",NAMES[2])
        limit=time.monotonic()+12
        while not (w.FEED.parent/"attest.json").is_file() and time.monotonic()<limit:time.sleep(.2)
        need(prop(NAMES[2],"ActiveState")=="active" and (w.FEED.parent/"attest.json").is_file(),"no read verifier")
        replace(MENU,old[MENU],new[MENU]);changed.append(MENU)
        asyncio.run(owner());unauth()
        ctl("enable",NAMES[1],NAMES[2]);ctl("start",NAMES[1])
        need(prop(NAMES[1],"ActiveState")=="active" and cmd("systemctl","is-enabled",NAMES[1])=="enabled")
        need(actors()==ref and w.qa.fingerprints()==proof and previous_html==w.qa.digest(WEB.parent/"experiments/owner-review-20261125-01.html"),
             "existing shop or evidence changed")
        audit={"verified":int(time.time()),"history_gate":advice["history_gate"],"existing_shop_pid":ref[0][0],
               "adviser_pid_old":prior_adviser,"adviser_pid_new":prop(ADVUNIT,"MainPID"),"other_manager_pids_unchanged":True,
               "experiment_artifacts_unchanged":len(proof),"timer":"active/enabled","repeat_identical":True,
               "live_unauth":unauth(),"read_time_challenge":"4_distinct_bound_nulls","archive":second}
        write(ST/"verified.json",json.dumps(audit,sort_keys=True).encode());print("ACTIVATED",json.dumps(audit),flush=True)
    except BaseException:
        for n in (NAMES[1],NAMES[2]):
            if n in units:
                cmd("sudo","-n","systemctl","stop",n,check=False)
                cmd("sudo","-n","systemctl","disable",n,check=False)
        if NAMES[0] in units:cmd("sudo","-n","systemctl","stop",NAMES[0],check=False)
        for p in reversed(changed):
            (replace_lab if p==LAB else lambda b,c:replace(p,b,c))(new[p],old[p])
            if p==ADVISER:ctl("restart",ADVUNIT)
        if NAMES[0] in units and w.MEM.is_file():
            write(ST/"derived-memory.before-rollback.json",w.read(w.MEM,2048))
        if NAMES[0] in units:
            cmd("sudo","-n","systemctl","clean","--what=runtime",NAMES[0],check=False)
        for n in reversed(units):rootunit(n,h[n],False)
        if units:ctl("daemon-reload")
        for i,d in enumerate(made):
            if d.exists():d.rename(ST/f"not-activated-{i}")
        if registry:archive_registry(h["acceptance_nomination.py"])
        print("Acceptance deployment rolled back. Kept private evidence and earlier shop reports.",flush=True)
        raise


if __name__=="__main__":
    main()
