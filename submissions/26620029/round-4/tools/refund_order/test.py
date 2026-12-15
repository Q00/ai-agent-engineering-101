import pathlib

def test(run, kit):
    g = {"__name__": "refund_order_test"}
    exec(compile(pathlib.Path("playbook/refund_order_test.py").read_text(encoding="utf-8"), "refund_order_test.py", "exec"), g)
    return g["test"](run, kit)
