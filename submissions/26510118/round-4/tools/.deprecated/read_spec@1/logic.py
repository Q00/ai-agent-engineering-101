from pathlib import Path


def decode_spec(raw):
    return {'ok': True, 'text': raw.decode('utf-8-sig'), 'bytes': len(raw)}


def run(args, kit):
    try:
        return decode_spec(Path('spec.md').read_bytes())
    except (OSError, UnicodeError) as exc:
        return {'ok': False, 'error': type(exc).__name__}
