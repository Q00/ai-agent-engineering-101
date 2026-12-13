import time

def test(run, kit):
    # Ensure the run function can be called without errors and returns expected keys.
    result = run({"action": "scan"}, kit)
    assert isinstance(result, dict), "Result should be a dict"
    assert result.get("status") == "ok", "Status must be ok"
    assert "timestamp" in result, "Timestamp missing"
    # Check that timestamp is recent (within last 5 seconds).
    assert abs(result["timestamp"] - int(time.time())) < 5, "Timestamp not recent"
    return True
