from pathlib import Path


def run(args, kit):
    path = Path('test_handler_choice_logic.py')
    source = path.read_text(encoding='utf-8')
    anchor = "    if requested_grades and requested_grades!={grade}:continue\n"
    guard = "    banned_grades={g.upper() for g in re.findall(r'(?<![A-Za-z])([ABC])\\s*(?:등급)?\\s*(?:은|는|을|를)?\\s*(?:말고|제외|빼고|안\\s*(?:사|살|삽))', str(args.get('text','')), re.I)}\n    if grade in banned_grades:continue\n"
    if guard in source:
        return {'ready': True, 'changed': False}
    if source.count(anchor) != 1:
        raise ValueError('등급 검사 위치를 확인하지 못했습니다')
    updated = source.replace(anchor, anchor + guard, 1)
    compile(updated, str(path), 'exec')
    if not kit.testing:
        path.write_text(updated, encoding='utf-8')
    return {'ready': True, 'changed': not kit.testing}
