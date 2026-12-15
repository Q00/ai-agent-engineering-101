"""R4-only board observer. A missed refresh or a probe failure alone cannot restart a shop."""
import datetime as dt
import fcntl
import json
from pathlib import Path
import subprocess
import time
import urllib.request

import scoring
import startup_retry
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deploy import official_launcher

META = Path(__file__).resolve().parents[1]
HOME = META.parent
END = dt.datetime(2026,12,15,tzinfo=dt.timezone(dt.timedelta(hours=9))).timestamp()
URL = "https://market.ourolabs.ai/api/"
CARD = "/.well-known/agent-card.json"


def record(**data):
    with (META/"rejoin_r4.jsonl").open("a") as f:
        print(json.dumps(dict(ts=time.time(), **data)),file=f)


def fetch(url):
    with urllib.request.urlopen(url, timeout=5) as r:
        return json.load(r)


def board():
    b = fetch(URL+"board")
    found = [s.get("alive") for s in b["shops"] if s.get("name")=="lee-sungsoo"]
    if b.get("round")==4 and len(found)==1 and type(found[0]) is bool:
        return found[0]
    return None


def session():
    p = subprocess.run(["tmux","display-message","-p","-t","=r4v1:", "#{session_name} #{session_id} #{session_created} #{pane_pid}"],
                       capture_output=True,text=True,timeout=4)
    parts = p.stdout.strip().split()
    return tuple(parts) if p.returncode==0 and len(parts)==4 and parts[0]=="r4v1" else None


def safe_window(r,now):
    return (r.get("open") is False and (r.get("opens_at") or 0)>now+120
            and not 0<=now-(r.get("closes_at") or 0)<90 and now+120<END)


def probe(base):
    start=time.monotonic()
    try:
        if fetch(base+CARD).get("name")=="lee-sungsoo":
            return round((time.monotonic()-start)*1000,1)
        return "invalid"
    except Exception as e:
        return type(e).__name__


def recover(identity):
    with scoring.deploy_lock(META):
        if session()!=identity or board() is not False:
            return "changed"
        if not safe_window(fetch(URL+"restock"),time.time()):
            return "hold"
        if (META/"agent"/"STOP").exists() or not official_launcher((HOME/"run.sh").read_text()):
            return "hold"
        deps=json.loads((META/"deploys.json").read_text())
        version=next(d["version"] for d in reversed(deps) if d.get("status") in ("watch","kept"))
        if session()!=identity or time.time()-float(identity[2])<=180:
            return "changed"
        record(event="restart",version=version,session=identity[1])
        subprocess.run(["tmux","kill-session","-t",identity[1]],check=True,timeout=6)
        startup_retry.launch(HOME,META,version)
        return "launched"


class Watch:
    def __init__(self):
        self.start=self.previous=self.identity=None
        self.retry=0

    def sample(self,now,alive,identity):
        if alive is not False or not identity:
            self.start=self.previous=self.identity=None
            return False
        if self.identity!=identity or self.previous is None or now-self.previous>55:
            self.start=now
        self.previous=now
        self.identity=identity
        return now-self.start>180 and now>=self.retry


def main():
    with (META/".rejoin_r4.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        w=Watch()
        while time.time()<END:
            tick=time.monotonic()
            try:
                identity=session()
                alive=board()
                now=time.monotonic()
                ready=w.sample(now,alive,identity)
                record(event="sample",alive=alive,session=identity and identity[1],
                       seconds=round(now-w.start) if w.start else 0,
                       local_ms=probe("http://127.0.0.1:8771"),
                       funnel_ms=probe("https://<shop-public-url>:8443"))
                if ready:
                    status=recover(identity)
                    record(event=status)
                    if status=="launched":
                        w.retry=time.monotonic()+600
                    if status!="hold":
                        w.sample(now,None,None)
            except Exception as e:
                w.sample(tick,None,None)
                record(event="error",kind=type(e).__name__)
            time.sleep(max(1,30-(time.monotonic()-tick)))


if __name__=="__main__":
    main()
