import os
def run(args, kit):
    out = {}
    jobs = [
     ('state/a2a_new_v11.py', [
      ("return '·'.join(ok[:4]) + '는 지금 없습니다(다음 입고 약 %d분 뒤).' % mins",
       "return '아쉽게도 ' + '·'.join(ok[:4]) + '는 지금 없어요. 약 %d분 뒤 입고되면 신선한 걸로 챙겨 드릴게요.' % mins"),
      ("r'([^\\n]*?는 지금 없습니다\\(다음 입고 약 \\d+분 뒤\\)\\.)'",
       "r'([^\\n]*?는 (?:지금 없습니다\\(다음 입고 약 \\d+분 뒤\\)|지금 없어요\\. 약 \\d+분 뒤 입고되면 신선한 걸로 챙겨 드릴게요)\\.)'")]),
     ('state/shop_a2a_v30.py', [
      ("'지금 없습니다')", "'지금 없습니다', '지금 없어요')")]),
    ]
    for p, R in jobs:
        s = open(p, encoding='utf-8').read(); o = s; miss = []
        for a, b in R:
            if a in s: s = s.replace(a, b, 1)
            else: miss.append(a[:25])
        compile(s, p, 'exec')
        out[p] = miss
        if args.get('apply') and not kit.testing and s != o:
            open(p[:-3] + '_bak_miss.py', 'w', encoding='utf-8').write(o)
            open(p + '.tmp', 'w', encoding='utf-8').write(s)
            os.replace(p + '.tmp', p)
    return out