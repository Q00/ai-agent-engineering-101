from pathlib import Path


def run(args, kit):
    path = Path('test_handler_choice_logic.py')
    source = path.read_text(encoding='utf-8')
    marker = '    nowi=int(time.time());pid='
    guard = '''    requested_grades={g.upper() for g in re.findall(r'(?<![A-Za-z])([ABC])\\s*등급',text,re.I)}
    excluded_grade=re.search(r'C\\s*등급',text,re.I) and re.search(r'안\\s*(?:사|살|삽)|않|아니',text)
    if excluded_grade:requested_grades.discard('C')
    if requested_grades and requested_grades!={grade}:continue
    exact_prices={int(n.replace(',','')) for n in re.findall(r'(?<![\\d,])(\\d[\\d,]*)\\s*(?:원|크레딧|credits)(?!\\s*(?:이하|이상|미만|초과))',text,re.I)}
    if exact_prices and exact_prices!={p}:continue
    stated_hours=[float(h) for h in re.findall(r'(\\d+(?:\\.\\d+)?)\\s*시간\\s*(?:남|정도)',text)]
    if stated_hours and (not isinstance(exp,(int,float)) or any(abs((exp-now)/3600-h)>1 for h in stated_hours)):continue
'''
    if guard in source:
        return {'ready': True, 'changed': False}
    if source.count(marker) != 1:
        raise ValueError('결제 직전 검사 위치를 확인할 수 없습니다')
    updated = source.replace(marker, guard + marker, 1)
    compile(updated, str(path), 'exec')
    if not kit.testing:
        path.write_text(updated, encoding='utf-8')
    return {'ready': True, 'changed': not kit.testing}
