import json
from pathlib import Path
from logic import section


def test(run, kit):
    s = '# 제목\n\n## 0. 시작\n원문\n\n## 1. 내용\n### 1.1 소제목\n끝\n'
    assert section(s, 0).endswith('원문')
    assert section(s, 1) == '## 1. 내용\n### 1.1 소제목\n끝'
    assert not run({'chapter': True}, kit)['ok']
    p = Path('spec.md')
    if p.is_file():
        raw = p.read_text(encoding='utf-8-sig')
        for n in range(11):
            v = run({'chapter': n}, kit)
            assert v['ok'] and v['text'] == section(raw, n)
            assert len(json.dumps(v, ensure_ascii=False)) < 5800
