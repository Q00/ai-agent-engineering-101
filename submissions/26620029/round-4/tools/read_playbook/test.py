from pathlib import Path

def test(run, kit):
    r = run({}, kit)
    assert isinstance(r, dict)
    assert all(str(k).endswith(('.json','.md')) for k in r)
