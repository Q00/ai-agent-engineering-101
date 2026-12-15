"""VM-only guarded first installation beside the single existing shop. No trade or promotion path."""

import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import urlopen

import experiment_policy as p


STAGE=Path(__file__).resolve().parent
UNITS=("onjongil-exp-lab.service","onjongil-exp-sol.service","onjongil-exp-lab.timer","onjongil-exp-sol.timer")
CODE=("experiment_lab.py","experiment_policy.py","experiment_cases.py","experiment_sol.py","codedesk_sandbox.py","codedesk_test_runner.py")
FILES={*UNITS,*CODE,"install_experiment.py","test_experiment_flow.py","test_experiment_cases.py","compare.js",
       "index.html","owner.html"}
WEB=p.REPORT.parent.parent
MENU=WEB.parent/"index.html"
MENU_OLD="311cf4b05c0d6c2dbf698da53b8978b33afdfcbe3e3d559a21d779876324dde8"
URL="/shop-management/experiments/"
OPS=("onjongil-mgmt-evidence.service","onjongil-mgmt-adviser.service","onjongil-mj-observer.service")


def require(v,why):
    if not v:
        raise RuntimeError(why)


def cmd(*args,data=None,check=True,timeout=235):
    r=subprocess.run(args,input=data,capture_output=True,timeout=timeout)
    if check and r.returncode:
        raise RuntimeError(f"{Path(args[0]).name} {r.returncode}: see service result, not raw data")
    return r.stdout.decode().strip()


def prop(name,k):
    return cmd("systemctl","show",name,"-p",k,"--value",check=False)


def control(action,*names):
    require(all(x in UNITS for x in names),"wrong unit")
    cmd("sudo","-n","systemctl",action,*names)


def shop():
    rows=[]
    for d in Path("/proc").glob("[0-9]*"):
        try:
            if (d/"cwd").resolve()!=p.ROOT.parents[2]:
                continue
            a=(d/"cmdline").read_bytes().split(b"\0")
            if b"run" in a and b"submissions/25512085/round-4" in a and any(v.endswith(b"/agent_kit.py") for v in a):
                rows.append((int(d.name),(d/"stat").read_text().rsplit(") ",1)[1].split()[19]))
        except (OSError,ValueError):
            continue
    require(len(rows)==1,"expected single existing shop")
    return rows[0]


def actors():
    return [list(shop()),*[prop(n,"MainPID") for n in OPS]]


def anon():
    values=[]
    for path in ("index.html","compare.js","data/report.json"):
        try:
            with urlopen("http://127.0.0.1:8800"+URL+path,timeout=4) as r:
                values.append(r.status)
        except HTTPError as e:
            values.append(e.code)
    require(values==[401]*3,"existing owner gate not enforced")
    return values


async def test_gate():
    # Never open the owner's real cookie or key. Same VM miniapp and deployed assets, throwaway owner identity.
    import httpx
    sys.path.insert(0,str(p.ROOT.parents[2]/"scripts/round4"))
    import miniapp
    with tempfile.TemporaryDirectory(dir=STAGE) as d:
        root=Path(d);(root/"app").symlink_to(p.ROOT/"app",target_is_directory=True)
        key=secrets.token_urlsafe(20)
        app=miniapp.app(root,SimpleNamespace(app_tools={}),SimpleNamespace(tools={}),None,key=key)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://localhost") as c:
            require((await c.get(URL+"data/report.json")).status_code==401,"shadow gate")
            c.cookies.set(miniapp.COOKIE,key)
            menu=await c.get("/shop-management/index.html")
            require(menu.status_code==200 and menu.content.count(b"./experiments/index.html")==1,"menu link")
            for n in ("index.html","compare.js"):
                r=await c.get(URL+n)
                require(r.status_code==200 and r.content==(STAGE/n).read_bytes(),"unexpected page")
            r=await c.get(URL+"data/report.json")
            require(r.status_code==200 and r.json()==p.record(p.REPORT),"incorrect report")


def menu(before,after):
    require(MENU.resolve()==MENU and MENU.read_bytes()==before,"menu changed; stop")
    p.write(MENU,after,stat.S_IMODE(MENU.stat().st_mode),cap=12288)


def rootunit(n,digest,add):
    require(n in UNITS,"unexpected unit")
    code="""import hashlib,os,sys
names={'onjongil-exp-lab.service','onjongil-exp-sol.service','onjongil-exp-lab.timer','onjongil-exp-sol.timer'}
n,h,op=sys.argv[1:];assert n in names; path='/etc/systemd/system/'+n
if op=='add':
 d=sys.stdin.buffer.read(8193);assert len(d)<=8192 and hashlib.sha256(d).hexdigest()==h
 with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o644),'wb') as f:
  f.write(d);f.flush();os.fsync(f.fileno())
else:
 assert not os.path.islink(path) and hashlib.sha256(open(path,'rb').read()).hexdigest()==h;os.unlink(path)
"""
    cmd("sudo","-n","/usr/bin/python3","-I","-B","-S","-c",code,n,digest,"add" if add else "rollback",
        data=(STAGE/n).read_bytes() if add else b"")


def launch_lab():
    control("start",UNITS[0]);require(prop(UNITS[0],"Result")=="success","offline worker failed")
    return p.record(p.REPORT)["state"]


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--manifest",required=True);a=ap.parse_args()
    os.umask(0o077)
    require(os.getuid()==1001 and STAGE.parent==p.ROOT/".deploy" and STAGE.name.startswith("shop-exp-release-"),
            "unexpected user or stage")
    m=(STAGE/"manifest.json").read_bytes();require(p.sha(m)==a.manifest,"manifest mismatch")
    h=json.loads(m);require(set(h)==FILES,"manifest entries")
    for n in h:
        f=STAGE/n;require(f.resolve()==f and p.sha(f.read_bytes())==h[n],"staged bytes mismatch")
    for d in (p.BASE,WEB):
        require(d.resolve()==d and not os.path.lexists(d),"target exists")
    for n in UNITS:
        require(prop(n,"LoadState")=="not-found" and not os.path.lexists(Path("/etc/systemd/system")/n),"unit exists")
    require(p.sha(p.read(p.LIVE,12000))==p.APPROVED,"operating source no longer reviewed")
    before=actors();require(all(x.isdigit() and int(x)>1 for x in before[1:]),"management unit not running")
    anon()
    old=MENU.read_bytes();new=(STAGE/"owner.html").read_bytes()
    require(p.sha(old)==MENU_OLD and new.count(b"./experiments/index.html")==1,"menu preflight")
    with (STAGE/"before.html").open("xb") as f:f.write(old)
    p.save(STAGE/"actors.before.json",{"actors":before,"nav_before":p.sha(old),"nav_after":p.sha(new)})
    made=[]; units=[];linked=False
    try:
        for d in (p.BASE,WEB):
            d.mkdir(mode=0o700);made.append(d)
        release=p.BASE/"release"
        for d in (release,p.STATE,p.INBOX,p.OUTBOX,p.BASE/"scratch",p.REPORT.parent):d.mkdir(mode=0o700)
        for name in CODE:
            p.write(release/name,(STAGE/name).read_bytes(),0o444)
        for name in ("index.html","compare.js"):
            p.write(WEB/name,(STAGE/name).read_bytes(),0o600)
        cmd("systemd-analyze","verify",*(str(STAGE/n) for n in UNITS))
        for n in UNITS:
            rootunit(n,h[n],True);units.append(n)
        control("daemon-reload")
        state=launch_lab()
        require(state in {"awaiting_model","not_reproduced","capacity_wait","sales_busy","wait_advice"},
                "baseline or isolation unverified: "+state)
        print("Baseline outcome:",state,p.record(p.REPORT)["before"],flush=True)
        menu(old,new);linked=True
        asyncio.run(test_gate());anon()
        require(actors()==before and p.sha(p.read(p.LIVE,12000))==p.APPROVED,"existing shop changed")
        control("enable","onjongil-exp-lab.timer","onjongil-exp-sol.timer")
        control("start","onjongil-exp-lab.timer","onjongil-exp-sol.timer")
        print("Installed experiment only. Existing PIDs:",before,"new timers:",
              [(n,prop(n,"ActiveState")) for n in UNITS[2:]],flush=True)
    except BaseException:
        for n in reversed(units):
            cmd("sudo","-n","systemctl","stop",n,check=False)
            if n.endswith(".timer"):
                cmd("sudo","-n","systemctl","disable",n,check=False)
        if linked:menu(new,old)
        for n in units:rootunit(n,h[n],False)
        if units:control("daemon-reload")
        for i,d in enumerate(made):
            if d.exists():d.rename(STAGE/f"not-activated-{i}")
        print("Experiment install rolled back; staged data retained, existing shop not restarted.",flush=True)
        raise


if __name__=="__main__":
    main()
