import pathlib

def test(run, kit):
    g = {"__name__": "restock_test"}
    exec(compile(pathlib.Path("playbook/restock_batch_test.py").read_text(encoding="utf-8"), "restock_batch_test.py", "exec"), g)
    return g["test"](run, kit)
