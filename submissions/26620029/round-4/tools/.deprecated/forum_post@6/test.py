import pathlib
def test(run, kit):
    g = {"__name__": "forum_test"}
    exec(compile(pathlib.Path("playbook/forum_post_test.py").read_text(encoding="utf-8"), "forum_post_test.py", "exec"), g)
    return g["test"](run, kit)
