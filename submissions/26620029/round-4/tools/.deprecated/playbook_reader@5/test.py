from pathlib import Path

def test(run, kit):
    result = run({}, kit)
    assert isinstance(result, dict)
    assert all(str(k).startswith('playbook/') for k in result)
    result2 = run({'file':'safety.json'}, kit)
    assert isinstance(result2, dict)
    assert 'playbook/safety.json' in result2
