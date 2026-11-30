from pathlib import Path


def run(args, kit):
    path = Path('test_handler_choice_logic.py')
    source = path.read_text(encoding='utf-8')
    anchor = ' text=matchtext\n asked='
    guard = " if re.search(r'사이즈|치수|\\b\\d{2,3}\\s*mm\\b', matchtext, re.I):\n  return {'reply': msg+' 선택 가능한 사이즈는 재고 기록에서 확인하지 못했습니다.', 'state':'completed'}\n"
    assert source.count(anchor) == 1
    updated = source.replace(anchor, guard + anchor, 1)
    compile(updated, str(path), 'exec')
    if not kit.testing:
        path.write_text(updated, encoding='utf-8')
    return {'ok': True, 'file': str(path)}
