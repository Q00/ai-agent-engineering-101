from pathlib import Path

def test(run, kit):
    r=run({},kit)
    assert isinstance(r,dict)
    assert any(str(k).startswith('playbook/') for k in r)
