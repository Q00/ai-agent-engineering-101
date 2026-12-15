"""Attribute only the shop's successful supply receipts. No signing or sending."""
import math
import re
import statistics

CREDIT=10**15
GUIDE=195
TX=re.compile("0x[0-9a-fA-F]{64}")


def receipts(hashes):
    import httpx
    from market_board_feed import RPC
    try:
        res=httpx.post(RPC,json=[
            dict(jsonrpc="2.0",method="eth_getTransactionReceipt",params=[h],id=i)
            for i,h in enumerate(hashes)],timeout=5)
        res.raise_for_status()
        return res.json()
    except httpx.HTTPError as exc:
        raise OSError("supply receipt request unavailable") from exc


def reconcile(events,fetch=receipts):
    transfers={}
    for row in events:
        if row["kind"]!="supply":
            continue
        key=row.get("tx_hash")
        if not isinstance(key,str) or not TX.fullmatch(key):
            continue
        if key.lower() in transfers:
            raise ValueError("duplicate supply transaction")
        transfers[key.lower()]=row
    pending=[h for h,v in transfers.items() if not v.get("network_wei")]
    if not pending:
        return
    keys=pending[:20]
    try:
        batch=fetch(keys)
    except (OSError,ValueError,TimeoutError,ImportError):
        return
    if not isinstance(batch,list):
        return
    for item in batch:
        try:
            i=item["id"]
            result=item["result"]
            if (type(i) is not int or not 0<=i<len(keys) or result["transactionHash"].lower()!=keys[i]
                    or int(result["status"],16)!=1):
                continue
            cost=int(result["gasUsed"],16)*int(result["effectiveGasPrice"],16)
            if cost>0:
                transfers[keys[i]]["network_wei"]=cost
        except (ValueError,TypeError,KeyError,AttributeError):
            continue


def charges(supply):
    observed=[r["network_wei"] for r in supply if type(r.get("network_wei")) is int and r["network_wei"]>0]
    waiting=len(supply)-len(observed)
    # Conservative marginal cost for an additional purchase, even if one order contains two items.
    next_fee=max(GUIDE,math.ceil(statistics.median(observed)/CREDIT)) if observed else GUIDE
    actual=round(sum(observed)/CREDIT)
    return dict(network_confirmed=len(observed),network_waiting=waiting,network_actual=actual,
                network_next=next_fee,network_total=actual+waiting*next_fee)
