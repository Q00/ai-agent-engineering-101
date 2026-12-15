import json

def test(run, kit):
    result = run({}, kit)
    card = json.loads(result)
    assert card["name"] == "seochanit Shop"
    assert "안녕하세요, seochanit입니다." in card["description"]
    assert "포럼에는 게시하지 않습니다." in card["description"]
