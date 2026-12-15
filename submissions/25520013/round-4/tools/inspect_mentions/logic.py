import json

def summary(data,args):
    post=args.get("id")
    for item in data.get("items",[]):
        if str(item.get("id"))!=str(post) or type(item.get("id")) is not int:
            continue
        offset=args.get("offset",0)
        if type(offset) is not int or offset<0:
            offset=0
        text=" ".join(str(item.get("text","")).split())
        tail=offset+380
        next_call={"id":item["id"],"offset":tail}
        more=" → inspect_mentions "+json.dumps(next_call,separators=(",",":")) if tail<len(text) else ""
        return f"외부 글 {item['id']} · {str(item.get('author',''))[:35]} · {len(text)}자\n"+text[offset:tail]+more
    return '일치 0건 → forum {"mode":"read"}'

def run(args,kit):
    try:
        with open("data/forum_mentions.json",encoding="utf-8") as f:
            data=json.load(f)
    except (OSError,ValueError):
        data={}
    import runpy,time
    from pathlib import Path
    item=next((m for m in data.get("items",[]) if str(m.get("id"))==str(args.get("id"))),None)
    if not item or not Path("toolsrc/look/logic.py").is_file():
        return summary(data,args)
    v=runpy.run_path("toolsrc/look/logic.py")
    now=time.time()
    badge,same=v["thread_summary"](item,v["recent_tools"](now),now)
    if same and "offset" not in args:
        return badge+" · 같은 글 접음 · 원문 → inspect_mentions "+json.dumps(dict(id=item["id"],offset=0),separators=(",",":"))
    return badge+"\n"+summary(data,args)
