"""Expand model-selected row references into the unchanged native decision schema.

No intent, product match, consent, condition or price is inferred here.
"""
import json

KINDS={"stock":"current_stock","expiry":"market_food_expiry","wrap":"individual_wrap",
       "manufacturer":"manufacturer_expiry","seconds":"remaining_seconds","count":"listing_count",
       "grams":"listing_weight_g","price":"price_credits","grade":"grade","other":"other"}
FACTS={"count":"listing_count","grams":"listing_weight_g"}
REQUIRED={"a","i","show","t","alt","ok","c","s"}
OPTIONAL={"f","m","r"}
_PUBLIC=object()

def unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError("duplicate model key")
        result[key]=value
    return result

def expand(raw, rows, source_fragments=()):
    if not isinstance(raw,str) or len(raw)>24000:raise ValueError("invalid model decision size")
    value=json.loads(raw,object_pairs_hook=unique)
    if not isinstance(value,dict):raise ValueError("model decision must be an object")
    if "a" not in value:
        return raw,"canonical"  # Existing recorded decisions still use the strict native validator.
    if REQUIRED-value.keys() or value.keys()-(REQUIRED|OPTIONAL):raise ValueError("invalid compact decision fields")
    def row(index):
        if type(index) is not int or not 0<=index<len(rows):raise ValueError("unprepared row reference")
        return rows[index]
    def reference(index,price=_PUBLIC):
        source=row(index)
        return {"sku":source["sku"],"grade":source["grade"],
                "price_credits":source["price_credits"] if price is _PUBLIC else price}
    pick=value["i"];promotion=False
    if type(pick) is list:
        if len(pick)!=2:raise ValueError("invalid negotiated reference")
        if pick[1]=="alt1":
            source=row(pick[0]);price=source["price_credits"]-source["price_credits"]//100
            if source["grade"]!="C" or not source["min_price_credits"]<=price<source["price_credits"]:
                raise ValueError("alternative promotion unavailable")
            item=reference(pick[0],price);promotion=True
        else:item=reference(pick[0],pick[1])
    else:item=None if pick is None else reference(pick)
    infos=value["show"]
    if type(infos) is not list or len(infos)>3:raise ValueError("invalid compact information list")
    info_items=[]
    for entry in infos:
        if type(entry) is not list or len(entry)!=2:raise ValueError("invalid information reference")
        if type(entry[1]) is not str or entry[1] not in {"match","alternative"}:raise ValueError("invalid information relation")
        info_items.append(dict(reference(entry[0]),relation=entry[1]))
    if promotion and (value["alt"] is not True or not any(info["sku"]==item["sku"] and info["grade"]=="C" and info["relation"]=="alternative" for info in info_items)):
        raise ValueError("promotion requires model-selected permitted alternative")
    target=value["t"]
    if type(target) is not list or len(target)!=2:raise ValueError("invalid compact target")
    kind,span=target
    if type(kind) is not str or kind not in {"none","product","exact_sku"}:raise ValueError("invalid target kind")
    if kind=="none" and span is not None:raise ValueError("nonempty nonproduct target")
    canonical_target={"kind":kind,"sku":span if kind=="exact_sku" else None,
                      "label":span if kind=="product" else None}
    conditions=value["c"]
    if type(conditions) is not list or len(conditions)>16:raise ValueError("invalid compact requirements")
    expanded=[]
    for entry in conditions:
        if type(entry) is not list or len(entry)!=4 or type(entry[1]) is not str or entry[1] not in KINDS:
            raise ValueError("invalid compact requirement")
        expanded.append(dict(source_span=entry[0],kind=KINDS[entry[1]],operator=entry[2],value=entry[3]))
    facts=value.get("f",[])
    if type(facts) is not list or len(facts)>6:raise ValueError("invalid compact facts")
    title_facts=[]
    for entry in facts:
        if type(entry) is not list or len(entry)!=4 or type(entry[1]) is not str or entry[1] not in FACTS:
            raise ValueError("invalid compact title fact")
        title_facts.append(dict(sku=row(entry[0])["sku"],kind=FACTS[entry[1]],value=entry[2],evidence=entry[3]))
    assent=value["s"];span_reference=type(assent) is int
    if isinstance(assent,(int,float)):
        if not span_reference or not 0<=assent<len(source_fragments):
            raise ValueError("unbound document permission reference")
        assent=source_fragments[assent]
    actions={"hold":"hold","quote":"conditional_quote"}
    if type(value["a"]) is not str or value["a"] not in actions:raise ValueError("invalid compact action")
    result={"action":actions[value["a"]],"item":item,"info_items":info_items,"target":canonical_target,
            "allow_alternatives":value["alt"],"conditions_complete":value["ok"],"conditions":expanded,
            "inventory_match":value.get("m","unknown"),"assent_span":assent,
            "title_facts":title_facts,"reply":value.get("r","")}
    return json.dumps(result,ensure_ascii=False,allow_nan=False),("compact-v2" if span_reference else "compact-v1")
