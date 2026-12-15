def run(args, kit):
    p = 'notes.md'
    try:
        with open(p, encoding='utf-8') as f:
            old = f.read()
    except FileNotFoundError:
        old = ''
    good = '5만 크레딧이 넘는 매입만 앱으로 주인 허락을 받는다.'
    bad = {
        '앱 주인 승인과 응답 없이는 신규 매입하지 않는다.',
        '앱 승인 없이는 신규 매입하지 않는다.',
        '앱이 열리고 주인 승인이 확인되기 전까지 신규 매입 금지.',
        '앱이 열리고 승인되기 전까지 신규 매입 금지.'
    }
    lines = old.splitlines()
    result = []
    found = False
    for line in lines:
        s = line.strip()
        if s in bad:
            continue
        if s == good or s == '- ' + good:
            if found:
                continue
            found = True
            result.append('- ' + good if s.startswith('- ') else good)
        else:
            result.append(line)
    if not found:
        heading = '지금까지 배운 것'
        if heading in result:
            result.insert(result.index(heading) + 1, '- ' + good)
        else:
            result = [heading, '- ' + good, ''] + result
    new = '\n'.join(result) + ('\n' if result else '')
    if new != old:
        with open(p, 'w', encoding='utf-8') as f:
            f.write(new)
    return {'updated': new != old, 'correct_count': new.count(good)}
