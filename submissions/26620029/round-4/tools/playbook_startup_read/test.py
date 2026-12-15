from pathlib import Path

def test(run, kit):
    result = run({}, kit)
    assert isinstance(result, dict)
    assert any(str(k).startswith('playbook/') for k in result)
