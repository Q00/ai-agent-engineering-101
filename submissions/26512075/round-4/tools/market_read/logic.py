import re
import unicodedata
import httpx

def run(args, kit):
    mode = args.get("mode")
    if mode in ("catalog", "forum"):
        market = kit.market.rstrip("/")
        with httpx.Client(timeout=20) as client:
            if mode == "forum":
                return find_posts(client, market, args)
            query = args.get("query")
            if not isinstance(query, str) or not query.strip():
                raise ValueError("product name or SKU required")
            return find_catalog(client, market, query)
    paths=args.get('paths') or [args.get('path','/.well-known/agent-card.json')]
    out={}
    with httpx.Client(timeout=20, follow_redirects=True) as c:
        for p in paths:
            if not isinstance(p,str) or not p.startswith('/') or p.startswith('//'):
                raise ValueError('invalid path')
            r=c.get(kit.market.rstrip('/')+p)
            try: body=r.json()
            except Exception: body=r.text
            if isinstance(body,str) and args.get('terms'):
                lines=body.splitlines(); indices=set()
                for i,line in enumerate(lines):
                    if any(t.lower() in line.lower() for t in args['terms']): indices.update(range(max(0,i-3),min(len(lines),i+5)))
                body='\n'.join(str(i+1)+': '+lines[i] for i in sorted(indices))
            out[p]={'status':r.status_code,'body':body}
    return out

def get_catalog(client, market):
    response = client.get(market + "/api/catalog")
    response.raise_for_status()
    rows = response.json()
    if isinstance(rows, dict):
        rows = rows.get("items", rows.get("catalog"))
    if not isinstance(rows, list):
        raise ValueError("invalid market catalog")
    return [row for row in rows if isinstance(row, dict) and isinstance(row.get("sku"), str)
            and isinstance(row.get("name"), str)]



def find_catalog(client, market, query):
    words = re.findall(r"[가-힣a-z0-9.]+", unicodedata.normalize("NFKC", query).casefold())
    if not words:
        raise ValueError("product name or SKU required")
    items = get_catalog(client, market)
    words = re.findall(r"[가-힣a-z0-9.]+", re.sub(r"(\d)\s+(kg|ml|g|l)\b", r"\1\2", " ".join(words)))
    found = []
    for item in items:
        name = "".join(unicodedata.normalize("NFKC", item["name"]).casefold().split())
        if "과탄산소다" in name:
            name += "산소계"
        if item["sku"].casefold() == query.strip().casefold() or all(
            re.search(r"(?<![\d.])" + re.escape(w), name) if w[0].isdigit() else w in name for w in words
        ):
            found.append({"sku": item["sku"], "name": item["name"]})
    return {"status": "unique" if len(found) == 1 else "ambiguous" if found else "not_found",
            "total": len(found), "candidates": found[:6]}


def find_posts(client, market, args):
    post = args.get("post_id")
    if isinstance(post, str) and re.fullmatch(r"#?[1-9][0-9]{0,17}", post):
        post = int(post.lstrip("#"))
    sku = args.get("sku")
    if post is not None and (type(post) is not int or post < 1):
        raise ValueError("post_id must be a positive integer")
    if sku is not None and not re.fullmatch(r"G[0-9a-f]{8}", sku, re.I):
        raise ValueError("invalid SKU")
    if not post and not sku:
        raise ValueError("post_id or SKU required")
    params = {"since": post-1, "limit": 1} if post else {"limit": 100}
    response = client.get(market + "/api/forum", params=params)
    response.raise_for_status()
    rows = response.json()
    if not isinstance(rows, list):
        raise ValueError("invalid forum page")
    hits = []
    for row in rows:
        if not isinstance(row, dict) or (post and row.get("id") != post):
            continue
        if sku and not re.search(r"(?<![a-z0-9])" + re.escape(sku) + r"(?![a-z0-9])", str(row.get("text","")), re.I):
            continue
        hits.append({k: row.get(k) for k in ("id", "author", "text")})
    return {"scanned": len(rows), "matches": len(hits), "posts": hits[:10]}
