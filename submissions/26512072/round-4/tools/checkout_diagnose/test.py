def test(run,kit):
 r=run({'terms':['unlikely_test_term']},kit)
 assert 'logs/talk.jsonl' in r and 'orders_card' in r