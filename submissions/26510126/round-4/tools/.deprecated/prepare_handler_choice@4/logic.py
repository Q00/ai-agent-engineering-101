from pathlib import Path

def run(args, kit):
    path = Path('test_handler_choice_logic.py')
    source = path.read_text(encoding='utf-8')
    old = '|주세|요청)'
    new = '|주세|요청|확인해\\s*주)'
    if new in source:
        return {'ok': True, 'changed': False}
    if old not in source:
        raise ValueError('checkout request pattern missing')
    source = source.replace(old, new, 1)
    compile(source, str(path), 'exec')
    path.write_text(source, encoding='utf-8')
    return {'ok': True, 'changed': True}
