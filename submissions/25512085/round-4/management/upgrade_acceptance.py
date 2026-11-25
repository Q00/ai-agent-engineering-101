"""Upgrade only a hash-known acceptance installation. Never write shop tools or the archived evidence."""

import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import stat
import time

import acceptance_attest as att
import acceptance_worker as w
import install_acceptance as i
from acceptance_rules import need,sha,strict_json


OLD_MANIFEST="dec1db0fc2f9003c7db920899763ab67814ab1f8a14e8bbc39bacdce555c50d6"


def root_replace(n,old,new):
    need(n in i.NAMES)
    code="""import os,sys,stat,tempfile,hashlib,pathlib
n,old,new=sys.argv[1:];assert n in ('onjongil-acceptance.service','onjongil-acceptance-attest.service','onjongil-acceptance.timer')
p=pathlib.Path('/etc/systemd/system')/n
d=sys.stdin.buffer.read(8193);h=lambda data:hashlib.sha256(data).hexdigest()
assert len(d)<=8192 and h(d)==new and p.resolve()==p and p.stat().st_uid==0 and h(p.read_bytes())==old
with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
 f.write(d);f.flush();os.fchmod(f.fileno(),0o644);os.fsync(f.fileno());t=pathlib.Path(f.name)
try:
 assert h(p.read_bytes())==old;t.replace(p)
finally:t.unlink(missing_ok=True)
"""
    i.cmd("sudo","-n","/usr/bin/python3","-I","-B","-S","-c",code,n,sha(old),sha(new),data=new)


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--manifest",required=True);args=ap.parse_args()
    os.umask(0o077)
    st=i.ST;previous=st.parent/"acceptance-ro-20261125-01"
    need(os.getuid()==1001 and st.parent==i.ROOT/".deploy" and st.name.startswith("acceptance-ro-") and previous!=st)
    need(sha(w.read(previous/"manifest.json",16384))==OLD_MANIFEST)
    h0=strict_json((previous/"manifest.json").read_bytes())
    raw=w.read(st/"manifest.json",16384);need(sha(raw)==args.manifest);h=strict_json(raw);need(set(h)==i.FILES)
    for n,v in h.items():need(w.qa.digest(st/n)==v)
    audit=strict_json((previous/"verified.json").read_bytes());need(audit["history_gate"]=={"state":"hold","blocked":True})
    baseline=i.observed();actors=i.actors();proof=w.qa.fingerprints();old_adv=i.prop(i.ADVUNIT,"MainPID")
    need(baseline==audit["archive"] and not os.path.lexists(att.LANES) and not (st/"patch-backup").exists())
    r=w.HOME/"release"
    replacements={};adds={};unit_changes={}
    for d,n in [(r/n,n) for n in i.CODE]+[(i.WEB/"queue.js","queue.js"),(i.WEB/"index.html","index.html"),
                                           (i.MENU,"menu.html"),(i.LAB,"experiment_lab.py"),(i.ADVISER,"adviser.py")]:
        data=w.read(st/n,65536)
        if not os.path.lexists(d):
            need(d.parent==r and n in ("experiment_policy.py","experiment_cases.py","codedesk_sandbox.py","codedesk_test_runner.py"))
            adds[d]=data;continue
        old=w.read(d,65536);need(sha(old)==h0.get(n),"live file is not the activated release")
        if data!=old:
            need(d.parent in (r,i.WEB),"outside scoped testing components")
            replacements[d]=(old,data)
    for n in i.NAMES:
        f=Path("/etc/systemd/system")/n;old=w.read(f,8192);need(sha(old)==h0[n])
        new=w.read(st/n,8192)
        if new!=old:unit_changes[n]=(old,new)
    need(w.qa.digest(i.INTAKE/"register.py")==h["acceptance_nomination.py"]==h0["acceptance_nomination.py"])
    bak=st/"patch-backup";bak.mkdir(mode=0o700)
    for d,(old,_) in replacements.items():i.write(bak/d.name,old)
    for n,(old,_) in unit_changes.items():i.write(bak/n,old)
    need(i.prop(i.NAMES[1],"ActiveState")=="active" and i.prop(i.NAMES[2],"ActiveState")=="active")
    i.ctl("stop",i.NAMES[1])
    changed=[];updated=[];added=[];proof_made=False
    try:
        end=time.monotonic()+15
        while i.prop(i.NAMES[0],"ActiveState")=="activating" and time.monotonic()<end:time.sleep(.2)
        need(i.prop(i.NAMES[0],"ActiveState")=="inactive","gate did not finish")
        i.ctl("stop",i.NAMES[2])
        for d,new in adds.items():
            i.write(d,new);d.chmod(0o400);added.append(d)
        for d,(old,new) in replacements.items():
            i.replace(d,old,new);changed.append(d)
        for n,(old,new) in unit_changes.items():
            root_replace(n,old,new);updated.append(n)
        if updated:i.ctl("daemon-reload")
        proof_made=True;att.layout(att.LANES)
        i.ctl("start",i.NAMES[0]);need(i.observed()==baseline,"archive changed unexpectedly")
        i.ctl("start",i.NAMES[2]);end=time.monotonic()+15
        while not (att.LANES/"3/answer.json").is_file() and time.monotonic()<end:time.sleep(.2)
        need(i.prop(i.NAMES[2],"ActiveState")=="active")
        asyncio.run(i.owner());unauth=i.unauth()
        # A second service cycle demonstrates durable deduplication after the upgrade.
        i.ctl("start",i.NAMES[0]);need(i.observed()==baseline)
        i.ctl("start",i.NAMES[1])
        need(i.actors()==actors and proof==w.qa.fingerprints() and i.prop(i.ADVUNIT,"MainPID")==old_adv)
        adv=strict_json(Path("/run/onjongil-mgmt-adviser/advice.json").read_bytes())
        need(adv.get("history_gate")=={"state":"hold","blocked":True})
        verification={"checked":int(time.time()),"archive":baseline,"historical_records_preserved":len(proof),
                      "shop_pid":actors[0][0],"adviser_pid_unchanged":old_adv,
                      "distinct_authenticated_challenges":4,"new_owner_requests":0,"model_called_by_gate":False,
                      "unauth":unauth,"timer":i.prop(i.NAMES[1],"ActiveState"),"attester":i.prop(i.NAMES[2],"ActiveState")}
        i.write(st/"upgrade-verified.json",json.dumps(verification,sort_keys=True).encode())
        print("UPGRADED",json.dumps(verification),flush=True)
    except BaseException:
        i.cmd("sudo","-n","systemctl","stop",i.NAMES[2],check=False)
        for n in reversed(updated):root_replace(n,*reversed(unit_changes[n]))
        if updated:i.ctl("daemon-reload")
        for d in reversed(changed):i.replace(d,*reversed(replacements[d]))
        for d in added:
            need(d.read_bytes()==adds[d]);d.rename(bak/("not-activated-"+d.name))
        if proof_made and att.LANES.exists():att.LANES.rename(bak/"not-activated-lanes")
        i.ctl("start",i.NAMES[2],i.NAMES[1])
        print("Testing-only upgrade rolled back; sealed prior decision and operating shop unchanged.",flush=True)
        raise


if __name__=="__main__":
    main()
