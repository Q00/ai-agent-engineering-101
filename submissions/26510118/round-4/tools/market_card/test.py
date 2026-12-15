import json,httpx
from logic import lookup,B,R,E,ADDR

def test(run,kit):
 def h(req):
  assert req.method=='GET' and 'authorization' not in req.headers
  return {B+'/api/chain':httpx.Response(200,json={'rpc':'https://example.invalid','credit_wei':10}),B+'/ROUND4.md':httpx.Response(200,text='Round 4'),B+'/entities/clearing/.well-known/agent-card.json':httpx.Response(200,json={'name':'정산소'}),R+'/git/trees/HEAD?recursive=1':httpx.Response(200,json={'tree':[{'type':'blob','path':'market/server.py'},{'type':'blob','path':'unrelated/x.py'}]}),R+'/contents/market/server.py':httpx.Response(200,text='α expires β expires'),E+'/api/v2/addresses/'+ADDR+'/transactions?filter=to':httpx.Response(200,json={'items':[{'to':{'hash':ADDR.lower()},'block_number':23},{'to':None}],'next_page_params':{'block_number':22}})}[str(req.url)]
 with httpx.Client(transport=httpx.MockTransport(h)) as c:
  assert json.loads(lookup({'entity':'chain'},c)['text'])['credit_wei']==10
  assert json.loads(lookup({'entity':'clearing'},c)['text'])['name']=='정산소'
  assert lookup({'entity':'docs'},c)['text']=='Round 4'
  assert lookup({'entity':'source_tree'},c)['text']=='market/server.py'
  a=lookup({'entity':'source','path':'market/server.py','find':'expires'},c)
  assert lookup({'entity':'source','path':'market/server.py','find':'expires','offset':a['next_offset']},c)['match_offset']>a['match_offset']
  assert lookup({'entity':'source','path':'market/../server.py'},c)['error']=='invalid_source_path'
  assert lookup({'entity':'source','path':'market/%2fserver.py'},c)['error']=='invalid_source_path'
  a=lookup({'entity':'explorer','path':'https://example.invalid'},c)
  assert a['observed_items']==2 and a['recipient_mismatches']==1 and a['next_page'] and a['block_min']==23
 with httpx.Client(transport=httpx.MockTransport(lambda r:httpx.Response(200,text='<html>'))) as c:
  assert lookup({'entity':'explorer'},c)['error']=='invalid_document'
 assert run({'offset':True},kit)['error']=='invalid_arguments'