import pathlib

def test(run, kit):
    g = {"__name__": "shop_handler_test"}
    exec(compile(pathlib.Path("playbook/shop_handler_test.py").read_text(encoding="utf-8"), "shop_handler_test.py", "exec"), g)
    return g["test"](run, kit)
