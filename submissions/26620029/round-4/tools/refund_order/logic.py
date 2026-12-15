import pathlib

def run(args, kit):
    g = {"__name__": "refund_order_impl"}
    exec(compile(pathlib.Path("playbook/refund_order_logic.py").read_text(encoding="utf-8"), "refund_order_logic.py", "exec"), g)
    return g["run"](args, kit)
