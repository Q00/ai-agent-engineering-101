def test(run, kit):
    # Read a known existing tool and confirm bounded slicing/offset behavior.
    first = run({"name": "merchant_agent", "filename": "logic.py", "offset": 0, "length": 120}, kit)
    assert "content" in first, first
    assert len(first["content"]) <= 120
    assert first["next_offset"] == len(first["content"])
    second = run({"name": "merchant_agent", "filename": "logic.py", "offset": first["next_offset"], "length": 120}, kit)
    assert "content" in second, second
    assert second["offset"] == first["next_offset"]
    assert len(second["content"]) <= 120
    # Reject traversal, non-allowlisted filenames, and invalid bounds.
    assert "error" in run({"name": "../merchant_agent", "filename": "logic.py"}, kit)
    assert "error" in run({"name": "merchant_agent", "filename": "../../secrets"}, kit)
    assert "error" in run({"name": "merchant_agent", "filename": "logic.py", "offset": -1}, kit)
