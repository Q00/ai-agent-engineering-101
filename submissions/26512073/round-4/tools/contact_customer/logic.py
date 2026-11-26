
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
