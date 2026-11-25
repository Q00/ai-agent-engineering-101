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
    suite=w.load_suite(HashOnly());rec=nominations.active()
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
    need(nominations.active()==rec and w.read(w.FEED,4096)==raw)
    w.fixed_base()
    if not rec:
        need(w.checked(strict_json(w.read(w.qa.REPORT,8192)),now)==lab and
             sha(w.read(w.qa.BASE/"state/candidate.py",16000))==base_record["candidate"])
    return k


def attest(validate=None):
    ident=None
    if validate:
        try:ident=validate()
        except (OSError,ValueError,KeyError,TypeError,RuntimeError,sqlite3.Error):pass
    output={"schema":1,"serial":secrets.token_hex(16),"verified_ms":time.time_ns()//1_000_000,"id":ident}
    w.qa.module("experiment_policy.py").save(ANSWER,output,0o600)
    return output


def main():
    import struct
    os.umask(0o077)
    need(w.read(CHECK,128)==b'{"schema":1}\n',"incorrect challenge")
    lib=ctypes.CDLL(None,use_errno=True)
    fd=lib.inotify_init1(os.O_CLOEXEC|os.O_NONBLOCK)
    need(fd>=0,"watch_unavailable")
    watch=lib.inotify_add_watch(fd,os.fsencode(CHECK),0x20|0x400|0x800)  # IN_OPEN, self delete/move
    need(watch>=0,"watch_unavailable")
    # Replacements invalidate the old proof immediately; a new proof must still pass the on-read checks.
    watches={}
    for folder,names in ((w.ROOT/"tools",{"sales_handler"}),(w.ROOT/"tools/sales_handler",{"logic.py","forge.json","permission.yml","test.py"}),
                         (w.qa.BASE/"state",{"candidate.py","baseline.py","experiment.json"}),
                         (w.qa.REPORT.parent,{"report.json"}),(w.FEED.parent,{"queue.json"}),
                         (Path("/var/lib/onjongil-acceptance-intake"),None)):
        wd=lib.inotify_add_watch(fd,os.fsencode(folder),0x08|0x80|0x100|0x200|0x400|0x800)
        need(wd>=0,"watch_unavailable");watches[wd]=names
    attest()
    try:
        while True:
            select.select([fd],[],[])
            buf=os.read(fd,65536);i=0;requested=changed=False
            while i+16<=len(buf):
                wd,mask,_,length=struct.unpack_from("iIII",buf,i)
                name=os.fsdecode(buf[i+16:i+16+length].split(b"\0",1)[0]);i+=16+length
                if mask & (0x400|0x800|0x8000|0x4000):
                    attest();raise RuntimeError("watch changed; restart to rebind")
                if wd==watch and mask&0x20:requested=True
                if wd in watches and (watches[wd] is None or name in watches[wd]):changed=True
            if changed:attest()
            if requested:attest(verified)
    finally:
        os.close(fd)


if __name__=="__main__":
    main()
