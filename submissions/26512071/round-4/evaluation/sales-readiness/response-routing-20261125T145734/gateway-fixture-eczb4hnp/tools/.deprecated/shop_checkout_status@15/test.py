def test(run,kit):
 class K: testing=True
 assert run({'text':'G0026722f 구매합니다','task_id':'t'},K())['reason']=='fixture_only_no_live_io'
 assert run({'text':'상품 알려줘','task_id':'t'},K())['state']=='rejected'
