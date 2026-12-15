import os
P = 'state/a2a_new_v11.py'
R = [
("return '아쉽게도 ' + '·'.join(ok[:4]) + _p + ' 지금 없어요. 약 %d분 뒤 입고되면 신선한 걸로 챙겨 드릴게요.' % mins",
 "return '죄송해요, ' + '·'.join(ok[:4]) + _p + ' 지금 저희 가게에 없어요.'"),
("'지금은 기한 짧은 것뿐이라 다음 입고(약 %d분 뒤)에 신선한 걸로 드릴게요.' % mins",
 "'지금은 기한 짧은 것뿐이라 신선한 것은 없어요.'"),
("'아쉽게도 %s는 지금 없어요. 약 %d분 뒤 입고되면 신선한 걸로 챙겨 드릴게요.' % (wd, mins)",
 "'죄송해요, %s는 지금 저희 가게에 없어요.' % wd"),
("'아쉽게도 그 물건은 지금 없어요.'", "'죄송해요, 그 물건은 지금 저희 가게에 없어요.'"),
("지금 없어요\\\\. 약 \\\\d+분 뒤 입고되면 신선한 걸로 챙겨 드릴게요)", "지금 없어요\\\\. 약 \\\\d+분 뒤 입고되면 신선한 걸로 챙겨 드릴게요|지금 저희 가게에 없어요)"),
("            r2 = None\n            if alt:", "            r2 = None\n            if alt and not re.search(r'권하지|없으면 없|없다고', text):"),
]
def run(args, kit):
    src = open(P, encoding='utf-8').read()
    new = src; miss = []
    for i, (a, b) in enumerate(R):
        if a in new: new = new.replace(a, b)
        else: miss.append(i)
    compile(new, 'v11', 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_449.py', 'w', encoding='utf-8').write(src)
        open(P + '.tmp', 'w', encoding='utf-8').write(new)
        os.replace(P + '.tmp', P)
    return {'missing_patterns': miss, 'applied': bool(args.get('apply') and not kit.testing), 'promise_left': new.count('입고되면')}