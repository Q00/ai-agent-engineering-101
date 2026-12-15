import pathlib

def run(args, kit):
    g = {"__name__": "restock_impl"}
    exec(compile(pathlib.Path("playbook/restock_batch_logic.py").read_text(encoding="utf-8"), "restock_batch_logic.py", "exec"), g)
    return g["run"](args, kit)
