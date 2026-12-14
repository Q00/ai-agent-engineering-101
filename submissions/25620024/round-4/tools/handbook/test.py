def test(run, kit):
    select=run.__globals__['select']
    sample='# 안내\n## 요약\n첫 줄\n## 매입\n매입 내용\n## 금지\n금지 내용\n'
    assert select(sample,'매입')['text']=='## 매입\n매입 내용'
    result=select(sample,'없는 절')
    assert result['sections']==['요약','매입','금지']
    assert result['text']=='## 요약\n첫 줄'
