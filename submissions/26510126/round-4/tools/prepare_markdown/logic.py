import re
from pathlib import Path


def run(args, kit):
    source = Path('tools/customer_handler/logic.py').read_text(encoding='utf-8')
    test = Path('tools/customer_handler/test.py').read_text(encoding='utf-8')
    source, changed = re.subn(r'0\s*<\s*expiry\s*-\s*now\s*<\s*5400\b', '0 < expiry - now < 43200', source)
    if changed != 1:
        raise ValueError(f'할인 시간 조건 일치 건수: {changed}')
    test, test_changed = re.subn(r'(?<!\d)5400(?!\d)', '43200', test)
    compile(source, 'candidate', 'exec')
    compile(test, 'candidate_test', 'exec')
    if not kit.testing:
        Path('test_handler_choice_logic.py').write_text(source, encoding='utf-8')
        Path('test_handler_choice_test.py').write_text(test, encoding='utf-8')
    return {'ok': True, 'written': not kit.testing, 'test_changes': test_changed}
