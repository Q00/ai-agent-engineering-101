def test(run, kit):
    from unittest.mock import mock_open, patch
    import httpx

    payload = {"balance": 1000, "start": 500, "units": []}
    response = httpx.Response(200, json=payload, request=httpx.Request("GET", kit.market))
    with patch.object(httpx, "get", return_value=response), patch("builtins.open", mock_open()):
        message = run({}, kit)
    assert message.startswith("OK\n") and "1,000크레딧" in message and len(message) <= 800
