from pathlib import Path

def test(run, kit):
    r = run({}, kit)
    assert isinstance(r, dict)
    assert 'error' not in r or r['error'] != 'playbook directory not found'
