"""Install an isolated, non-trading manager beside a running shop. One new deployment only."""

import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import pwd
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import urllib.error
import urllib.request


ROOT = Path("/home/comalswjd/round4-work/submissions/25512085/round-4")
STAGE = Path(__file__).resolve().parent
BASE = ROOT/".kit/shop_management"
WEB = ROOT/"app/shop-management"
NAV = ROOT/"app/mj-observation/index.html"
DATA = WEB/"data/status.json"
PREVIEW = "onjongil-mj-observer.service"
NAMES = ("onjongil-mgmt-evidence.service","onjongil-mgmt-adviser.service")
SRC = ("ledger_evidence.py","log_evidence.py","manager_policy.py","evidence_worker.py","adviser.py")
FILES = {*SRC,*NAMES,"index.html","management.js","test_management.py","test_ledger_evidence.py",
         "install_management.py","owner-link.html"}
URL = b"/shop-management/index.html"


def require(yes, msg):
    if not yes:
        raise RuntimeError(msg)


def digest(x):
    return hashlib.sha256(x).hexdigest()


def cmd(*args, data=None, timeout=30, check=True):
    r = subprocess.run(list(args), input=data, capture_output=True, timeout=timeout)
    if check and r.returncode:
        raise RuntimeError(f"command {args[0]} failed, exit={r.returncode}")
    return r.stdout.decode().strip()


def prop(name, key):
    return cmd("systemctl","show",name,"-p",key,"--value",check=False)


def control(action, *names):
    require(all(n in NAMES for n in names), "not a management service")
    cmd("sudo","-n","systemctl",action,*names)


def get_shop():
    matches=[]
    for p in Path("/proc").glob("[0-9]*"):
        try:
            if (p/"cwd").resolve()!=ROOT.parents[2]:
                continue
            a=(p/"cmdline").read_bytes().split(b"\0")
            if (b"run" in a and b"submissions/25512085/round-4" in a and b"--app-tunnel" in a
                    and any(x.endswith(b"/agent_kit.py") for x in a)):
                matches.append((int(p.name),(p/"stat").read_text().rsplit(") ",1)[1].split()[19]))
        except (OSError,ValueError):
            continue
    require(len(matches)==1,"shop identity or count changed")
    return matches[0]


def anonymous():
    result=[]
    for url in ("/mj-observation/index.html","/shop-management/index.html","/shop-management/data/status.json"):
        try:
            with urllib.request.urlopen("http://127.0.0.1:8800"+url,timeout=4) as r:
                result.append(r.status)
        except urllib.error.HTTPError as e:
            result.append(e.code)
    require(result==[401]*len(result), "live app is not gated")
    return result


async def owner_smoke():
    # Real deployed static resources and actual VM miniapp implementation, synthetic owner only.
    import httpx
    sys.path.insert(0,str(ROOT.parents[2]/"scripts/round4"))
    import miniapp
    key=secrets.token_urlsafe(20)
    with tempfile.TemporaryDirectory(dir=STAGE) as td:
        p=Path(td);(p/"app").symlink_to(ROOT/"app",target_is_directory=True)
        gate=miniapp.app(p,SimpleNamespace(app_tools={}),SimpleNamespace(tools={}),None,key=key)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=gate),base_url="http://localhost") as c:
            require((await c.get(URL.decode())).status_code==401, "test Gate failed")
            c.cookies.set(miniapp.COOKIE,key)
            nav,view,js,data=[await c.get(s) for s in ("/mj-observation/index.html",URL.decode(),
                                                    "/shop-management/management.js","/shop-management/data/status.json")]
            require(all(z.status_code==200 for z in (nav,view,js,data)), "test owner could not read release")
            require(nav.content.count(URL)==1 and "샵 내부관리" in view.text and
                    digest(js.content)==digest((STAGE/"management.js").read_bytes()),"wrong static asset")
            return data.json()


def nav_replace(before, after, mode):
    with tempfile.NamedTemporaryFile(dir=STAGE,delete=False) as f:
        tmp=Path(f.name); f.write(after); f.flush(); os.fsync(f.fileno())
    tmp.chmod(mode)
    require(NAV.resolve()==NAV and NAV.read_bytes()==before,"live navigation changed; refusing to overwrite")
    os.replace(tmp,NAV)


def write_unit(name, hash_):
    # Root-owned fixed unit copies only, never a root unit symlink to the user's checkout.
    require(name in NAMES, "unsupported unit")
    code=("import hashlib,os,sys; from pathlib import Path; d=sys.stdin.buffer.read(16385); "
          "assert sys.argv[1] in ('onjongil-mgmt-evidence.service','onjongil-mgmt-adviser.service') "
          "and len(d)<16385 and hashlib.sha256(d).hexdigest()==sys.argv[2]; "
          "fd=os.open('/etc/systemd/system/'+sys.argv[1],os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_WRONLY,0o644); "
          "f=os.fdopen(fd,'wb'); f.write(d); f.flush(); os.fsync(f.fileno()); f.close()")
    cmd("sudo","-n","/usr/bin/python3","-I","-S","-B","-c",code,name,hash_,data=(STAGE/name).read_bytes())


def protected(pid, analyst):
    """Probe *existence* from the actual service namespace. Do not read any credential."""
    code=("import sys; from pathlib import Path; b=Path('/proc')/sys.argv[1]/'root'; "
          "s=b/'home/comalswjd/round4-work/submissions/25512085/round-4'; "
          "assert not any((s/x).exists() for x in ('shop_wallet.key','buyer_wallet.key','.kit/app.key','policy.json','tools','agent.json')); "
          "assert ((s/'logs/react.jsonl').is_file())==(sys.argv[2]=='evidence'); "
          "assert ((s/'.kit/shop_management/data/evidence.sqlite3').is_file())==(sys.argv[2]=='evidence'); "
          "assert (b/'run/onjongil-mgmt-input/job.json').is_file()")
    cmd("sudo","-n","/usr/bin/python3","-I","-S","-B","-c",code,str(pid),"adviser" if analyst else "evidence")


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--manifest",required=True)
    ap.add_argument("--previous-nav",required=True)
    ap.add_argument("--known",required=True,nargs=4,type=int,metavar=("SETTLE","PRICE","FEE","COST"))
    a=ap.parse_args(); os.umask(0o077)
    require(os.getuid()!=0 and pwd.getpwuid(os.getuid()).pw_name=="comalswjd","unexpected deploy user")
    require(STAGE.parent==ROOT/".deploy" and STAGE.name.startswith("mgmt-ro-"),"wrong staging path")
    buf=(STAGE/"manifest.json").read_bytes(); require(digest(buf)==a.manifest,"manifest hash")
    h=json.loads(buf); require(set(h)==FILES,"unexpected manifest entries")
    for n in FILES:
        p=STAGE/n;require(p.resolve()==p and p.is_file() and digest(p.read_bytes())==h[n], "staged hash mismatch")
    old=NAV.read_bytes(); mode=stat.S_IMODE(NAV.stat().st_mode)
    link=(STAGE/"owner-link.html").read_bytes().strip()
    require(NAV.resolve()==NAV and digest(old)==a.previous_nav and URL not in old and URL in link,"navigation not as expected")
    anchor=[l for l in old.splitlines(keepends=True) if b"<h1>" in l]
    require(len(anchor)==1 and anchor[0].endswith(b"\n"),"missing unique owner heading")
    new=old.replace(anchor[0],anchor[0]+b'    '+link+(b'\r\n' if anchor[0].endswith(b'\r\n') else b'\n'),1)
    home_hash=digest((ROOT/"app/index.html").read_bytes())
    observer=prop(PREVIEW,"MainPID")
    shop=get_shop()
    require(prop(PREVIEW,"ActiveState")=="active" and observer.isdigit() and int(observer)>1,"preview inactive")
    anonymous()
    files=[BASE,WEB,Path("/var/lib/onjongil-mgmt-adviser"),Path("/var/lib/private/onjongil-mgmt-adviser"),
           Path("/run/onjongil-mgmt-input"),Path("/run/onjongil-mgmt-adviser")]
    # /var/lib/private may be inaccessible to the unprivileged deployer.
    for p in files:
        if p.parent==Path("/var/lib/private"):
            cmd("sudo","-n","test","!","-e",str(p))
        else:
            require(not os.path.lexists(p), "destination already exists")
    for n in NAMES:
        require(prop(n,"LoadState")=="not-found" and not os.path.lexists(Path("/etc/systemd/system")/n),"existing service")
    with (STAGE/"owner.before.html").open("xb") as f:f.write(old)
    print("Preflight OK; shop PID",shop[0],"observer PID",observer,"private navigation backup saved.",flush=True)
    installed=[]; created=[]; linked=False
    try:
        BASE.mkdir(mode=0o700); created.append(BASE)
        rel=BASE/"release";rel.mkdir(mode=0o755);rel.chmod(0o755)
        (BASE/"data").mkdir(mode=0o700)
        WEB.mkdir(mode=0o700);created.append(WEB)
        (WEB/"data").mkdir(mode=0o700)
        for n in SRC:
            shutil.copyfile(STAGE/n,rel/n);(rel/n).chmod(0o444)
        for n in ("index.html","management.js"):shutil.copyfile(STAGE/n,WEB/n)
        cmd("systemd-analyze","verify",*(str(STAGE/n) for n in NAMES))
        for n in NAMES:
            write_unit(n,h[n]);installed.append(n)
        control("daemon-reload")
        control("start",*NAMES)
        print("Independent evidence and adviser services started; checking real inputs.",flush=True)
        end=time.monotonic()+285
        known=None;last=None;snapshot=None; evidence_ok=False
        while time.monotonic()<end:
            require(all(prop(n,"ActiveState")=="active" and prop(n,"NRestarts")=="0" for n in NAMES),
                    "new service not continuously active: see service-name/error evidence")
            if DATA.is_file():
                snapshot=json.loads(DATA.read_bytes())
                feeds=snapshot["source"];review=snapshot["advice"]["state"]
                state=(feeds["state"],review)
                if state!=last:
                    print("Readiness: ledger/adviser",*state,flush=True);last=state
                if feeds["state"]=="current" and 0<=time.time()-feeds["as_of"]<=180:
                    known=next((z for z in snapshot["book"]["latest"] if z["settle_seq"]==a.known[0]),None)
                    evidence_ok=bool(known and [known[k] for k in ("price","fee","cost","margin")]
                                     == [*a.known[1:],a.known[1]-a.known[2]-a.known[3]])
                    if evidence_ok and review=="model_confirmed":
                        break
                    # Do not burn extra inference budget or dismiss an incident as a success.
                    if review=="model_unconfirmed" and evidence_ok:
                        break
            time.sleep(3)
        require(evidence_ok and snapshot is not None,"baseline did not reconcile; not activating menu")
        require(get_shop()==shop and prop(PREVIEW,"MainPID")==observer,"existing shop/service changed")
        pids=[int(prop(n,"MainPID")) for n in NAMES]
        for i,pid in enumerate(pids):protected(pid,bool(i))
        nav_replace(old,new,mode);linked=True
        final=asyncio.run(owner_smoke())
        require(final["source"]["state"]=="current" and 0<=time.time()-final["source"]["as_of"]<=180, "served stale data")
        control("enable",*NAMES)
        require(all(cmd("systemctl","is-enabled",n)=="enabled" for n in NAMES),"persistence not enabled")
        require(get_shop()==shop and prop(PREVIEW,"MainPID")==observer and digest((ROOT/"app/index.html").read_bytes())==home_hash,
                "unexpected change to existing shop")
        audit={"verified":int(time.time()),"shop_pid":shop[0],"owner_observer_pid":int(observer),"new_service_pids":pids,
               "enabled":True,"namespace_checks":"pass","home_page_unchanged":True,"live_unauth":anonymous(),
               "same_vm_test_owner_http":[200]*4,"ledger_cursor":final["source"]["through_seq"],"known_settlement":known,
               "adviser_state":final["advice"]["state"],"decision_at":final["advice"].get("decision_at"),
               "selected":[i["code"] for i in final["advice"]["items"] if i["selected"]],
               "nav_before":digest(old),"nav_after":digest(new)}
        with (STAGE/"verification.json").open("x",encoding="utf8") as f:json.dump(audit,f,indent=2)
        print("ACTIVATED",json.dumps(audit,ensure_ascii=True),flush=True)
    except BaseException:
        if linked:nav_replace(new,old,mode)
        for n in reversed(installed):
            cmd("sudo","-n","systemctl","stop",n,check=False)
            cmd("sudo","-n","systemctl","disable",n,check=False)
            code=("import hashlib,sys; from pathlib import Path; assert sys.argv[1] in "
                  "('onjongil-mgmt-adviser.service','onjongil-mgmt-evidence.service'); "
                  "p=Path('/etc/systemd/system')/sys.argv[1]; assert not p.is_symlink() "
                  "and hashlib.sha256(p.read_bytes()).hexdigest()==sys.argv[2];p.unlink()")
            cmd("sudo","-n","/usr/bin/python3","-I","-B","-S","-c",code,n,h[n])
        if installed:control("daemon-reload")
        for i,p in enumerate(created):
            if p.exists():p.rename(STAGE/f"not-activated-{i}")
        print("Management activation rolled back. No existing shop/observer restart.",flush=True)
        raise


if __name__=="__main__":
    main()
