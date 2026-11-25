"""Evidence side of the internal manager. No model, SDK, message, order, signer or shell execution."""

from contextlib import closing
import os
from pathlib import Path
import time

import ledger_evidence as ledger
import log_evidence as logs
from manager_policy import TOPICS, CHECKS, atomic, load_small, ticket


ROOT = Path("/home/comalswjd/round4-work/submissions/25512085/round-4")
DATA = ROOT/".kit/shop_management/data"
FEED = ROOT/"app/shop-management/data/status.json"
JOB = Path("/run/onjongil-mgmt-input/job.json")
DECISION = Path("/run/onjongil-mgmt-adviser/advice.json")
STATES = {"await_evidence","model_unconfirmed","budget_wait","response_priority","model_confirmed","running"}


def section(db, scan, clock):
    have_log = scan.get("caught_up", True)
    book = ledger.reconcile(db, logs.costs(db) if have_log else {}, limit=25)
    # Make the publication schema positive: do not remove sensitive fields from free-form records.
    recent = [{k:(int(row[k]) if row[k] is not None else None)
               for k in ("settle_seq","settled_at","order_seq","supply_seq","price","fee","net","cost","margin")}
              for row in book["latest"]]
    result = {k:book[k] for k in ("count_settled","count_costed","count_margined","known_margin_sum")}
    result["latest"] = recent
    actions = logs.delivery(db, clock) if have_log else []
    sent = {u for _,st,u,_ in actions if st=="sent" and u}
    issued = {}
    failed = set()
    for ts,st,u,price in actions:
        if not u or price is None:
            continue
        if st=="issued":
            issued[u,price]=ts
        if st=="transport_error" and (u,price) in issued and 0<=ts-issued[u,price]<=600:
            failed.add(u)
    tracked = ledger.settled_units(db, list(sent))
    e = {"complete": bool(scan["complete"]), "clipped_observations": scan["clipped"],
         "issued": sum(st=="issued" for _,st,_,_ in actions),
         "sent": sum(st=="sent" for _,st,_,_ in actions),
         "sent_unkeyed": sum(st=="sent" and not u for _,st,u,_ in actions),
         "failed": sum(st=="transport_error" for _,st,_,_ in actions),
         "distinct_failed_units": len(failed),"unmatched_units":len(sent-tracked),
         "unit_match_only":True, "scope_hours":24}
    if not have_log:
        for k in ("issued","sent","sent_unkeyed","failed","distinct_failed_units","unmatched_units"):
            e[k] = None
    choices = []
    if len(failed)>=2:
        choices.append("delivery_repeats")
    if any(r["margin"] is not None and r["margin"]<0 for r in recent):
        choices.append("negative_margin")
    if result["count_settled"] > result["count_margined"]:
        choices.append("unit_cost_gap")
    if e["unmatched_units"]:
        choices.append("follow_receipt")
    if any(r["margin"] is not None and r["margin"]>0 for r in recent):
        choices.append("verify_profitable")
    return result, e, choices + ["wait_for_evidence"]


def advice(choices, received, now):
    key = ticket(choices)
    state, selected, at, chosen_test = "await_evidence", None, None, None
    if (isinstance(received,dict) and received.get("schema")==1 and received.get("ticket")==key
            and type(received.get("updated")) is int and 0<=now-received["updated"]<=240
            and received.get("state") in STATES):
        state = received["state"]
        if state == "model_confirmed":
            proposed, test, when = received.get("code"), received.get("test"), received.get("decision_at")
            if (isinstance(proposed,str) and proposed in choices and isinstance(test,str) and test in CHECKS[proposed]
                    and type(when) is int and 0 <= now-when <= 86400):
                selected, at, chosen_test = proposed, when, test
            else:
                state = "model_unconfirmed"
    ordered = ([selected] if selected else []) + [k for k in choices if k!=selected]
    return {"state":state,"decision_at":at,"items":[
        {"code":k,"title":TOPICS[k][0],"test":CHECKS[k][chosen_test] if selected==k else TOPICS[k][1],
         "selected":selected==k} for k in ordered]}


def main():
    import fcntl
    os.umask(0o077)
    with (DATA/"singleton").open("a+b") as lock, closing(ledger.open_db(DATA/"evidence.sqlite3")) as db:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        last = None
        next_fetch = 0
        source = {"state":"error","through_seq":0,"as_of":None}
        while True:
            if time.monotonic() >= next_fetch:
                source = ledger.sync(db, max_pages=3)
                delay = {"current":60, "catching_up":8, "error":60}.get(source["state"],source.get("retry_after",60))
                next_fetch = time.monotonic()+max(1,delay)
            now = int(time.time())
            try:
                scan = logs.scan(db, ROOT/"logs/react.jsonl", now=now)
            except (OSError, ValueError):
                scan = {"complete":False, "caught_up":False,"bad":0,"clipped":0}
            book, evidence, choices = section(db,scan,now)
            stamp = int(source["as_of"] or 0)
            ready = source["state"]=="current" and 0 <= now-stamp <= 300 and scan["caught_up"] and len(choices)>1
            allowed = choices if ready else ["wait_for_evidence"]
            job = {"schema":1, "observed":stamp, "ready":ready, "options":allowed, "ticket":ticket(allowed)}
            atomic(JOB, job, 0o644, 2048)
            try:
                decision = load_small(DECISION)
            except (OSError,ValueError,TypeError,RecursionError):
                decision = None
            review = advice(allowed,decision,now)
            view = {"schema":1,"updated":now,"source":{"state":source["state"],"through_seq":source["through_seq"],
                    "as_of":stamp},"book":book,"events":evidence,"advice":review}
            atomic(FEED,view,0o600,32768)
            state = (source["state"],scan["caught_up"],review["state"])
            if state != last:
                print("management sync/log cursor/adviser:",*state,flush=True)
                last = state
            time.sleep(max(1,min(12,next_fetch-time.monotonic())))


if __name__ == "__main__":
    main()
