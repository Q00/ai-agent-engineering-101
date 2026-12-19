def test(run,kit):
 encoded=run({'mode':'test_encode','uri':'abc','agent_id':7},kit)
 assert encoded['register'].startswith('0x') and len(encoded['register'])%64==10%64,encoded
 assert encoded['update'].startswith('0x') and len(encoded['update'])>len(encoded['register']),encoded
 uri=run({'mode':'test_uri','name':'shop','shop_url':'https://example.com'},kit)
 assert uri['uri'].startswith('data:application/json;base64,') and uri['card'].endswith('/.well-known/agent-card.json'),uri

