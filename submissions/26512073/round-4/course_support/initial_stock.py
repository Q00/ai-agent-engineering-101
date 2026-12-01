"""Operator-authorized initial inventory allowance. Tracks invoices; never buys itself."""
from contextlib import contextmanager
import copy
import json
import math
from pathlib import Path
import time


class InitialStock:
    def __init__(self, root, config=None):
        self.path=Path(root)/'.kit/initial-stock.json'
        self.config=config or {}
        self.enabled=self.config.get('enabled') is True
        self.limit=self.config.get('limit',0)
        if self.enabled and (type(self.limit) is not int or self.limit<=0):
            raise ValueError('Initial stock allowance must be a positive integer')

    @contextmanager
    def locked(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        lock=self.path.with_suffix('.lock')
        try:stream=lock.open('x',encoding='utf-8')
        except FileExistsError:raise ValueError('Initial stock ledger is busy; inspect stale locks, never reset its budget')
        try:
            with stream:stream.write('initial stock ledger mutation')
            yield
        finally:lock.unlink()

    def read(self):
        if not self.path.exists():return {'version':1,'limit':self.limit,'quotes':{},'purchases':{}}
        state=json.loads(self.path.read_text(encoding='utf-8'))
        if (not isinstance(state,dict) or state.get('version')!=1 or state.get('limit')!=self.limit or
            not isinstance(state.get('quotes'),dict) or not isinstance(state.get('purchases'),dict)):
            raise ValueError('Invalid or changed initial stock ledger; preserve and review it')
        for entry in state['purchases'].values():
            if type(entry.get('amount')) is not int or entry['amount']<=0 or entry.get('status') not in ('reserved','uncertain','finalized','inventory_verified','released'):
                raise ValueError('Invalid initial stock purchase record; preserve it')
        if self.charged(state)>self.limit:raise ValueError('Initial stock ledger exceeds its allowance; preserve and review')
        return state

    def save(self,state):
        temp=self.path.with_suffix('.tmp')
        temp.write_text(json.dumps(state,ensure_ascii=False),encoding='utf-8');temp.replace(self.path)

    @staticmethod
    def charged(state):
        return sum(e['amount'] for e in state['purchases'].values() if e['status']!='released')

    def summary(self, compact=False):
        if not self.enabled:return {'enabled':False}
        state=self.read();used=self.charged(state)
        result = {'enabled':True,'limit':self.limit,'spent_or_reserved':used,'remaining':max(0,self.limit-used),
                'purchases':[{k:e.get(k) for k in ('sku','amount','status','units')} for e in state['purchases'].values()],
                'policy':'One unit per SKU; invoice total includes wholesale goods/storage/forum fees. Uncertain outcomes retain the allowance. Sales do not replenish it.'}
        if compact:
            result['purchase_count'] = len(result.pop('purchases'))
        return result

    def resolve(self, args):
        """Resolve only a previously recorded quote; all reserve checks still apply."""
        result = copy.deepcopy(args)
        reference = result.pop('quote_ref', None)
        if reference is not None:
            if not isinstance(reference, str) or not reference:
                raise ValueError('quote_ref must identify an actual saved quote')
            quote = self.read()['quotes'].get(reference)
            if quote is None:
                raise ValueError('Unknown quote_ref; obtain a fresh initial stock quote')
            if 'response' in result and result['response'] != quote['response']:
                raise ValueError('Modified response conflicts with quote_ref')
            result['response'] = copy.deepcopy(quote['response'])
        return result

    def quoted(self,args,output,started_at):
        if not self.enabled or args.get('purpose')!='initial_stock':return
        if args.get('source_request_id'):raise ValueError('Initial basket quotes must not impersonate a customer inquiry')
        result=output.get('result') or {}
        body=result.get('data') or {}
        if not output.get('ok') or result.get('status')!=402 or not isinstance(body,dict) or not body.get('quote'):return
        if args.get('qty',1)!=1:raise ValueError('Initial basket starts with one unit per SKU')
        units=body.get('units',[])
        if len(units)!=1 or units[0].get('sku')!=args.get('sku'):
            raise ValueError('Initial quote must contain exactly the requested single unit')
        if not isinstance(units[0].get('unit'),str) or not units[0]['unit']:
            raise ValueError('Initial quote has no actual unit id')
        if units[0].get('kind')=='food' and (type(units[0].get('expires_at')) not in (int,float) or not math.isfinite(units[0]['expires_at']) or units[0]['expires_at']<=time.time()):
            raise ValueError('Initial quote food has expired or unverified expiry')
        with self.locked():
            state=self.read()
            state['quotes'][body['quote']]={'sku':args['sku'],'response':body,'at':started_at}
            # Quotes can expire, but never discard purchase outcomes.
            state['quotes']=dict(list(state['quotes'].items())[-40:])
            self.save(state)

    def reserve(self,args):
        if not self.enabled:raise ValueError('No initial stock allowance is enabled')
        if args.get('purpose')!='initial_stock' or args.get('source_request_id'):
            raise ValueError('During the initial basket use purpose:initial_stock without a customer request id; every purchase counts against its shared allowance')
        response=args.get('response')
        if not isinstance(response,dict):raise ValueError('Initial purchase needs its actual quote response')
        qid=response.get('quote')
        with self.locked():
            state=self.read();quote=state['quotes'].get(qid)
            if not quote or quote['response']!=response:raise ValueError('Unknown or modified initial stock quote; obtain it through wholesale_quote purpose:initial_stock')
            if self.config.get('require_customer_demand'):
                from sourcing_queue import SourcingQueue, validate_product_match
                request = SourcingQueue(self.path.parent.parent).read()['requests'].get(args.get('demand_id'))
                if not request or request['sku'] != quote['sku'] or request['status'] not in (
                        'inquiry', 'needs_source', 'waiting_wholesale', 'quoted', 'needs_confirmation', 'awaiting_customer'):
                    raise ValueError('Purchase requires an active buyer request for this exact SKU')
                if time.time() - request.get('last_customer_at', 0) > self.config.get('demand_max_age_seconds', 1800):
                    raise ValueError('Buyer request is stale; wait for renewed interest before spending')
                if request.get('blocker'):
                    raise ValueError('Resolve the recorded customer requirement before spending')
                if request.get('requested_sku_available') is not False:
                    raise ValueError('Check existing stock for the requested SKU before buying')
                validate_product_match(request, response['units'][0])
            ttl=response.get('expires_in')
            if type(ttl) not in (int,float) or not math.isfinite(ttl) or ttl<=0 or time.time()>=quote['at']+ttl:
                raise ValueError('Initial stock quote expired; refresh without paying')
            amount=response.get('total');cap=args.get('max_total')
            if type(amount) is not int or type(cap) is not int or not 0<amount<=min(cap,500000):
                raise ValueError('Invoice exceeds caller cap or existing 500000-credit purchase limit')
            if amount>self.limit-self.charged(state):raise ValueError('Invoice exceeds remaining initial stock allowance')
            active=[e for e in state['purchases'].values() if e['status']!='released']
            if any(e['sku']==quote['sku'] for e in active):raise ValueError('One unit per SKU already reserved or bought; choose another SKU')
            if qid in state['purchases'] and state['purchases'][qid]['status']!='released':
                raise ValueError('Quote already has a purchase outcome; do not repay')
            state['purchases'][qid]={'sku':quote['sku'],'amount':amount,'status':'reserved','at':time.time(),
                                    'units':[u['unit'] for u in response['units']]}
            if self.config.get('require_customer_demand'):
                state['purchases'][qid]['demand_id'] = request['id']
            self.save(state)
        return qid

    def outcome(self,args,output):
        if not self.enabled:return
        response=args.get('response') or {};qid=args.get('quote') or response.get('quote')
        with self.locked():
            state=self.read();entry=state['purchases'].get(qid)
            if not entry:return
            result=output.get('result') if output.get('ok') else None
            if isinstance(result,dict) and result.get('status')==200:
                entry.update(status='finalized',tx_hash=result.get('tx_hash'))
            elif isinstance(result,dict) and result.get('error')=='wholesale closed' and not output.get('payments_sent') and not args.get('tx_hash'):
                entry['status']='released'  # existing tool returns this before pay()
            else:
                entry['status']='uncertain'
            entry['last_result']=output
            self.save(state)

    def inventory(self,units):
        if not self.enabled:return
        owned={u.get('unit') for u in units}
        with self.locked():
            state=self.read()
            for entry in state['purchases'].values():
                if entry['status'] in ('finalized','uncertain','reserved') and set(entry['units'])<=owned:
                    entry['status']='inventory_verified'
            self.save(state)

    def window_due(self,restock):
        if not self.enabled or not isinstance(restock,dict) or restock.get('open') is not True:return False
        with self.locked():
            state=self.read();window=restock.get('opens_at')
            if self.charged(state)>=self.limit or state.get('notified_window')==window:return False
            state['notified_window']=window;self.save(state)
            return True
