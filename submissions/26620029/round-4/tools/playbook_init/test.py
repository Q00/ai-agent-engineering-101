from pathlib import Path

def test(run, kit):
    r = run({}, kit)
    assert isinstance(r, dict)
    assert any(str(k).endswith('.json') or str(k).endswith('.md') for k in r)
