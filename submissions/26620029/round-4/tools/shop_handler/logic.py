import pathlib

def run(args, kit):
    g = {"__name__": "shop_handler_impl"}
    exec(compile(pathlib.Path("playbook/shop_handler_logic.py").read_text(encoding="utf-8"), "shop_handler_logic.py", "exec"), g)
    return g["run"](args, kit)
