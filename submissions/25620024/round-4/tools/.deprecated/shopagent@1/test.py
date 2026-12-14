def test(run,kit):
    result=run({"text":"김치 추천"},kit)
    assert result["state"]=="input_required"
    assert result["reply"]
