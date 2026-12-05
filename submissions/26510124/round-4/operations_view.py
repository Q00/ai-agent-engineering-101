"""Bounded, read-only operator projections. Never expose raw wallet/checkouts."""
import json
import shutil
import re
import time
from pathlib import Path

PRIVATE = re.compile(r'(token|secret|password|authorization|private.?key|cookie|jwt|data_hex|signature|checkout_url|app_url)', re.I)


def clean(value):
    if isinstance(value, dict):
        return {str(k): '[비공개]' if PRIVATE.search(str(k)) else clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value[:200]]
    if isinstance(value, str):
        value = re.sub(r'eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+', '[서명 정보 숨김]', value)
        value = re.sub(r'(?i)([?&](?:k|key|token|access_token)=)[^\s&"<>]+', r'\1[비공개]', value)
        value = re.sub(r'(?i)Bearer\s+[A-Za-z0-9._-]+', 'Bearer [비공개]', value)
        value = re.sub(r'(?i)((?:token|secret|password|private_key|authorization)["\s]*[:=]["\s]*)[^\s,"}]+', r'\1[비공개]', value)
        return value[:14000]
    return value if value is None or isinstance(value, (int, float, bool)) else str(value)[:500]


def read(root, relative, default=None, limit=500000):
    path = Path(root) / relative
    try:
        if path.is_symlink() or not path.resolve().is_relative_to(Path(root).resolve()) or path.stat().st_size > limit:
            return default
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def tail(root, relative, count=30):
    path = Path(root) / relative
    try:
        if path.is_symlink() or not path.resolve().is_relative_to(Path(root).resolve()): return []
        with path.open('rb') as stream:
            stream.seek(0, 2)
            start = max(0, stream.tell()-180000)
            stream.seek(start)
            lines = stream.read().decode('utf-8', 'replace').splitlines()[bool(start):]
    except OSError:
        return []
    rows = []
    for line in lines:
        try: rows.append(json.loads(line))
        except ValueError: continue
    return clean(rows[-count:])


def pick(row, *keys):
    return {k: row[k] for k in keys if k in row} if isinstance(row, dict) else {}


RESERVATION_STATES = {'stalled_checkout_unpaid': '결제서를 발급했지만 아직 결제되지 않음',
                      'stalled_checkout_unverified': '결제 여부를 확인하지 못함',
                      'checkout_unverified': '결제 여부를 확인하지 못함',
                      'reservation_state_unreadable': '예약 기록을 읽지 못함'}


def reservation_alerts(context, fresh, now):
    """Plain-language payment alerts, only from an observation whose accounting has been reconciled.

    While a new observation is being reconciled (one to two minutes of every refresh) every past
    sale looks unverified. Showing those rows produced thirteen false alarms at once on 2026-11-30.
    """
    life = context.get('reservation_lifecycle') if isinstance(context, dict) else None
    rows = life.get('alerts', []) if isinstance(life, dict) else []
    if not rows: return []
    if not (isinstance(fresh, dict) and fresh.get('purchase_reconciliation')):
        return ['회계 대조를 갱신하는 중입니다(보통 1~2분). 결제·예약 상태는 대조가 끝난 뒤 다시 표시합니다.']
    groups = {}
    for row in rows:
        if isinstance(row, dict): groups.setdefault(str(row.get('state')), []).append(row)
    result = []
    for state, items in list(groups.items())[:6]:
        ages = [r['age_seconds'] for r in items if type(r.get('age_seconds')) in (int, float)]
        oldest = f", 가장 오래된 건 {round(max(ages)/3600, 1)}시간 전" if ages else ''
        result.append(f"{RESERVATION_STATES.get(state, state)}: {len(items)}건{oldest}. 매니저 탭에서 점검해 보세요.")
    return result


def journal(root, data, balance):
    """Wallet path rebuilt from confirmed purchases and settled sales. None until accounting is reconciled.

    Quote totals and settlement proceeds are exact. Everything else that left the wallet (gas, mostly) is
    the difference to the observed balance and is spread evenly over the purchases, so the path starts at
    the grant and ends at the observed balance.
    """
    try:
        if not data.get('purchase_reconciliation') or type(balance) is not int: return None
        capital = data['launch']['capital_credits']
        offset = (data.get('market_clock') or {}).get('local_minus_market_seconds', 0)
        purchases = read(root, 'state/shop/purchases.json', {})
        buys = []
        for record in purchases.values():
            if record.get('status') != 'confirmed': return None
            units = record['result']['units']
            buys.append({'at': min(u['supplied_at'] for u in units)+offset, 'kind': 'buy',
                         'name': units[0].get('name') or record['sku'], 'units': len(units),
                         'amount': -record['quote_response']['total']})
        sells = [{'at': s['at'], 'kind': 'sell', 'name': s.get('name') or s['sku'], 'units': s.get('units', 1),
                  'amount': s['net_received'], 'price': s.get('price'), 'net_profit': s.get('net_profit')}
                 for s in data.get('sales', [])]
        other = capital+sum(e['amount'] for e in buys+sells)-balance
        share, extra = divmod(other, len(buys)) if buys else (0, 0)
        for index, event in enumerate(buys): event['fees'] = share+(extra if index == len(buys)-1 else 0)
        events = sorted(buys+sells, key=lambda e: e['at'])
        running = capital
        for event in events:
            running += event['amount']-event.get('fees', 0); event['balance'] = running
        if events and running != balance or not buys and other: return None
        # clean() keeps the FIRST 200 items of any list, so hand over the newest 200 only (2026-12-05: with 400
        # the page lost every event after the 200th and 'today' showed no trades).
        return {'capital': capital, 'balance': balance, 'other_credits': other, 'events': events[-200:]}
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def describe_targets(root, targets, inputs, products):
    """For the strategy tab: what each purchase candidate rests on, in plain categories.

    Adds display fields only (name, kind, where each source came from, how many other shops stock it, the
    main basis). Nothing here is read back by planning or purchasing.
    """
    origin = {}
    for row in inputs if isinstance(inputs, list) else []:
        if isinstance(row, dict):
            origin[row.get('id')] = (row['origin'] if row.get('origin') in ('town', 'forum', 'market') else 'customer',
                                     row.get('conversation'))
    town = read(root, '.local/town.json', {}, limit=2000000) or {}
    supply = town.get('supply') if isinstance(town.get('supply'), dict) else None
    for target in targets if isinstance(targets, list) else []:
        if not isinstance(target, dict): continue
        product = products.get(target.get('sku')) or {}
        target['name'] = product.get('name') or target.get('sku')
        target['kind'] = product.get('kind'); target['list_price'] = product.get('list_price')
        people = {'town': set(), 'forum': set(), 'customer': set(), 'market': set()}
        for source in target.get('sources', []) if isinstance(target.get('sources'), list) else []:
            if not isinstance(source, dict): continue
            kind, who = origin.get(source.get('id'), ('customer', source.get('id')))
            source['origin'] = kind; people[kind].add(who)
        target['backers'] = {kind: len(who) for kind, who in people.items()}
        target['basis'] = ('market' if target.get('market_pick') is True else
                           'scarce' if isinstance(target.get('scarcity'), dict) else
                           'customers' if len(people['customer']) >= 2 else 'sales')
        if supply is not None:
            row = supply.get(target.get('sku')) or {}
            target['other_shops'] = {'units': row.get('units', 0), 'shops': row.get('shops', 0), 'at': town.get('at')}


def market_view(root, now, catalog, names):
    """What the market analyst last said and changed, for the storefront and the strategy tab."""
    state = read(root, '.local/market-analyst.json', {}) or {}
    if not isinstance(state, dict) or type(state.get('at')) not in (int, float): return None
    label = lambda sku: (catalog.get(sku) or {}).get('name') or names.get(sku) or sku
    decided = read(root, '.local/stock-analyst.json', {}) or {}
    decided = decided if isinstance(decided, dict) else {}
    live = []
    for uid, row in (decided.get('prices') or {}).items() if isinstance(decided.get('prices'), dict) else []:
        if isinstance(row, dict) and type(row.get('expires')) in (int, float) and row.get('at', now+1) <= now < row['expires']:
            live.append({'unit_id': uid, 'name': label(row.get('sku')), 'grade': row.get('grade'), 'before': row.get('before'),
                         'price': row.get('price'), 'reason': row.get('reason'), 'at': row.get('at'),
                         'market_proposal': row.get('market_proposal'), 'stance': row.get('stance')})
    advice = [{'sku': r.get('sku'), 'name': r.get('name') or label(r.get('sku')), 'reason': r.get('reason'), 'at': r.get('at'),
               'expected_sale_price': r.get('expected_sale_price'), 'min_grade': r.get('min_grade')}
              for r in state.get('advice', []) if isinstance(r, dict) and type(r.get('expires')) in (int, float) and now < r['expires']] \
        if isinstance(state.get('advice'), list) else []
    talk = decided.get('talk') if isinstance(decided.get('talk'), dict) else None
    return {'at': state['at'], 'next_at': state.get('next_at'), 'note': state.get('note'), 'prices': live, 'advice': advice[:5],
            'decided_at': decided.get('at'), 'talk': talk}


DISK_LOW = 20*1024**3     # the shared server disk filled on 2026-12-02 and cut log lines short
STALL_SECONDS = 600       # refresh normally succeeds every 30-40 s


def health_alerts(root, now, usage=None):
    """Owner-facing warnings about the machine and a stalled refresh. Reads only; never blocks a trade."""
    alerts = []
    try:
        disk = usage or shutil.disk_usage(root)
        if disk.free < DISK_LOW:
            alerts.append('조치 필요: 서버 디스크 여유 공간이 %.1fGB(%d%% 사용)뿐입니다. 가득 차면 기록이 깨져 가게가 멈춥니다. '
                          '서버 관리자에게 알리거나 파일을 정리하세요.' % (disk.free/1024**3, round(100*disk.used/disk.total)))
    except (OSError, ValueError, ZeroDivisionError, AttributeError): pass
    state = read(root, '.local/observation-refresh.json', {}) or {}
    at, ok = state.get('at'), state.get('last_success')
    if state.get('status') == 'failed' and type(at) in (int, float) and now-at < 900 and (
            type(ok) not in (int, float) or now-ok >= STALL_SECONDS):
        text = '조치 필요: 관측 갱신이 '+('%d분째' % ((now-ok)//60) if type(ok) in (int, float) else '시작 이후 계속')+' 실패 중이라 매입·판매가 멈춰 있습니다.'
        why = state.get('reconciliation_stop') if isinstance(state.get('reconciliation_stop'), dict) else {}
        reason = why.get('error') or why.get('check') or state.get('detail')
        if isinstance(reason, str) and reason: text += ' 사유: '+clean(reason)[:160]
        alerts.append(text)
    return alerts


def snapshot(root, owner=None, now=None):
    from strategy.runtime import role_context, read_evidence
    from strategy.buy_plan import valid_plan, remaining_targets
    now = time.time() if now is None else now
    saved = read(root, 'state/shop/evidence.json', {}) or {}
    fresh = read_evidence(root, 'shop', now)
    data = fresh or saved
    alerts = []
    try: context = json.loads(role_context(root, 'shop', now))
    except (ValueError, TypeError, KeyError, AttributeError) as error:
        context = {}
        alerts.append('운영 정책 계산 확인 필요: '+type(error).__name__)
    observed = data.get('observed_at')
    if not fresh: alerts.append('관측이 없거나 오래됐습니다. 아래 재고·잔액은 마지막 저장 기록입니다.')
    alerts.extend(health_alerts(root, now))
    units = []
    terms = context.get('calculated_terms', [])
    terms = {r['unit_id']: r for r in terms if isinstance(r, dict) and 'unit_id' in r} if isinstance(terms, list) else {}
    catalog = data.get('catalog', {})
    raw = read(root,'state/shop/evidence_raw.json',{},limit=6000000) or {}
    catalog_names = {r.get('sku'):r.get('name') for r in raw.get('raw',{}).get('catalog',[]) if isinstance(r,dict)}
    for unit in data.get('units', [])[:64]:
        row = pick(unit, 'id','sku','kind','grade','cost','storage_cost','available','supplied_at','expires_at','grade_observed_at')
        row['name'] = (catalog.get(unit.get('sku'), {}) or {}).get('name') or catalog_names.get(unit.get('sku')) or unit.get('sku')
        row['pricing'] = pick(terms.get(unit.get('id'), {}), 'opening_price','price_floor','observed_grade','warranty_hours','clearance','price_review','market_price')
        units.append(row)
    money = data.get('money', {}) or {}
    scale = money.get('credit_wei')
    balance = money.get('balance_wei')
    balance = balance // scale if type(balance) is int and type(scale) is int and scale > 0 else None
    plan = valid_plan(root, now)
    last_plan = read(root, '.local/buy-plan.json', {}) or {}
    analyst = read(root, '.local/analyst-state.json', {}) or {}
    plan_view = pick(plan or last_plan, 'id','at','expires','budget','baseline_spent','targets')
    plan_view.update(valid=bool(plan), next_at=analyst.get('next_at'))
    plan_view['remaining_targets'] = remaining_targets(root, plan) if plan else []
    names = {}
    for entry in last_plan.get('inputs', []):
        for candidate in entry.get('candidates', []): names[candidate.get('sku')] = candidate
    describe_targets(root, plan_view.get('targets', []), last_plan.get('inputs', []), names)
    alerts.extend(reservation_alerts(context, fresh, now))
    reservations = read(root, 'state/shop/reservations.json', {}) or {}
    reservation_rows = [dict(pick(v,'sku','unit_id','state','status','created_at','expires_at','price'), id=k)
                        for k, v in reservations.items() if isinstance(v, dict)] if isinstance(reservations,dict) else []
    roles = []
    labels = {'shop':'손님 응대 · 판매','analyst':'수요 분석 · 매입 전략','inventory':'계획에 따른 소량 매입',
              'marketing':'포럼 탐색 · 재고 홍보','market':'시장 빈틈 분석 · 가격·매입 제안','stock':'우리 판매 기록 분석 · 판매가 결정',
              'debugger':'운영 점검 보고 · 상담'}
    config = read(root, 'agent.json', {}) or {}
    for name, label in labels.items():
        mind = getattr(owner, 'minds', {}).get(name)
        model = config.get('role_models', {}).get(name, {})
        roles.append({'role':name,'label':label,'connected':mind is not None,
                      'model':'Claude Opus' if model.get('backend')=='claude-cli' else '교수님 Terra',
                      'wake_at':getattr(mind,'wake_at',None),
                      'pending':len(getattr(mind,'pending',{})),
                      'health':getattr(getattr(mind,'raw_model',None),'health',None)})
    activity = [pick(r,'ts','role','action','thought') for r in tail(root,'logs/react.jsonl',35)]
    sales = [pick(r,'receipt_id','sku','name','status','at','units','net_profit','price','net_received',
                  'purchase_cost','seller_fee','acquisition_overhead_credits',
                  'profit_before_storage_estimate','estimated_storage_cost','profit_basis')
             for r in data.get('sales', [])[-30:]]
    purchases = read(root,'state/shop/purchases.json',{}) or {}
    purchases = [dict(pick(v,'sku','qty','cost','total','total_credits','at','status','tx_hash'),id=k)
                 for k,v in list(purchases.items())[-30:] if isinstance(v,dict)] if isinstance(purchases,dict) else []
    marketing=read(root,'.local/marketing.json',{}) or {}
    forum=read(root,'.local/strategy-forum.json',{}) or {}
    forum_posts={p.get('id'):p.get('text') for p in forum.get('posts',[]) if isinstance(p,dict)}
    posts=[dict(pick(p,'at','market_at','thread','sku','status','post_id','confirmation'),
                text=forum_posts.get(p.get('post_id'))) for p in marketing.get('posts',[])[-30:] if isinstance(p,dict)]
    inquiries=read(root,'.local/demand-inbox.json',[]) or []
    inquiries=[pick(r,'id','at','text','conversation','origin') for r in inquiries[-20:]] if isinstance(inquiries,list) else []
    replies=[{'at':r.get('ts'),'text':r.get('args',{}).get('text'),'state':r.get('args',{}).get('state')}
             for r in tail(root,'logs/react.jsonl',100) if r.get('role')=='shop' and r.get('action')=='reply']
    guards=None
    shared=getattr(owner,'toolbox',None)
    if shared is not None:
        try: guards=shared.safety.status(dict(shared.tools),now)
        except (OSError,ValueError,KeyError,TypeError,AttributeError): alerts.append('도구 안전 검사 상태를 읽지 못했습니다.')
    from repair_budget import RepairBudget
    return clean({'at':now,'observed_at':observed,'fresh':bool(fresh),'balance_credits':balance,
        'inventory':units,'sales':sales,'purchases':purchases,'roles':roles,'plan':plan_view,
        'workflow':context.get('workflow'), 'budget':context.get('inventory_analysis'),
        'validation_batch':context.get('validation_batch'),
        'execution_pricing':context.get('execution_pricing'),
        'supply_timing':context.get('supply_timing'), 'reservations':reservation_rows,
        'observation_refresh':read(root,'.local/observation-refresh.json',{}),
        'customer_repairs':read(root,'.local/customer-repairs.json',[]),
        'reservation_lifecycle':context.get('reservation_lifecycle'), 'alerts':alerts,
        'marketing':{'posts':posts}, 'activity':activity, 'inquiries':inquiries,'replies':replies,
        'guards':guards,'repair_budget':RepairBudget(root).status(now),
        'flow':pick(read(root,'.local/shop-flow.json',{}),'last'),
        'journal':journal(root,data,balance),'market_analyst':market_view(root,now,catalog,catalog_names),
        'policy':context.get('policy'), 'debugger_enabled':bool(config.get('debugger',{}).get('enabled'))})
