"""Private settlement reconciliation. No buyer/contact data leaves this module."""
import base64
import collections
import json
import re
import statistics

HASH = re.compile("[0-9a-f]{64}")


def resolve(root, events, audit):
    """Value a sealed receipt from the local verified cache. Only a unique cert audit
    may associate it with a checkout. Never backfill by buyer name or amount alone."""
    grouped = collections.defaultdict(list)
    for a in audit:
        if a.get("data_matches") is True and a.get("has_cert") is True:
            grouped[a.get("unit")].append(a)
    claimed = {x["checkout_hash"] for x in events if x.get("checkout_hash")}
    result = []
    for e in events:
        row = dict(e)
        result.append(row)
        if e.get("kind") != "settle" or not e.get("sealed") or type(e.get("amount")) is int:
            continue
        if type(e.get("seq")) is not int or not HASH.fullmatch(str(e["sealed"])):
            continue
        try:
            path = root/"data/sealed-cache"/(str(e["seq"])+".json")
            s = json.loads(path.read_bytes())
            if (s.get("schema") != 1 or s["seq"] != e["seq"] or s["sealed"] != e["sealed"]
                    or not isinstance(s.get("unit"),str) or not s["unit"]
                    or not isinstance(s.get("sku"),str) or not s["sku"]
                    or type(s["price"]) is not int or type(s["shop_fee"]) is not int
                    or not 0 <= s["shop_fee"] < s["price"]):
                continue
            matches = [a for a in grouped[s["unit"]] if a.get("sku")==s["sku"]
                       and a.get("price")==s["price"] and 0 <= e["ts"]-a["ts"] <= 125
                       and HASH.fullmatch(str(a.get("jwt_sha256","")))]
            if len(matches) != 1:
                continue
            h = base64.urlsafe_b64encode(bytes.fromhex(matches[0]["jwt_sha256"])).decode().rstrip("=")
            if h in claimed:
                continue
            claimed.add(h)
            row.update(amount=s["price"],shop_fee=s["shop_fee"],sku=s["sku"],
                       unit=s["unit"],checkout_hash=h,verified_private=True)
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            continue
    return result


def accrued(events, previous, now, hourly):
    """Allocate each positive charge to the interval since the prior charge.
    Zero-charge supplies do not reset the clock. Estimate the unbilled tail separately."""
    start = now-86400
    charges = sorted((e["ts"],e["storage"]) for e in events if e.get("kind")=="supply"
                     and (e.get("storage") or 0)>0 and start<=e["ts"]<=now)
    if not previous or previous > start or type(hourly) not in (float,int) or hourly < 0:
        return None, None
    total = 0
    for stamp,value in charges:
        if stamp < previous:
            return None,None
        total += value if previous >= start else value*(stamp-start)/max(stamp-previous,1)
        previous = stamp
    tail = round(hourly*(now-max(previous,start))/3600)
    return round(total)+tail,tail


def performance(talk, events, now, checkout):
    verified = {e["checkout_hash"] for e in events if e["kind"]=="settle" and e.get("checkout_hash")}
    hours = []
    for period in (24,6,1):
        start = now-period*3600
        segment = [r for r in talk if start <= r["ts"] <= now]
        elapsed = sorted(r["elapsed_ms"] for r in segment if type(r.get("elapsed_ms")) is int)
        issued = {checkout(r):r["ts"] for r in segment if checkout(r)}
        # Leave a full payment window and one feed refresh for ledger propagation.
        eligible = {k for k,v in issued.items() if v <= now-240}
        wins = eligible & verified
        hours.append(dict(hours=period, turns=len(segment), attached=len(issued),
                          waiting=len(issued)-len(eligible), eligible=len(eligible), converted=len(wins),
                          conversion_pct=round(100*len(wins)/len(eligible),1) if eligible else None,
                          median=round(statistics.median(elapsed)/1000,1) if elapsed else None,
                          p90=round(elapsed[(len(elapsed)*9-1)//10]/1000,1) if elapsed else None,
                          timeouts=sum(str(r.get("reply","")).startswith("확인하는 데 조금 시간이 걸리고") for r in segment)))
    return hours
