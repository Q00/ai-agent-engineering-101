import json
from pathlib import Path

def test(run, kit):
    if kit.testing:
        return True
    result = run({}, kit)
    assert result['ok'] is True
    assert Path('card.json').exists()
    assert json.loads(Path('card.json').read_text(encoding='utf-8'))['name'] == '온종일마트'
    return True