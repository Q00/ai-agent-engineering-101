def test(run,k):
 x=run({},k)
 assert all(x[t] for t in ('explicit_retry','other_without_jwt','paid_deferred','missing_without_jwt','one_signature')),x
 y=run({'op':'competition'},k);assert y['ok'] and y['candidate_only'] and 'explicit_consent_reoffers_legacy' in y['cases']
 return y