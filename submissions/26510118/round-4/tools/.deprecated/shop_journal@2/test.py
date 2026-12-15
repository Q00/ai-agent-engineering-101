import httpx
from logic import extract,classify
def test(run,kit):
 assert extract({'in_town':4})==(4,[])
 n,s=extract({'in_town':[{'name':'x','thought':'청소기가 고장 나서 바꿔야 한다.'},{'reason':'계란을 사러 왔다.'}]});assert n==2
 with httpx.Client(transport=httpx.MockTransport(lambda q:httpx.Response(503))) as c:assert classify(c,s)==('keyword_fallback',{'청소기':1})
 assert classify(None,[])==('no_public_thoughts',{})
 x=run({'op':'record','kind':'snapshot','text':'잔고 확인','facts':{'sales':0}},kit);assert x['ok'] and not x['persisted']
 assert not run({'op':'record','kind':'snapshot','text':'x','facts':{'long':'a'*5000}},kit)['ok']
