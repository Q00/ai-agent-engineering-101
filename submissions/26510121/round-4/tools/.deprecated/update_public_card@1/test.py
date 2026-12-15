import json, os

def test(run, kit):
    out = run({}, kit)
    assert out["name"] == "seochanit Shop"
    assert "안녕하세요, seochanit입니다." in out["description"]
    assert "포럼에는 게시하지 않습니다." in out["description"]
    assert os.path.exists("card.json")
    with open("card.json", encoding="utf-8") as f:
        saved = json.load(f)
    assert saved == out
