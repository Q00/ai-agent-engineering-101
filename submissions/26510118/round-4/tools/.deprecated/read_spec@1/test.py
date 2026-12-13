from pathlib import Path
from logic import decode_spec


def test(run, kit):
    text = '첫 줄\n' + ('가구·가전\n' * 2000) + '마지막 줄\n'
    raw = b'\xef\xbb\xbf' + text.encode('utf-8')
    assert decode_spec(raw) == {'ok': True, 'text': text, 'bytes': len(raw)}
    result = run({}, kit)
    path = Path('spec.md')
    if path.is_file():
        data = path.read_bytes()
        assert result == decode_spec(data)
        assert result['text'].strip()
    else:
        assert result == {'ok': False, 'error': 'FileNotFoundError'}
