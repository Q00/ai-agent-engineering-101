import pathlib, traceback

def run(args, kit):
    g={"__name__":"forum_impl"}
    try:
        src=pathlib.Path("playbook/forum_post_logic.py").read_text(encoding="utf-8")
        exec(compile(src,"forum_post_logic.py","exec"),g)
        return g["run"](args,kit)
    except AttributeError as e:
        return {"ok":False,"skipped":True,"reason":"forum post unavailable","error":"AttributeError","detail":str(e),"trace":traceback.format_exc()[-3000:]}
    except Exception as e:
        return {"ok":False,"skipped":True,"reason":"forum post unavailable","error":type(e).__name__,"detail":str(e),"trace":traceback.format_exc()[-3000:]}
