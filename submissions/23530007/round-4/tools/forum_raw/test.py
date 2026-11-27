def test(run, kit):
    assert "error" in run({"path": "state/other.txt"}, kit)
    assert "error" in run({"path": "state/infodesk/../x.txt"}, kit)
    assert "error" in run({"path": "/etc/passwd"}, kit)
    assert run({"path": "state/infodesk/a.txt", "_text": "x" * 2001}, kit).get("error") == "too long"
    assert run({"path": "state/infodesk/a.txt", "_text": "x" * 2000}, kit).get("ok")