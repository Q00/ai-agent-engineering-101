from pathlib import Path

def test(run, kit):
    result = run({}, kit)
    assert isinstance(result, dict)
    assert any(str(k).endswith(('.json', '.md')) for k in result)
