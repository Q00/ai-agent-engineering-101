def test(run,k):
 v=run({'op':'fridge_alternatives','candidate':True,'catalog':True},k)
 assert v['ok'],v
 g=run.__globals__
 assert g['fixture']()['case9'] and g['fixture']()['case10']['problems']
 try:g['Inbox']()/'policy.json'
 except AssertionError:pass
 else:raise AssertionError('private files accessible')
 r=run({'op':'preserve_v16'},k)
 assert type(r['ok']) is bool
 return {'ok':True,'fridge_gate':v['ok'],'preservation_result':r}
