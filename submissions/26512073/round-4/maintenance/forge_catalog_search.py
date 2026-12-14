"""Codex-assisted catalog search repair. Forge with mocked HTTP; no live reads/payments."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'course_support'))
import agent_kit as kit

LOGIC = r'''
import httpx,re,unicodedata
PATHS={'inventory','demand','catalog','restock','supply-prices'}
def normalize(text):
    return ''.join(c for c in unicodedata.normalize('NFKC',str(text)).casefold() if c.isalnum())
def filtered(rows,q):
    if not isinstance(q,str) or not q.strip(): return rows
    query=normalize(q)
    exact=[r for r in rows if normalize(r.get('sku',''))==query]
    if exact:return exact
    models=re.findall(r'\b(?=[a-z0-9-]*[a-z])(?=[a-z0-9-]*\d)[a-z0-9-]{5,}\b',q.casefold())
    if models:
        # Exact model tokens outrank surrounding brand/specification words.
        return [r for r in rows if all(normalize(m) in normalize(r.get('name','')) for m in models)]
    direct=[r for r in rows if query in normalize(r.get('name',''))]
    if direct:return direct
    words=[normalize(w) for w in q.split() if len(normalize(w))>=2]
    return [r for r in rows if words and all(w in normalize(r.get('name','')) for w in words)]
def run(args,kit):
    kind=args.get('kind','inventory')
    if kind not in PATHS:return {'error':'bad kind'}
    headers={'authorization':'Bearer '+kit.token('shop')} if kind=='inventory' else {}
    response=httpx.get('https://market.ourolabs.ai/api/'+kind,headers=headers,timeout=8)
    data=response.json()
    result={'status':response.status_code,'data':data}
    if kind=='catalog' and isinstance(data,list) and args.get('match'):
        matches=filtered(data,args['match'])
        result.update(data=matches[:20],catalog_search={'query':args['match'],'match_count':len(matches),
            'returned':min(20,len(matches)),'truncated':len(matches)>20,
            'notice':'Candidates only. Verify product type/specification with buyer; category neighbors are not substitutes. Empty means this query did not match.'})
    return result
'''

TEST = r'''
from unittest.mock import patch
import httpx
def test(run,kit):
    rows=[{'sku':'G58b20aad','name':'LG G4 27G411BW 27-inch monitor','category':'Monitors'},
          {'sku':'G11111111','name':'Samsung DV90TA040TE dryer','category':'Washing machines/dryers'},
          {'sku':'G22222222','name':'Other monitor','category':'Monitors'}]
    search=run.__globals__['filtered']
    assert search(rows,'LG G4 27G411BW monitor')[0]['sku']=='G58b20aad'
    assert search(rows,'27g411bw')[0]['sku']=='G58b20aad'
    assert search(rows,'G58B20AAD')[0]['sku']=='G58b20aad'
    assert search(rows,'washing machine')==[]
    assert len(search(rows,'monitor'))==2
    def send(client,request,**kwargs):
        assert request.method=='GET' and request.url.path=='/api/catalog'
        assert 'authorization' not in request.headers
        return httpx.Response(200,json=rows,request=request)
    with patch.object(httpx.Client,'send',send):
        result=run({'kind':'catalog','match':'LG G4 27G411BW monitor'},kit)
        assert len(result['data'])==1 and result['catalog_search']['match_count']==1
    return {'model_number_search':'passed','no_category_substitution':True,'live_network':0}
'''

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true',required=True)
    parser.parse_args()
    args={'name':'market_snapshot','description':'Codex-assisted search repair. Read inventory/demand/catalog/restock/supply-prices by kind. Catalog match searches exact SKU/model number first, then normalized product words; at most 20 candidates with match_count. source_request_id associates read evidence. Verify actual product type; no automatic category substitutes. No payments.',
          'permission':{'network':['market.ourolabs.ai'],'identity':['shop'],'timeout':15},'logic':LOGIC,'test':TEST}
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    base=ROOT/'logs/setup'/('codex-catalog-search-'+stamp)
    base.with_suffix('.json').write_text(json.dumps({'actor':'Codex coding assistant, not the market model','candidate':args,'live_network':0,'live_payments':0},indent=2)+'\n',encoding='utf-8')
    signer=SimpleNamespace(url=None,grant=lambda *a:None,revoke=lambda *a:[])
    ctx={'market':'https://market.ourolabs.ai','name':'offline-test','tokens':{},'addresses':{},'signer':signer}
    result=kit.Toolbox(ROOT,ctx).forge(args)
    base.with_name(base.name+'-result').with_suffix('.json').write_text(json.dumps({'actor':'Codex coding assistant','result':result},indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result))
    raise SystemExit(0 if result.get('test')=='passed' else 1)

if __name__=='__main__':main()
