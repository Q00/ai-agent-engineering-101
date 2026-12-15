from pathlib import Path

def test(run, kit):
    result = run({}, kit)
    assert isinstance(result, dict)
    assert all(Path(k).suffix in ('.json', '.md') for k in result)
