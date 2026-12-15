import pathlib

def run(args, kit):
    g={"__name__":"forum_impl"}
    try:
        exec(compile(pathlib.Path("playbook/forum_post_logic.py").read_text(encoding="utf-8"),"forum_post_logic.py","exec"),g)
        result=g["run"](args,kit)
        return result if isinstance(result,dict) else {"result":result}
    except Exception as e:
        return {"ok":False,"skipped":True,"reason":"forum post unavailable","error":type(e).__name__}
