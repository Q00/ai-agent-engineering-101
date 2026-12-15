import re

def test(run, kit):
    import importlib
    assert re.findall(r'\bG[0-9a-f]{7,8}\b', 'SKU G159be1f8 취나물') == ['G159be1f8']
    assert re.findall(r'\bG[0-9a-f]{7,8}\b', 'G00b8acf0 한 개') == ['G00b8acf0']
    out = run({'text': 'G00b8acf0 한 개 주세요', 'context_id': 'ttest', 'claimed_from': 'tester'}, kit)
    assert isinstance(out, dict) and 'reply' in out
    return True
