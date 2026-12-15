def test(run, kit):
    from unittest.mock import patch

    call = run.__globals__["_call"]
    name = run.__globals__["TOOL_NAME"]
    if name == "note":
        result = run({"text": ""}, kit)
        assert result.startswith("FAIL:")
    elif name == "buy":
        assert run({"items": [{"sku": "X", "qty": True}]}, kit).startswith("FAIL:")
        with patch.dict(run.__globals__, {"_call": lambda *args: {"open": False}}):
            result = run({"items": [{"sku": "X", "qty": 1}]}, kit)
        assert result.startswith("FAIL: 공급 창 닫힘")
    elif name == "price":
        assert run({"sku": "X", "grade": "A", "credits": -1}, kit).startswith("FAIL:")
        with patch.dict(run.__globals__, {"_call": lambda *args: {"units": 2, "min": 1400, "max": 1500}}):
            result = run({"sku": "X", "grade": "A", "credits": 1000}, kit)
        assert result.startswith("OK") and "1,400~1,500크레딧" in result
    elif name == "customers":
        with patch.dict(run.__globals__, {"_call": lambda *args: {"asks": {"X": 2}, "miss": {"X": {"6h": 2}}}}):
            result = run({"mode": "demand"}, kit)
        assert result.startswith("OK") and "X 2건" in result
    else:
        with patch.dict(run.__globals__, {"_call": lambda *args: {"status": 503}}):
            result = run({"mode": "post"}, kit)
        assert result.startswith("FAIL: HTTP 503")
    assert run.__globals__["_call"] is call and len(result) <= 800
    return "input and result contract"

_note_base = test
def test(run, kit):
    from io import StringIO
    from unittest.mock import patch
    _note_base(run, kit)
    ns = run.__globals__
    class Buffer(StringIO):
        def __exit__(self, *args):
            pass
    buf = Buffer("옛 관찰" * 1000 + "\n보류\n중복\n보류\n")
    with patch.dict(ns, {"open": lambda *a, **k: buf, "_supply_context": lambda text: text}):
        assert ns["_request"]({"text": " 중복 "}, kit).startswith("OK")
        assert buf.getvalue() == "보류\n중복\n"
        for i in range(12):
            ns["_request"]({"text": str(i) + "값" * 390}, kit)
        assert len(buf.getvalue()) <= 3000 and buf.getvalue().splitlines()[0] == "5" + "값" * 390
    return "whole recent decisions within 3000 characters"
