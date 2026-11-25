"""Read-time approval projection. An authenticated read of check.json wakes this local, networkless verifier."""

import ctypes
import json
import os
from pathlib import Path
import secrets
import select
import sqlite3
import time

import acceptance_worker as w
from acceptance_gate import identity, prekey, runid
from acceptance_rules import POLICY, hid, keys, need, sha, strict_json


CHECK=w.FEED.parent/"check.json"
ANSWER=w.FEED.parent/"attest.json"
LANES=w.FEED.parent/"proof"
LANE_COUNT=4


def layout(d):
    """In the authenticated data directory: fixed marker NAMES, all hardlinks to ONE inert inode."""
    need(not os.path.lexists(d) and d.resolve()==d)
    marker=d.parent/"check.json";need(w.read(marker,128)==b'{"schema":1}\n')
    d.mkdir(mode=0o700)
    for i in range(LANE_COUNT):
        lane=d/str(i);lane.mkdir(mode=0o700)
        for name in ("begin","end",*(f"k{x:02x}" for x in range(256))):
            os.link(marker,lane/(name+".json"))


class Lane:
    def __init__(self):
        self.markers=None;self.started=0
    def receive(self,name,now):
        if name=="begin.json":
            self.markers=set();self.started=now;return None
        if self.markers is None or now-self.started>6:
            self.markers=None;return None
        if name=="end.json":
            marks=self.markers;self.markers=None
            return bytes(sorted(marks)).hex() if len(marks)==16 else ""
        if len(name)==8 and name.startswith("k") and name.endswith(".json") and all(x in "0123456789abcdef" for x in name[1:3]):
            b=int(name[1:3],16)
            if b in self.markers or len(self.markers)>=16:
                self.markers=None
            else:self.markers.add(b)
        return None


class HashOnly:
    def blob(self,b):
        return sha(b)


def verified():
    """Do not trust a static success card alone; check the current candidate, shop version and decision at read time."""
    import acceptance_nomination as nominations
    raw=w.read(w.FEED,4096);qview=strict_json(raw);now=int(time.time())
    need(keys(qview,("schema","checked_at","items")) and qview["schema"]==1 and type(qview["checked_at"]) is int
         and 0<=now-qview["checked_at"]<=600 and type(qview["items"]) is list and len(qview["items"])==1)
    item=qview["items"][0]
    need(keys(item,("id","created","base_version","basic","extra","trials")) and hid(item["id"])
         and (item["base_version"],item["basic"],item["extra"],item["trials"])==(11,5,4,3))
    suite=w.load_suite(HashOnly());rec=w.candidate_slot()
    if rec:
        w.fixed_base();candidate=nominations.source_bytes(rec)
        need(rec["candidate"]==sha(candidate) and rec["source"]==w.SRC and rec["version"]==11)
        base_record={"baseline":w.SRC,"candidate":rec["candidate"]}
        origin=rec["id"]
    else:
        lab=w.checked(strict_json(w.read(w.qa.REPORT,8192)),now)
        need(lab["state"]=="compared_pass")
        w.get_meta(lab,HashOnly(),w.qa.module("experiment_policy.py"),suite)
        base_record=lab
        origin=identity("producer",lab["suite"],lab["baseline"],lab["candidate"],lab["updated"],lab["state"],None)
    meta={"base_version":11,"forge":w.FORGE,"suite":suite}
    k=prekey(base_record,meta);rid=runid(base_record,meta,origin)
    need(item["id"]==k)
    db=sqlite3.connect((w.STATE/"history.sqlite3").as_uri()+"?mode=ro",uri=True,timeout=.4)
    try:
        d=db.execute("SELECT outcome,basic_count,extra_count,reasons FROM decisions WHERE run=? AND candidate_key=?",
                     (rid,k)).fetchone()
        receipt=db.execute("SELECT created,published FROM requests WHERE id=?",(k,)).fetchone()
        need(d==("request",5,4,"[]") and receipt and receipt[0]==item["created"] and receipt[1] is not None)
    finally:
        db.close()
    need(w.candidate_slot()==rec and w.read(w.FEED,4096)==raw)
    w.fixed_base()
    if not rec:
        need(w.checked(strict_json(w.read(w.qa.REPORT,8192)),now)==lab and
             sha(w.read(w.qa.BASE/"state/candidate.py",16000))==base_record["candidate"])
    return k


def attest(validate=None,*,lane=None,nonce=None):
    ident=None
    if validate and (lane is None or nonce):
        try:ident=validate()
        except (OSError,ValueError,KeyError,TypeError,RuntimeError,sqlite3.Error):pass
    output={"schema":1,"serial":secrets.token_hex(16),"verified_ms":time.time_ns()//1_000_000,"id":ident}
    if lane is not None:output["nonce"]=nonce or None
    w.qa.RELEASE=Path(__file__).resolve().parent
    w.qa.module("experiment_policy.py").save(ANSWER if lane is None else LANES/str(lane)/"answer.json",output,0o600)
    return output


def main():
    import struct
    os.umask(0o077)
    need(w.read(CHECK,128)==b'{"schema":1}\n',"incorrect challenge")
    lib=ctypes.CDLL(None,use_errno=True)
    fd=lib.inotify_init1(os.O_CLOEXEC|os.O_NONBLOCK)
    need(fd>=0,"watch_unavailable")
    pending={};lane_watches={}
    for i in range(LANE_COUNT):
        f=LANES/str(i)
        need(f.resolve()==f and f.is_dir() and (f/"end.json").samefile(CHECK))
        wd=lib.inotify_add_watch(fd,os.fsencode(f),0x20|0x400|0x800);need(wd>=0,"lane_unavailable")
        lane_watches[wd]=i;pending[i]=Lane();attest(lane=i)
    # Replacements invalidate the old proof immediately; a new proof must still pass the on-read checks.
    watches={}
    for folder,names in ((w.ROOT/"tools",{"sales_handler"}),(w.ROOT/"tools/sales_handler",{"logic.py","forge.json","permission.yml","test.py"}),
                         (w.qa.BASE/"state",{"candidate.py","baseline.py","experiment.json"}),
                         (w.qa.REPORT.parent,{"report.json"}),(w.FEED.parent,{"queue.json"}),
                         (Path("/var/lib/onjongil-acceptance-intake"),{"current"})):
        if not folder.is_dir() and folder in (w.qa.BASE/"state",w.qa.REPORT.parent):
            continue
        wd=lib.inotify_add_watch(fd,os.fsencode(folder),0x08|0x80|0x100|0x200|0x400|0x800)
        need(wd>=0,"watch_unavailable");watches[wd]=names
    attest()
    try:
        while True:
            select.select([fd],[],[])
            buf=os.read(fd,65536);i=0;changed=False;completed={}
            while i+16<=len(buf):
                wd,mask,_,length=struct.unpack_from("iIII",buf,i)
                name=os.fsdecode(buf[i+16:i+16+length].split(b"\0",1)[0]);i+=16+length
                if mask & (0x400|0x800|0x8000|0x4000):
                    attest();raise RuntimeError("watch changed; restart to rebind")
                if wd in lane_watches and mask&0x20:
                    l=lane_watches[wd];token=pending[l].receive(name,time.monotonic())
                    if token is not None:completed[l]=token
                if wd in watches and (watches[wd] is None or name in watches[wd]):changed=True
            if changed:
                attest()
                for l in pending:attest(lane=l)
            for l,token in completed.items():attest(verified,lane=l,nonce=token)
    finally:
        os.close(fd)


if __name__=="__main__":
    main()
