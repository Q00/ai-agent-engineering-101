"""Typed, fixed evidence contract for the shop's offline manager. No model-generated verdicts."""

import hashlib
import json
import math
import re


POLICY = "late-reply-acceptance-v1"
BASIC = ("normal","late_retry","replay","independent","changed_request")
EXTRA = ("recovery","qty","grade","concurrent")
SIDES = ("baseline","candidate")
STATES = ("pass","fail","unverified")
EXPECT = {
    "normal":"Exactly one usable mock checkout and one live reservation for a normal purchase.",
    "late_retry":"Same task/SKU at +81s: no new signature or change to existing reservation.",
    "replay":"Same task/SKU at +1s: no new signature or change to existing reservation.",
    "independent":"Another task can buy a remaining unit of the same SKU.",
    "changed_request":"A different SKU in the same task remains purchasable.",
    "recovery":"Return the same mock checkout after a lost reply, no re-sign or reservation change.",
    "qty":"Quantity amendment results in exactly two active units and matching checkouts.",
    "grade":"One matching A unit and checkout only; the superseded B unit is not held.",
    "concurrent":"Three independent two-worker trials, observed overlap, one signature and one active unit per trial.",
}


def need(condition, reason="invalid_evidence"):
    if not condition:
        raise ValueError(reason)


def canonical(obj):
    return json.dumps(obj,ensure_ascii=True,sort_keys=True,allow_nan=False,separators=(",",":")).encode()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def hid(x):
    return type(x) is str and re.fullmatch("[0-9a-f]{64}",x) is not None


def strict_json(raw):
    def unique(items):
        d=dict(items)
        need(len(d)==len(items))
        return d
    return json.loads(raw,object_pairs_hook=unique,parse_constant=lambda _:need(False))


def nat(x, maximum=2**53-1):
    return type(x) is int and 0<=x<=maximum


def keys(d, expected):
    return type(d) is dict and set(d)==set(expected)


def basic(x):
    need(keys(x,BASIC) and all(v in STATES for v in x.values()))
    return x


def trial(x):
    need(type(x) is dict and x.get("status") in STATES)
    if x["status"]=="unverified":
        need(keys(x,("status",)) or (keys(x,("status","overlap")) and x["overlap"] is False))
        return x
    need(keys(x,("status","overlap","overlap_ms","signatures","active_units","responses_with_ticket")))
    need(x["overlap"] is True and type(x["overlap_ms"]) in (int,float)
         and math.isfinite(x["overlap_ms"]) and 0<=x["overlap_ms"]<=12000
         and nat(x["signatures"],8) and nat(x["active_units"],3) and nat(x["responses_with_ticket"],2))
    if x["status"]=="pass":
        need(x["signatures"]==x["active_units"]==1 and x["responses_with_ticket"]>=1)
    return x


def detail(k,x):
    need(type(x) is dict)
    if k=="concurrent":
        need(keys(x,("status","trials")) and type(x["trials"]) is list and len(x["trials"])==3)
        r=[trial(t)["status"] for t in x["trials"]]
        need(x["status"]==("fail" if "fail" in r else "pass" if r==["pass"]*3 else "unverified"))
        return x
    need(k in EXTRA and x.get("status") in (*STATES,"needs_confirmation"))
    if x["status"]=="unverified":
        need(keys(x,("status",)))
        return x
    flags=("original_returned","original_state","confirmation_requested")
    need(keys(x,("status","active_units","returned_tickets","signatures",*flags,
                 *(("old_B_active",) if k=="grade" else ()))))
    need(all(type(x[z]) is bool for z in flags) and nat(x["active_units"],3) and nat(x["signatures"],8)
         and type(x["returned_tickets"]) is int and -1<=x["returned_tickets"]<=3)
    if k=="grade":
        need(type(x["old_B_active"]) is bool)
    if x["status"]=="pass":
        need(not x["confirmation_requested"])
        if k=="recovery":
            need(x["original_returned"] and x["original_state"] and x["active_units"]==x["returned_tickets"]==x["signatures"]==1)
        elif k=="qty":
            need(x["active_units"]==x["returned_tickets"]==2 and x["signatures"]>=2)
        else:
            need(not x["old_B_active"] and x["active_units"]==x["returned_tickets"]==1 and x["signatures"]>=2)
    return x


def judge(prior,again,controls,extras,integrity):
    for view in (prior,again):
        need(keys(view,SIDES))
        for side in SIDES:
            basic(view[side])
    need(keys(controls,EXTRA) and all(v in STATES for v in controls.values()) and keys(extras,SIDES))
    for s in SIDES:
        need(keys(extras[s],EXTRA))
        for k in EXTRA:
            detail(k,extras[s][k])
    cb=again["candidate"]
    ce={k:extras["candidate"][k]["status"] for k in EXTRA}
    reasons=[]
    if integrity is not True:
        reasons.append("integrity_changed")
    if again!=prior:
        reasons.append("not_reproduced")
    if (again["baseline"]["late_retry"]!="fail" or any(again["baseline"][k]!="pass" for k in ("normal","independent","changed_request"))
            or "unverified" in again["baseline"].values() or any(extras["baseline"][k]["status"]=="unverified" for k in EXTRA)):
        reasons.append("unverified_baseline")
    if any(controls[k]!="pass" for k in EXTRA):
        reasons.append("unverified_controls")
    reasons.extend(k for k in BASIC if cb[k]!="pass")
    reasons.extend(k for k in EXTRA if ce[k]!="pass")
    return {"outcome":"hold" if reasons else "request","reasons":reasons,
            "basic":sum(cb[k]=="pass" for k in BASIC),"extra":sum(ce[k]=="pass" for k in EXTRA)}
