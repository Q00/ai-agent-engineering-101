from unittest.mock import MagicMock, patch
import httpx


def test(run, kit):
    client = MagicMock()
    client.__enter__.return_value = client
    quote = {'quote': 'test', 'total': 1000}
    client.post.return_value = httpx.Response(402, json=quote)
    with patch('httpx.Client', return_value=client):
        assert run({'sku': 'G06c51739', 'quote_only': True}, kit) == {'quote': quote, 'paid': False}
        assert run({'sku': 'G06c51739', 'max_total': 999}, kit)['reason'] == 'max_total exceeded'
    assert client.post.call_count == 2
