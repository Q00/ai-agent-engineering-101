def test(run,kit):
 r=run({'text':'안녕하세요, 아마-ZONE입니다.','key':'t-test'},kit)
 assert r.get('ok') is True
 assert run({'text':''},kit).get('ok') is False
 assert run({'text':'x'*2001},kit).get('ok') is False

 ok=lambda r: r.get('ok') is True and (r.get('skipped')=='already_posted' or ('아마-ZONE' in r.get('text','') and not r['text'].startswith('{')))   # a real shelf post in this five minutes has the key already
 assert ok(run({'op':'shelf'},kit))
 assert ok(run({'text':'{"op":"shelf"}'},kit))
 assert run({'text':'{"a":1}'},kit).get('error')=='bad_text'
