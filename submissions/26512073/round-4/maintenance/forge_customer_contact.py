"""Codex-assisted A2A follow-up helper. Forge/test only; no live messages are sent."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'course_support'))
import agent_kit as kit

LOGIC = '''
import httpx,uuid,ipaddress
from urllib.parse import urlsplit

def checked(url):
    p=urlsplit(url)
    if p.scheme!='https' or p.username or p.password or not p.hostname or p.port not in (None,443):
        raise ValueError('Customer endpoint must use public HTTPS')
    host=p.hostname.lower()
    if host!='market.ourolabs.ai' and not host.endswith('.trycloudflare.com'):
        raise ValueError('Customer host is outside the declared class endpoints')
    return host

def run(args,kit):
    customer=args.get('customer'); text=args.get('text')
    if not isinstance(customer,str) or not customer or not isinstance(text,str) or not 0<len(text)<=3000:
        raise ValueError('customer name and text are required')
    if customer==kit.name:raise ValueError('Do not contact yourself')
    listing=httpx.get(kit.market.rstrip('/')+'/api/agents',timeout=8)
    listing.raise_for_status()
    agents=listing.json().get('agents',[])
    matches=[a for a in agents if a.get('name')==customer]
    if len(matches)!=1:raise ValueError('No unique registered customer; do not invent a URL')
    if not matches[0].get('card'):
        return {'contacted':False,'customer':customer,'route':'no_registered_card',
                'notice':'This customer cannot be privately pinged. Keep input_required while it is connected; give the restock time and ask it to return. Use a factual public forum update if appropriate. Do not claim private delivery or assume purchase consent.'}
    own=[a for a in agents if a.get('name')==kit.name]
    if own and own[0].get('owner') and matches[0].get('owner')==own[0]['owner']:
        raise ValueError('Same-owner trades are not permitted')
    url=matches[0]['card']; host=checked(url)
    response=httpx.get(url,timeout=10);response.raise_for_status(); card=response.json()
    interfaces=[i for i in card.get('supportedInterfaces',[]) if i.get('protocolBinding')=='JSONRPC' and i.get('protocolVersion')=='1.0']
    if not interfaces:raise ValueError('Registered customer has no JSON-RPC A2A 1.0 endpoint')
    endpoint=interfaces[0]['url']
    if checked(endpoint)!=host:raise ValueError('Card endpoint changed host; do not forward information')
    parts=[{'text':text}]
    if args.get('data') is not None:
        if not isinstance(args['data'],dict):raise ValueError('data must be an object')
        parts.append({'data':args['data']})
    message={'role':'ROLE_USER','messageId':uuid.uuid4().hex,'parts':parts,'metadata':{'from':kit.name}}
    if args.get('remote_task_id'):message['taskId']=args['remote_task_id']
    request={'jsonrpc':'2.0','id':uuid.uuid4().hex,'method':'SendMessage','params':{'message':message}}
    reply=httpx.post(endpoint,json=request,headers={'A2A-Version':'1.0'},timeout=80)
    reply.raise_for_status(); result=reply.json()
    if result.get('error'):return {'contacted':False,'error':result['error'],'customer':customer}
    return {'contacted':True,'customer':customer,'result':result.get('result'),
            'notice':'Registry routing is verified; the original claimed sender name and purchase intention remain unverified. A response is not a settlement.'}
'''

TEST = '''
from types import SimpleNamespace
from unittest.mock import patch
import httpx

def test(run,kit):
    k=SimpleNamespace(name='shop',market='https://market.ourolabs.ai')
    card='https://buyer.trycloudflare.com/.well-known/agent-card.json'
    posts=[]
    def send(client,request,**kw):
        if request.method=='GET' and request.url.path=='/api/agents':
            data={'agents':[{'name':'buyer','owner':'other','card':card},{'name':'household','owner':None,'card':None},{'name':'shop','owner':'me','card':'https://shop.trycloudflare.com'}]}
        elif request.method=='GET':
            data={'supportedInterfaces':[{'protocolBinding':'JSONRPC','protocolVersion':'1.0','url':'https://buyer.trycloudflare.com/a2a'}]}
        else:
            import json
            body=json.loads(request.content);posts.append(body)
            assert request.headers['A2A-Version']=='1.0' and 'authorization' not in request.headers
            assert body['method']=='SendMessage' and body['params']['message']['metadata']['from']=='shop'
            assert 'taskId' not in body['params']['message']
            data={'jsonrpc':'2.0','id':body['id'],'result':{'task':{'id':'remote-task','status':{'state':'TASK_STATE_INPUT_REQUIRED'}}}}
        return httpx.Response(200,json=data,request=request)
    with patch.object(httpx.Client,'send',send):
        result=run({'customer':'buyer','text':'Are you still interested in SKU G12345678?'},k)
        assert result['contacted'] and len(posts)==1
        try:run({'customer':'unknown','text':'hello'},k)
        except ValueError:pass
        else:raise AssertionError('Unknown recipient must not be contacted')
        assert len(posts)==1
        result=run({'customer':'household','text':'A follow-up question'},k)
        assert not result['contacted'] and result['route']=='no_registered_card'
        assert len(posts)==1
    return {'protocol':'A2A 1.0','routing':'unique registry card, same host, no auth-token forwarding','live_messages':0}
'''


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true',required=True)
    parser.parse_args()
    args={'name':'contact_customer','description':'Codex-assisted A2A follow-up to an exact registered customer name. Args customer, text, data(optional), remote_task_id(optional; only the task returned by this customer endpoint, never our incoming task). Looks up the registry/card; no buying, payment or token forwarding. Response purchase intention needs model verification.',
          'permission':{'network':['market.ourolabs.ai','trycloudflare.com'],'timeout':110},
          'logic':LOGIC,'test':TEST}
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    base=ROOT/'logs/setup'/('codex-customer-contact-'+stamp)
    base.with_suffix('.json').write_text(json.dumps({'actor':'Codex coding assistant, not the market model','candidate':args,'live_messages':0,'live_payments':0},indent=2)+'\n',encoding='utf-8')
    signer=SimpleNamespace(url=None,grant=lambda *a:None,revoke=lambda *a:[])
    ctx={'market':'https://market.ourolabs.ai','name':'offline-test','tokens':{},'addresses':{},'signer':signer}
    result=kit.Toolbox(ROOT,ctx).forge(args)
    base.with_name(base.name+'-result').with_suffix('.json').write_text(json.dumps({'actor':'Codex coding assistant','result':result},indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result))
    raise SystemExit(0 if result.get('test')=='passed' else 1)


if __name__=='__main__':main()
