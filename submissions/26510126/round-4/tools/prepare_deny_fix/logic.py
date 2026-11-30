from pathlib import Path


def run(args, kit):
    path = Path('test_handler_choice_logic.py')
    source = path.read_text(encoding='utf-8')
    old = 'if price_limits:deny=re.search(denial+conditions'
    new = 'if price_limits:deny=deny_explicit or re.search(denial+conditions'
    anchor = ' deny=re.search(denial+conditions'
    guard = ' deny_explicit=re.search(denial,text,re.I)\n'
    if new in source and guard in source:
        return {'prepared': True, 'changed': False}
    assert source.count(old) == 1 and source.count(anchor) == 1
    updated = source.replace(old, new).replace(anchor, guard + anchor)
    compile(updated, str(path), 'exec')
    if not kit.testing:
        path.write_text(updated, encoding='utf-8')
    return {'prepared': True, 'changed': True}
