import httpx

def run(args, kit):
    body={"text":args["text"]}
    if args.get("thread") is not None: body["thread"]=args["thread"]
    if args.get("refs"): body["refs"]=args["refs"]
    r=httpx.post(kit.market+"/api/forum",json=body,headers={"authorization":"Bearer "+kit.token("shop")},timeout=20)
    return {"status":r.status_code,"json":r.json()}
