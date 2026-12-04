"""Keep per-SKU inquiries across restock windows; this queue never buys stock."""
import hashlib
import json
import math
from pathlib import Path
import re
import threading
import time
import unicodedata

SKU = re.compile(r'\bG[0-9a-f]{8}\b', re.I)
ACTIVE = {'awaiting_customer', 'needs_identification', 'inquiry', 'needs_source', 'waiting_wholesale', 'quoted', 'needs_confirmation', 'verifying_inventory', 'purchased', 'stock_reserved', 'purchase_uncertain'}
_LOCKS = {}
_LOCKS_GUARD = threading.Lock()

# Conservative checks for the product types seen in our inquiries. Unknown or
# ambiguous types need an exact SKU/model/name, not a guessed semantic match.
PRODUCT_TYPES = {
    'shoes': ('농구화','운동화','신발','basketball shoe','sneaker','shoes'),
    'monitor': ('모니터','monitor'),
    'computer': ('컴퓨터','데스크톱','데스크탑','조립pc','본체','desktop','computer','gaming pc'),
    'refrigerator': ('냉장고','refrigerator','fridge'),
    'rice_cooker': ('밥솥','rice cooker'),
    'washing_machine': ('세탁기','washing machine','washer'),
    'dryer': ('건조기','dryer'),
    'phone': ('휴대전화','휴대폰','스마트폰','smartphone','mobile phone'),
}

def compact(text):
    return ''.join(c for c in unicodedata.normalize('NFKC',str(text)).casefold() if c.isalnum())

def validate_product_match(request, candidate):
    original=request.get('original_request') or (request.get('messages') or [{}])[0].get('text','')
    sku=candidate.get('sku')
    explicit={'G'+s[1:].lower() for s in SKU.findall(original)}
    if explicit:
        if sku not in explicit:raise ValueError('Product mismatch: selected SKU differs from original customer SKU')
        return 'exact customer SKU'
    name=str(candidate.get('name') or '')
    requested={kind for kind,terms in PRODUCT_TYPES.items() if any(compact(t) in compact(original) for t in terms)}
    offered={kind for kind,terms in PRODUCT_TYPES.items() if any(compact(t) in compact(name) for t in terms)}
    # Computer-related wording must not turn a monitor request into a desktop.
    if 'monitor' in requested:requested.discard('computer')
    if 'monitor' in offered:offered.discard('computer')
    if requested and (len(requested)!=1 or offered!=requested):
        raise ValueError('Product mismatch or ambiguity: candidate type does not match the original customer request; ask the customer, do not bind or buy')
    sizes = re.findall(r'(?<![a-z0-9.])(\d+(?:\.\d+)?)\s*mm(?![a-z0-9])', original.casefold())
    if sizes and not set(sizes).issubset(re.findall(r'(?<![a-z0-9.])(\d+(?:\.\d+)?)\s*mm(?![a-z0-9])', name.casefold())):
        raise ValueError('Requested size in mm is unverified. Ask for a size-confirmed listing before offering this item.')
    models=[m for m in re.findall(r'\b(?=[a-z0-9-]*[a-z])(?=[a-z0-9-]*\d)[a-z0-9-]{5,}\b',original.casefold())
            if not re.fullmatch(r'\d+(?:ml|mm|kg|gb|tb|hz|inch)',m)]
    name_tokens={compact(t) for t in re.findall(r'[a-z0-9-]+',name.casefold())}
    if models and not all(compact(m) in name_tokens for m in models):
        raise ValueError('Product mismatch: exact customer model number is absent from candidate')
    if requested:return 'customer product type and any explicit model matched'
    if models:return 'exact customer model matched'
    if len(compact(name))>=6 and compact(name) in compact(original):return 'exact catalog name in customer request'
    raise ValueError('Product match is uncertain; obtain an exact customer SKU/model/name instead of guessing')


class SourcingQueue:
    def __init__(self, root):
        self.path = Path(root) / '.kit/sourcing-requests.json'
        with _LOCKS_GUARD:
            self.lock = _LOCKS.setdefault(str(self.path.resolve()), threading.RLock())

    def read(self):
        if not self.path.exists():
            return {'version': 1, 'requests': {}}
        state = json.loads(self.path.read_text(encoding='utf-8'))
        if not isinstance(state, dict) or state.get('version') != 1 or not isinstance(state.get('requests'), dict):
            raise ValueError('Invalid sourcing queue; preserve and inspect it')
        for key, request in state['requests'].items():
            if (not isinstance(request, dict) or request.get('id') != key or
                (request.get('sku') is not None and (not isinstance(request['sku'], str) or not SKU.fullmatch(request['sku']))) or
                request.get('status') not in ACTIVE | {'closed'} or not isinstance(request.get('messages'), list)):
                raise ValueError('Invalid sourcing request; preserve and inspect it')
        return state

    def save(self, state):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix('.tmp')
        temporary.write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')
        temporary.replace(self.path)

    def capture(self, event, identified_sku=None):
        if event.kind not in ('human', 'a2a'):
            return []
        if event.kind == 'human' and isinstance(event.data, dict) and event.data.get('app_target') == 'DailyMart':
            return []  # This purchase goes through the consent-based app, not shop procurement.
        if re.search(r'환불|고장|취소|\b(?:refund|broken|cancel)\b', event.text, re.I):
            return []  # after-sale problems are not automatic procurement requests
        if isinstance(event.data, dict) and any(k in event.data for k in ('tx_hash','payment_mandate','checkout_mandate')):
            return []  # payment evidence is not a new stock request
        skus = {'G'+s[1:].lower() for s in SKU.findall(event.text)}
        if identified_sku is not None:
            if not isinstance(identified_sku, str) or not SKU.fullmatch(identified_sku):
                raise ValueError('A valid catalog SKU is required')
            skus.add('G'+identified_sku[1:].lower())
        if isinstance(event.data, dict):
            for key in ('sku', 'item'):
                value = event.data.get(key)
                if isinstance(value, str) and SKU.fullmatch(value):
                    skus.add('G'+value[1:].lower())
        with self.lock:
            state = self.read()
            ids = []
            sender = getattr(event, 'claimed_sender', None)
            same_conversation = [r for r in state['requests'].values() if r['status'] in ACTIVE and
                ((event.task and r.get('task_id') == event.task) or (not event.task and
                 (r.get('customer') == sender if sender else r.get('customer_label') == event.frm)))]
            if not skus and len(same_conversation) == 1:
                skus = {same_conversation[0]['sku']}
            # A customer's product words must survive even before a catalog SKU is known.
            for sku in sorted(skus, key=str) if skus else [None]:
                scope = event.task or sender or event.frm
                request_id = 'src-' + hashlib.sha256(f'{scope}:{sku}'.encode()).hexdigest()[:20]
                matching = [r for r in same_conversation if r['sku'] == sku]
                if len(matching) == 1:
                    request_id = matching[0]['id']
                if state['requests'].get(request_id, {}).get('status') == 'closed':
                    request_id = 'src-' + hashlib.sha256(f'{scope}:{sku}:{event.id}'.encode()).hexdigest()[:20]
                request = state['requests'].setdefault(request_id, {
                    'id': request_id, 'sku': sku, 'customer': sender, 'customer_label': event.frm,
                    'task_id': event.task, 'created_at': time.time(),
                    'status': 'inquiry' if sku else 'needs_identification', 'messages': []})
                request.setdefault('original_request',request['messages'][0]['text'] if request['messages'] else event.text[:2000])
                request['last_customer_at'] = time.time()
                request.pop('preparation_reminded_for',None)
                request.pop('preparation_notified_for',None)
                if request['status'] == 'awaiting_customer':
                    request['status'] = 'inquiry' if request['sku'] else 'needs_identification'
                    request.pop('notified_window', None)
                request['last_event_id'] = event.id
                request['messages'] = (request['messages'] + [{'id': event.id, 'text': event.text[:2000]}])[-6:]
                ids.append(request_id)
            if ids:
                self.save(state)
            return ids

    def inventory(self, units, blocked, restock=None):
        available = {u.get('sku') for u in units if u.get('unit') not in blocked and
                     (u.get('kind') != 'food' or isinstance(u.get('expires_at'), (int, float)) and u['expires_at'] > time.time())}
        with self.lock:
            state = self.read()
            for request in state['requests'].values():
                if request['status'] in ACTIVE:
                    if isinstance(restock,dict):
                        request['restock_observed'] = dict(restock,observed_at=time.time())
                    request['requested_sku_available'] = request['sku'] in available
                    if request['requested_sku_available']:
                        request['quote_preparation_pending'] = False
                    quoted_units = {u['unit'] for u in (request.get('quote') or {}).get('units', []) if u.get('unit')}
                    owned_units = {u.get('unit') for u in units}
                    if request['status'] == 'verifying_inventory' and quoted_units and quoted_units <= owned_units:
                        request['status'] = 'purchased'
                    if request['sku'] not in available and request['status'] == 'inquiry':
                        request['status'] = 'needs_source'
                    if request['requested_sku_available'] is False and request['status'] in ('needs_source', 'waiting_wholesale') and isinstance(restock, dict):
                        request['next_opens_at'] = restock.get('opens_at')
                        if restock.get('open') is False:
                            request['status'] = 'waiting_wholesale'
            self.save(state)

    def observed_tool(self, name, args, output, started_at=None):
        result = output.get('result') if isinstance(output, dict) and output.get('ok') else None
        if name == 'contact_customer' and not output.get('ok'):
            result = {'contacted': False, 'error': output.get('error'), 'outcome_unconfirmed': True}
        if name == 'wholesale_buy' and output.get('payments_sent'):
            result = {'error': 'payment evidence exists after tool failure', 'payments_sent': output['payments_sent']}
        if not isinstance(result, dict):
            return
        with self.lock:
            state = self.read()
            if name == 'market_snapshot' and args.get('kind') == 'catalog' and result.get('status') == 200 and isinstance(result.get('data'),list):
                # Preserve read evidence even if the model omitted source_request_id.
                rows = [{k:r.get(k) for k in ('sku','name','category','kind','list_price')}
                        for r in result['data'] if isinstance(r,dict) and isinstance(r.get('sku'),str) and SKU.fullmatch(r['sku'])][:40]
                state['catalog_observations'] = (state.get('catalog_observations',[]) +
                    [{'at':time.time(),'query':args.get('match'),'source_request_id':args.get('source_request_id'),'rows':rows}])[-4:]
            for request in state['requests'].values():
                if request['status'] not in ACTIVE:
                    continue
                if name == 'market_snapshot' and args.get('kind') == 'catalog' and args.get('source_request_id') == request['id']:
                    rows = result.get('data')
                    if result.get('status') == 200 and isinstance(rows, list):
                        request['catalog_checked_at'] = time.time()
                        request['catalog_query'] = args.get('match')
                        request['catalog_candidates'] = [{k:r.get(k) for k in ('sku','name','category','kind','list_price')}
                            for r in rows if isinstance(r, dict) and isinstance(r.get('sku'),str) and SKU.fullmatch(r['sku'])][:20]
                if (name == 'wholesale_quote' and args.get('sku') == request['sku'] and
                    (not args.get('source_request_id') or args['source_request_id'] == request['id']) and
                    request['status'] not in ('purchase_uncertain', 'verifying_inventory', 'purchased', 'stock_reserved')):
                    body = result.get('data') or {}
                    request['quote_attempted_at'] = time.time()
                    if result.get('status') == 402 and isinstance(body, dict) and body.get('quote'):
                        request.update(status='quoted', quote=body, quoted_at=started_at if started_at is not None else time.time())
                        request['quote_preparation_pending'] = False
                    else:
                        request['status'] = 'waiting_wholesale'
                        request['last_quote_status'] = result.get('status')
                if name == 'contact_customer' and args.get('customer') == request.get('customer'):
                    request['last_contact_at'] = time.time()
                    request['last_contact_result'] = result
                    if result.get('route') == 'no_registered_card':
                        request['contact_route'] = 'no_registered_card'
                        request['quote_preparation_pending'] = False
                        if request['status'] not in ('stock_reserved','purchased','verifying_inventory','purchase_uncertain'):
                            request['status'] = 'awaiting_customer'
                            request['blocker'] = 'No registered callback card. Await a new customer message or make one factual public update; do not retry private contact.'
                    # An outgoing inquiry or response is NOT automatic approval to spend.
                response = args.get('response') if isinstance(args.get('response'), dict) else {}
                quote_id = args.get('quote') or response.get('quote')
                if name == 'wholesale_buy' and quote_id and quote_id == (request.get('quote') or {}).get('quote'):
                    request['last_purchase_result'] = result
                    if result.get('status') == 200:
                        request['status'] = 'verifying_inventory'
                    elif result.get('error') == 'wholesale closed':
                        request['status'] = 'waiting_wholesale'
                    else:
                        request['status'] = 'purchase_uncertain'
            self.save(state)

    def update(self, args):
        with self.lock:
            state = self.read()
            action = args.get('action', 'list')
            if action == 'list':
                return self.summary()
            request = state['requests'].get(args.get('id'))
            if request is None:
                raise ValueError('Unknown sourcing request id')
            if action == 'get':
                return {k: request.get(k) for k in ('id','sku','status','customer','task_id','requirements','agreed_terms',
                                                   'quote','quoted_at','last_contact_result','contact_route','last_event_id','blocker',
                                                   'catalog_query','catalog_candidates','catalog_checked_at','last_shop_reply',
                                                   'quote_preparation_pending','restock_observed')} | {
                    'next_action': self.next_action(request),
                    'recent_messages': request.get('messages', [])[-2:]}
            if action == 'identify':
                sku = args.get('sku')
                if request['sku'] is not None or request['status'] not in ('needs_identification','awaiting_customer'):
                    raise ValueError('Only an unidentified request can be bound to a catalog SKU')
                candidate = next((r for r in request.get('catalog_candidates',[]) if r['sku'] == sku), None)
                if candidate is None:
                    candidate = next((r for ob in reversed(state.get('catalog_observations',[]))
                        if ob.get('source_request_id') in (None,request['id'])
                        for r in ob['rows'] if r['sku'] == sku),None)
                if candidate is None:
                    raise ValueError('Choose a SKU returned by market_snapshot catalog with this source_request_id')
                evidence=validate_product_match(request,candidate)
                request.update(sku=sku,status='awaiting_customer' if request['status']=='awaiting_customer' else 'inquiry',identified_product=candidate,
                               product_match_evidence=evidence)
                self.save(state)
                return request
            if action != 'update':
                raise ValueError('Use list, get or update')
            if args.get('status') is not None:
                if args['status'] not in ACTIVE | {'purchased', 'closed'}:
                    raise ValueError('Invalid sourcing status')
                if request['sku'] is None and args['status'] not in ('needs_identification','awaiting_customer','closed'):
                    raise ValueError('Identify the product from catalog before advancing this request')
                if request['status'] == 'purchase_uncertain' and args['status'] != 'purchase_uncertain':
                    raise ValueError('Uncertain payment needs verified reconciliation; do not clear it with a status flag')
                if args['status'] in ('verifying_inventory', 'purchased', 'stock_reserved') and request['status'] != args['status']:
                    raise ValueError('Purchase progress must come from actual finalization and inventory observations')
                if args['status'] == 'closed' and not str(args.get('blocker') or request.get('blocker') or '').strip():
                    raise ValueError('Closing a sourcing request needs a concrete reason')
                request['status'] = args['status']
            for key in ('requirements', 'agreed_terms', 'blocker'):
                if key in args:
                    request[key] = str(args[key])[:1200]
            self.save(state)
            return request

    @staticmethod
    def next_action(request):
        status=request['status']
        if request.get('quote_preparation_pending') and not request.get('blocker'):
            return 'Prepare a READ-ONLY wholesale quote before asking for purchase approval. Identify a suitable SKU; when wholesale opens inspect price/grade and present a conditional offer. Do not buy yet.'
        if status=='awaiting_customer':
            return 'Wait for a new customer event; no restock wake or repeated private ping. A factual public update is optional.'
        if request.get('sku') is None:
            return 'Search catalog by model number or short product term, then select a returned SKU for this inquiry; no buying.'
        if status in ('needs_source','waiting_wholesale','inquiry'):
            return 'Obtain an exact-SKU quote when wholesale opens, then confirm feasible terms before buying.'
        if status=='quoted':return 'Inspect quote costs/quality; confirm customer terms before payment.'
        if status=='purchase_uncertain':return 'Reconcile existing payment; do not send a second payment.'
        if status=='stock_reserved':return 'Await verified payment/settlement; do not buy replacement stock.'
        return 'Review saved evidence and requirements; do not claim a sale without settlement.'

    def customer_replied(self, event_id, text, state):
        if state != 'input_required':return
        with self.lock:
            saved=self.read()
            for request in saved['requests'].values():
                if request.get('last_event_id')==event_id and request['status'] in ACTIVE:
                    request['last_shop_reply']={'at':time.time(),'text':text[:1500]}
                    if request['status'] not in ('stock_reserved','purchased','verifying_inventory','purchase_uncertain'):
                        request['status']='awaiting_customer'
                        request['quote_preparation_pending'] = not request.get('quote') and not request.get('blocker') and request.get('requested_sku_available') is not True and request.get('contact_route')!='no_registered_card'
            self.save(saved)

    def quote_before_reply(self,event_id):
        """A fresh open window can prepare an offer without consent to spend."""
        for request in self.active_for_event(event_id):
            restock=request.get('restock_observed') or {}
            if (request['status'] in ('needs_identification','inquiry','needs_source','waiting_wholesale','awaiting_customer') and
                not request.get('blocker') and not request.get('quote') and
                request.get('requested_sku_available') is not True and
                (request.get('sku') or request.get('catalog_candidates')) and restock.get('open') is True and
                time.time()-restock.get('observed_at',0)<120 and
                (not restock.get('closes_at') or time.time()<restock['closes_at']) and
                request.get('quote_attempted_at',0)<request.get('last_customer_at',0)):
                return request['id']
        return None

    def preparation_reminders(self):
        with self.lock:
            saved=self.read();due=[]
            for request in saved['requests'].values():
                if (request['status']=='awaiting_customer' and request.get('quote_preparation_pending') and
                    not request.get('blocker') and request.get('preparation_reminded_for')!=request.get('last_event_id')):
                    request['preparation_reminded_for']=request.get('last_event_id')
                    due.append({'id':request['id'],'sku':request.get('sku'),'restock':request.get('restock_observed'),
                                'next_action':self.next_action(request)})
                    if len(due)==2:break
            if due:self.save(saved)
            return due

    def preflight_contact(self,args):
        records=[r for r in self.read()['requests'].values() if r['status'] in ACTIVE and r.get('customer')==args.get('customer')]
        if records and all(r.get('contact_route')=='no_registered_card' for r in records):
            raise ValueError('Customer has no callback card; await a new message or use one factual public update. No repeated private ping.')

    def restore_reply_waits(self):
        """Recover waits in older queue files from actual sent-reply receipts, not plans."""
        path=self.path.parent.parent/'logs/react.jsonl'
        if not path.exists():return 0
        receipts={}
        for line in path.read_text(encoding='utf-8').splitlines():
            try:entry=json.loads(line)
            except ValueError:continue
            args=entry.get('args') or {}
            if entry.get('action')=='reply' and entry.get('observation')=='sent' and args.get('state')=='input_required':
                receipts[args.get('to')]=entry
        changed=0
        with self.lock:
            saved=self.read()
            for request in saved['requests'].values():
                entry=receipts.get(request.get('last_event_id'))
                if (entry and entry.get('ts',0)>=int(request.get('last_customer_at',request['created_at'])) and
                    (request['status'] in ('needs_identification','inquiry','needs_source','waiting_wholesale','quoted','needs_confirmation') or
                     request['status']=='awaiting_customer' and 'quote_preparation_pending' not in request)):
                    request['status']='awaiting_customer'
                    request['last_shop_reply']={'at':entry['ts'],'text':str(entry['args'].get('text',''))[:1500]}
                    request['quote_preparation_pending']=not request.get('quote') and not request.get('blocker') and request.get('requested_sku_available') is not True and request.get('contact_route')!='no_registered_card'
                    changed+=1
            if changed:self.save(saved)
        return changed

    def summary(self):
        with self.lock:
            return [{k: r.get(k) for k in ('id', 'sku', 'customer', 'task_id', 'last_event_id', 'status',
                                          'requested_sku_available', 'requirements', 'agreed_terms', 'contact_route', 'blocker')}
                    | {'last_request': r['messages'][-1]['text'][:500] if r.get('messages') else '',
                       'catalog_candidates': r.get('catalog_candidates',[])[:5], 'next_action':self.next_action(r)}
                    for r in self.read()['requests'].values() if r['status'] in ACTIVE][-8:]

    def publication_key(self, request_id):
        request = self.read()['requests'].get(request_id)
        if request is None or request['status'] not in ACTIVE:
            raise ValueError('Public sourcing update needs an actual active request id')
        if request.get('identified_product'):
            validate_product_match(request,request['identified_product'])
        window = (request.get('quote') or {}).get('quote') or request.get('next_opens_at') or request['created_at']
        return f'sourcing:{request_id}:{window}'

    def due_at_window(self, restock):
        if not isinstance(restock, dict) or restock.get('open') is not True:
            return []
        window = str(restock.get('opens_at'))
        with self.lock:
            state = self.read()
            due = []
            for r in state['requests'].values():
                prepare = (r['status']=='awaiting_customer' and r.get('quote_preparation_pending') and
                           not r.get('blocker') and r.get('preparation_notified_for')!=r.get('last_event_id'))
                if (r['status'] not in ('needs_identification', 'needs_source', 'waiting_wholesale') and not prepare) or r.get('notified_window') == window:
                    continue
                if len(due) == 3:
                    break
                r['notified_window'] = window
                if prepare:r['preparation_notified_for']=r.get('last_event_id')
                due.append({'id': r['id'], 'sku': r['sku'], 'customer': r.get('customer'),
                            'original_request': (r.get('original_request') or r['messages'][0]['text'])[:400]
                                                if r.get('original_request') or r.get('messages') else '',
                            'status': r['status'], 'requires_fresh_customer_confirmation': True,
                            'read_only_quote_before_confirmation':True,'next_action':self.next_action(r)})
            if due:
                self.save(state)
            return due[:3]

    def active_for_event(self, event_id):
        return [r for r in self.read()['requests'].values()
                if r.get('last_event_id') == event_id and r['status'] in ACTIVE]

    def preflight_buy(self, args):
        if args.get('tx_hash'):
            return  # finalization-only retry sends no new payment
        quote = args.get('response') or {}
        if not isinstance(quote, dict):
            raise ValueError('Wholesale response must be an object')
        records = [r for r in self.read()['requests'].values()
                   if (r.get('quote') or {}).get('quote') == quote.get('quote') and quote.get('quote')]
        for request in records:
            candidate=request.get('identified_product') or {'sku':request['sku']}
            validate_product_match(request,candidate)
            for unit in request.get('quote',{}).get('units',[]):
                if unit.get('sku')!=request['sku']:
                    raise ValueError('Product mismatch: quoted unit SKU differs from the saved inquiry')
                if unit.get('name'):
                    validate_product_match(request,unit)
            if request['status'] in ('purchase_uncertain', 'verifying_inventory', 'purchased', 'stock_reserved', 'closed'):
                raise ValueError('This quote already has a purchase outcome; reconcile or finalize without paying again')
            if not isinstance(request.get('agreed_terms'), str) or not request['agreed_terms'].strip():
                raise ValueError('Record actual customer-confirmed price and requirements before buying for this inquiry')
            lifetime = request['quote'].get('expires_in')
            if type(lifetime) not in (int, float) or not math.isfinite(lifetime) or lifetime <= 0 or time.time() >= request['quoted_at'] + lifetime:
                raise ValueError('Saved sourcing quote expired; obtain fresh terms before paying')

    def preflight_quote(self, args):
        records = self.read()['requests']
        selected = args.get('source_request_id')
        if selected in records and records[selected]['sku'] is None and records[selected]['status'] in ('needs_identification','awaiting_customer'):
            # The model explicitly chose both request and SKU. Bind that selection to
            # observed catalog evidence before the read-only quote; never auto-buy.
            self.update({'action':'identify','id':selected,'sku':args.get('sku')})
            records = self.read()['requests']
        eligible = [r for r in records.values() if r['sku'] == args.get('sku') and r['status'] in
                    ('inquiry', 'needs_source', 'waiting_wholesale', 'quoted', 'needs_confirmation','awaiting_customer')]
        if selected:
            if not any(r['id'] == selected for r in eligible):
                raise ValueError('Quote must match the selected active sourcing request and SKU')
            request=records[selected]
            validate_product_match(request,request.get('identified_product') or {'sku':request['sku']})
            return selected
        if len(eligible) > 1:
            raise ValueError('Multiple customers requested this SKU; supply source_request_id to keep their terms separate')
        if eligible:
            validate_product_match(eligible[0],eligible[0].get('identified_product') or {'sku':eligible[0]['sku']})
        return eligible[0]['id'] if eligible else None

    def preflight_checkout(self, args):
        records = self.read()['requests']
        selected = args.get('source_request_id')
        if selected:
            request = records.get(selected)
            if request is None or request['status'] not in ACTIVE or request['status'] in ('purchase_uncertain','stock_reserved'):
                raise ValueError('Select an active, unreserved sourcing request for checkout')
            if args.get('sku') and request['sku'] != args['sku']:
                raise ValueError('Checkout SKU does not match sourcing request')
            validate_product_match(request,request.get('identified_product') or {'sku':request['sku']})
            return selected
        unit = args.get('unit')
        if isinstance(unit, dict): unit = unit.get('unit') or unit.get('id')
        exact = [r for r in records.values() if r['status'] in ACTIVE and r['status'] not in ('purchase_uncertain','stock_reserved') and any(
                 u.get('unit') == unit for u in (r.get('quote') or {}).get('units', []))]
        eligible = exact or [r for r in records.values() if args.get('sku') and r['sku'] == args['sku'] and
                            r['status'] in ACTIVE and r['status'] not in ('purchase_uncertain','stock_reserved')]
        if len(eligible)>1:
            raise ValueError('Multiple inquiries match checkout; supply source_request_id')
        if eligible:
            validate_product_match(eligible[0],eligible[0].get('identified_product') or {'sku':eligible[0]['sku']})
        return eligible[0]['id'] if eligible else None

    def checkout_issued(self, request_id, result):
        if not request_id or not isinstance(result, dict) or not result.get('checkout_ref'):
            return
        with self.lock:
            state = self.read();request = state['requests'][request_id]
            if result.get('sku') != request['sku']:
                raise ValueError('Verified checkout differs from sourcing SKU')
            request.update(status='stock_reserved', checkout_unit=result.get('unit'), checkout_ref=result['checkout_ref'])
            self.save(state)
