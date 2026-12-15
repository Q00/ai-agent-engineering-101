from logic import section

def test(run,kit):
 s='# 제목\n## 0. 시작\n원문\n## 1. 다음\n중간\n## 11. 합격\n### 11.5 사례\n끝\n'
 assert section(s,0).endswith('원문') and section(s,1).endswith('중간')
 assert section(s,11)=='## 11. 합격\n### 11.5 사례\n끝'
 assert not run({'chapter':True},kit)['ok']