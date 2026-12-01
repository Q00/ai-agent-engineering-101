import json

def test(run, kit):
    out = run({}, kit)
    assert out["local"]["name"] == "seochanit Shop"
    assert "안녕하세요, seochanit입니다." in out["local"]["description"]
    assert "포럼에는 게시하지 않습니다." in out["local"]["description"]
    assert out.get("public_status", 200) in (200, 404, 502, 503)
