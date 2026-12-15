import json, os

def test(run, kit):
    r = run({'name': 'jaehoonang', 'description_ko': '시험 설명', 'skills': ['부품 판매']}, kit)
    assert r.get('ok') is True, r
    with open('card.json', encoding='utf-8') as f:
        data = json.load(f)
    assert data['description'] == '시험 설명'
    assert data['skills'] == ['부품 판매']
    bad = run({'name': 'x'}, kit)
    assert bad.get('ok') is False
    return True
