def test(run,k):
 assert k.testing
 for op in ('pickup_122','chair_excludes_sofa'):
  base=run({'op':op},k);assert base['regression_pass'] is False and not base['deploy_ready']
  cand=run({'op':op,'candidate':True},k);assert cand['regression_pass'] and not cand['deploy_ready'],cand
 assert run({'op':'address_only','candidate':True},k)['regression_pass']
