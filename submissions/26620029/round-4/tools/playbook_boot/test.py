from pathlib import Path

def test(run, kit):
    result = run({}, kit)
    assert isinstance(result, dict)
    assert (Path('.') / 'playbook').exists()
