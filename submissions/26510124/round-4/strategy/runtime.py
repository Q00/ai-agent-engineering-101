"""Local policy context, not a prewritten market tool.

Forged readers normalize current market observations into state/<role>/evidence.json.
Unknown or stale observations never become zero balances or purchase permission.
"""
from collections import Counter
import json
import math
from pathlib import Path
import time

from strategy.round3_math import buying_terms, selling_terms, closing_context as round3_closing_context
from strategy.economy import wallet_cash, current_product, storage_forecast, GRADE_FRESH_SECONDS
from strategy.launch import launch_plan, service_priority
from strategy.observations import adapt_saved, supply_horizon, supply_timing
from strategy.bootstrap import unpaid_charges
from strategy.handoff import execution_context
from strategy.sales_first import phase
from strategy.checkout_contract import POLICY_PREFIX

HERE = Path(__file__).resolve().parent


def policy():
    return json.loads((HERE / "policy.json").read_text())


def integer(value, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError("Expected a verified nonnegative integer")
    return value


def seller_terms(product, fees, config=None):
    """Retain R3 grade margins, accounting for verified R4 seller fees."""
    cfg = config or policy()["shop"]
    result = selling_terms(product, cfg)
    bps = integer(fees["seller_bps"])
    fixed = integer(fees["seller_fixed"])
    if bps >= 10000:
        raise ValueError("Seller fee leaves no proceeds")
    for key in ("price_floor", "closing_price_floor"):
        # p - ceil(p*bps/10000) - fixed >= old net floor.
        result[key] = ((result[key] + fixed) * 10000 + 9999 - bps) // (10000 - bps)
    opening = product.get("base_opening_price")
    if type(opening) is int and opening > 0:
        adjustment = cfg["opening"].get("adjust_bps", {}).get(product.get("sku"), 0)
        result["opening_price"] = max(result["price_floor"], (opening * (10000 + adjustment) + 9999) // 10000)
        result["opening_adjust_bps"] = adjustment
    result["qualification"] = "Policy floor, not a quote or a verified warranty certificate"
    return result


def inventory_seller_terms(unit, data, config, now):
    product=current_product(unit,data['rules'],now)
    rule=config.get('clearance',{})
    after=integer(rule.get('after_hours',24),1)
    liquidate=integer(rule.get('liquidate_after_hours',48),after)
    urgent=(rule.get('enabled') is True and unit.get('kind')=='food'
            and 0<unit['expires_at']-now<=integer(rule.get('food_remaining_hours',2),1)*3600)
    slow=(rule.get('enabled') is True and type(unit.get('supplied_at')) in (int,float)
          and now-unit['supplied_at']>=after*3600
          and not any(s.get('sku')==unit['sku'] and s.get('status')=='settled'
                      and 0<=now-s.get('at',0)<=after*3600 for s in data.get('sales',[])))
    terms=seller_terms(product,data['fees'],config)
    if slow or urgent:
        # First remove profit margin, retaining holding costs. Only aged/urgent
        # clearance stops recovering past storage to limit further holding loss.
        recover_storage=not urgent and now-unit['supplied_at']<liquidate*3600
        cost=(integer(product['cost'],1) if recover_storage else
              integer(unit['cost'],1)+integer(unit.get('acquisition_overhead_credits',0)))
        bps=integer(data['fees']['seller_bps']); fixed=integer(data['fees']['seller_fixed'])
        floor=((cost+fixed)*10000+9999-bps)//(10000-bps)
        terms.update(price_floor=floor,closing_price_floor=floor,opening_price=floor,margin_percent=0,
                     clearance={'reason':'expiring_food' if urgent else 'slow_stock',
                                'stage':'holding_cost_recovery' if recover_storage else 'liquidation',
                                'after_hours':after,'liquidate_after_hours':liquidate,
                                'basis':'purchase_fees_and_storage' if recover_storage else 'purchase_and_transaction_fees',
                                'past_storage_recovery':recover_storage})
    from strategy.sale_pricing import reviewed_terms
    return reviewed_terms(unit,data,terms,config,now)


def buyer_terms(budget, product, order, fees, config=None):
    cfg = config or policy()["buyer"]
    result = buying_terms(budget, product=product, order=dict(order, round=4), config=cfg)
    bps = integer(fees["buyer_bps"])
    fixed = integer(fees["buyer_fixed"])  # verified gas/other costs in the SAME unit
    cap = budget * cfg["budget_cap_percent"] // 100
    # integer p + ceil(p*bps/10000) + fixed <= cap
    affordable = max(0, (cap - fixed) * 10000 // (10000 + bps))
    result["price_limit"] = min(result["price_limit"], affordable)
    if result["price_limit"] < 1:
        raise ValueError("No affordable price after fees")
    for key in ("target_price", "completion_price", "max_concession"):
        if key in result:
            result[key] = min(result[key], result["price_limit"])
    result["total_spend_cap"] = cap
    result["is_payment_authorization"] = False
    return result


def closing_terms(product, deal, now):
    """R3 negotiation with a defined first-offer case for automatic start_offer=1.

The preserved R3 function assumes there are at least two offers when closing
starts. One offer cannot prove improvement, but inventory age can justify closing.
"""
    terms, offers = deal["terms"], deal["offers"]
    rules = terms["closing"]
    if (len(offers) != 1 or rules["start_offer"] != 1 or deal.get("final_quote")
            or deal.get("negotiation", {}).get("discount_reason")
            or terms["closing_price_floor"] >= terms["price_floor"]):
        return round3_closing_context(product, deal, now)
    reason = None
    supplied, expiry = product.get("supplied_at"), product.get("expires_at")
    if (product["kind"] == "goods" and type(supplied) in (int, float) and math.isfinite(supplied)
            and 0 <= supplied <= now - rules["goods_age_hours"] * 3600):
        reason = "aged_goods"
    elif (product["kind"] == "food" and type(expiry) in (int, float) and math.isfinite(expiry)
          and 0 < expiry - now <= rules["food_remaining_hours"] * 3600):
        reason = "expiring_food"
    return {"stage": "close", "offer_number": 1, "discount_reason": reason,
            "price_floor": terms["closing_price_floor"] if reason else terms["price_floor"],
            "previous_best_offer": None}


def evidence_diagnostics(root, role, now, *, purpose=None):
    """Explain rejection without passing raw catalogs or inventing missing financial facts."""
    path = Path(root) / 'state' / role / 'evidence.json'
    issues = []
    if not path.exists():
        return ['missing: forge a reader and write state/' + role + '/evidence.json']
    try:
        size = path.stat().st_size
        if size > 500_000:
            issues.append('size: evidence.json exceeds 500000 bytes; keep full catalog/raw responses in observed.json and only compact normalized evidence here')
        if size > 2_000_000:
            return issues
        data = json.loads(path.read_text())
        if not isinstance(data, dict):
            return issues + ['shape: evidence.json must be a flat object']
        if role == 'shop':
            data = adapt_saved(root, data)
            from strategy.validation_batch import status
            data['validation_batch']=status(root,data,now)
        if 'normalized' in data or 'raw' in data:
            issues.append('shape: do not wrap evidence in normalized/raw; round, observed_at, source, money, fees and service belong at the root')
        if data.get('round') != 4:
            issues.append('round: root round must be 4')
        at = data.get('observed_at')
        if type(at) not in (int, float) or not math.isfinite(at) or not 0 <= now - at <= 900:
            issues.append('freshness: refresh observed_at from a successful live observation (at most 900s old)')
        if not isinstance(data.get('source'), str) or not data['source'].startswith('https://'):
            issues.append('source: root source must identify the verified HTTPS source')
        if role == 'shop':
            required = {'money': dict, 'fees': dict, 'rules': dict, 'units': list, 'catalog': dict,
                        'service': dict, 'launch': dict, 'sales': list, 'demand_signals': list}
            missing = [key for key, kind in required.items() if not isinstance(data.get(key), kind)]
            if missing:
                issues.append('fields: missing/wrong-type normalized fields: ' + ', '.join(missing))
            # Empty containers and null balances are not usable observations.
            for section, fields in {
                'money': {'credit_wei': 1, 'balance_wei': 0, 'gas_reserve_wei': 0, 'pending_outgoing_wei': 0},
                'fees': {'seller_bps': 0, 'seller_fixed': 0},
                'rules': {'storage_per_day_bps': 0, 'goods_hold_seconds': 1},
                'launch': {'capital_credits': 0, 'acquired_units': 0, 'spent_credits': 0},
            }.items():
                values = data.get(section)
                for field, minimum in fields.items():
                    value = values.get(field) if isinstance(values, dict) else None
                    if type(value) is not int or value < minimum:
                        issues.append(f'fields: {section}.{field} needs a verified integer >= {minimum}; unknown is not zero')
                    elif section == 'fees' and field.endswith('_bps') and value >= 10000:
                        issues.append(f'fields: {section}.{field} must be below 10000')
            for field in ('storage_due_credits', 'forum_due_credits'):
                if field == 'forum_due_credits' and (data.get('bootstrap') or data.get('purchase_reconciliation')) and data.get(field) is None:
                    continue  # The all-in quote must carry the actual fee; not a zero debt claim.
                if type(data.get(field)) is not int or data[field] < 0:
                    issues.append(f'fields: {field} is missing/invalid; reconcile actual unpaid charges')
            if purpose != 'sale':
                supply = supply_horizon(data, now)
                if type(supply) not in (int, float) or not math.isfinite(supply):
                    issues.append('fields: next_supply_at needs a verified supply schedule timestamp')
                elif supply < now:
                    issues.append('freshness: refresh the supply schedule; next_supply_at is in the past')
            if data.get('errors'):
                issues.append('fields: observation errors remain; repair failed requests before declaring readiness')
            for unit in data.get('units', []):
                if not isinstance(unit, dict) or unit.get('available') is not True: continue
                grade_at = unit.get('grade_observed_at')
                # Sixty seconds is a selling rule: a customer is quoted the grade a unit has now. Buying stock does
                # not depend on the shelf's grade, only on reconciled accounts no older than 300 s. 2026-12-03: a
                # shelf grade 60-80 s old put the buyer back into "refreshing" inside the three-minute supply window.
                limit = GRADE_FRESH_SECONDS if purpose == 'sale' else 300
                if type(grade_at) in (int, float) and math.isfinite(grade_at) and now - grade_at > limit:
                    issues.append('freshness: refresh inventory grade before quoting; grade observation exceeds %ds' % limit)
                    break
            if not issues and purpose == 'sale':
                try:
                    for unit in data['units']:
                        if unit.get('available') is True:
                            inventory_seller_terms(unit,data,policy()['shop'],now)
                except (KeyError,ValueError,TypeError,AttributeError,OverflowError):
                    issues.append('fields: current sale inventory, grade, cost or fee terms are invalid')
            if not issues and purpose != 'sale':
                analysis = inventory_analysis(data, policy()['shop'], now)
                if analysis['status'] == 'unavailable':
                    refresh = analysis.get('code') in ('observations_unavailable','stale_grade',
                                                      'supply_schedule_unverified','supply_schedule_stale')
                    prefix = 'freshness: refresh observations; ' if refresh else 'fields: check normalized observations; '
                    issues.append(prefix + analysis.get('code','invalid_observation') + ': ' +
                                  analysis.get('detail', analysis['reason']))
        return issues
    except (OSError, ValueError, TypeError):
        return issues + ['parse: evidence.json must be valid readable JSON']


def read_evidence(root, role, now):
    path = Path(root) / "state" / role / "evidence.json"
    try:
        if path.stat().st_size > 500_000:
            raise ValueError("Evidence too large")
        data = json.loads(path.read_text())
        at = data.get("observed_at")
        if (data.get("round") != 4 or type(at) not in (int, float)
                or not math.isfinite(at) or not 0 <= now - at <= 900
                or not isinstance(data.get("source"), str) or not data["source"].startswith("https://")):
            raise ValueError("Need fresh Round 4 observations with a source URL")
        if role == 'shop':
            from strategy.validation_batch import status
            data=adapt_saved(root,data)
            data['validation_batch']=status(root,data,now)
            from strategy.reactive import read
            reviews=read(Path(root)/'.local/sale-price-reviews.json',{})
            data['sale_price_reviews']=reviews if isinstance(reviews,dict) else {}
            from stock_agent import prices as decided_prices
            data['market_prices']=decided_prices(root,now)   # prices the stock analyst decided, bounded again where they are used
            from strategy.price_ladder import levels
            data['price_ladder']=levels(root)   # the owner's price level per product; absent in data means the ladder is not applied
        return data
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def unavailable_analysis(code, reason, **details):
    """No new status or buying authority; diagnostic fields contain no raw values."""
    return {'status':'unavailable','code':code,'reason':reason,
            'max_new_stock_cost_credits':0,'max_supply_total_credits':0,
            'max_units_per_run':0,'targets':[],**details}


def inventory_analysis(data, cfg, now):
    """R3 inventory role: code calculates coverage; the strategist only advises.

Normalized input is deliberately distinct from old inventory/receipt schemas.
No guessed demand, Round 3 records, or market writes are used here.
"""
    if data is None:
        return unavailable_analysis('observations_unavailable','No fresh Round 4 evidence; refresh verified observations')
    field = 'money'
    try:
        wallet_available = wallet_cash(data)
        field = 'unpaid_charges'
        due = unpaid_charges(data)
        cash = max(0, wallet_available - due)
        field = 'units/sales'
        units, sales = data["units"], data["sales"]
        if not isinstance(units, list) or not isinstance(sales, list):
            raise ValueError("Incomplete inventory")
        held = Counter()
        owned = Counter()
        kinds = {}
        field = 'units.kind/sku/grade/cost'
        for unit in units:
            if unit["kind"] not in ("food", "goods") or not isinstance(unit["sku"], str):
                raise ValueError("Unknown inventory kind/SKU")
            kinds[unit["sku"]] = unit["kind"]
            owned[unit["sku"]] += 1
            if unit["available"] is True:
                at = unit.get('grade_observed_at')
                if type(at) in (int,float) and math.isfinite(at) and not 0 <= now-at <= GRADE_FRESH_SECONDS:
                    return unavailable_analysis('stale_grade','Refresh the current inventory grade before quoting',
                                                field='units.grade_observed_at')
                current_product(unit, data["rules"], now)
                held[unit["sku"]] += 1
        field = 'sales'
        recent, profitable = Counter(), Counter()
        receipts = set()
        for sale in sales:
            if (sale.get("status") == "settled" and isinstance(sale.get("receipt_id"), str)
                    and sale["receipt_id"] not in receipts and type(sale.get("at")) in (int, float)
                    and 0 <= now - sale["at"] <= 3600):
                receipts.add(sale["receipt_id"])
                recent[sale["sku"]] += integer(sale.get("units", 1), 1)
                if type(sale.get("net_profit")) is int and sale["net_profit"] > 0:
                    profitable[sale["sku"]] += integer(sale.get("units", 1), 1)
        field = 'supply_schedule'
        opens = supply_horizon(data, now)
        if type(opens) not in (int, float) or not math.isfinite(opens):
            return unavailable_analysis('supply_schedule_unverified','No verified supply schedule; refresh observations')
        if opens < now:
            # An old timestamp proves a stale schedule, not that the live market is closed.
            return unavailable_analysis('supply_schedule_stale','Saved supply schedule is past; refresh the market window')
        cover = opens - now + 1200  # R3 stock_analysis coverage rule
        field = 'rules/restock/launch'
        restock = cfg["restock"]
        stage = phase(data, cfg, now)
        forecast = storage_forecast(units, data["rules"], cover)
        reserve = (cash * restock["cash_reserve_percent"] + 99) // 100
        targets = []
        field = 'restock/targets'
        for sku in sorted(set(held) | set(recent))[:64]:
            kind = kinds.get(sku, data.get("catalog", {}).get(sku, {}).get("kind"))
            if kind not in ("food", "goods"):
                continue
            cap = restock["max_food_units_per_sku"] if kind == "food" else restock["max_units_per_sku"]
            target = min(cap, math.ceil(profitable[sku] * cover / 3600) + int(profitable[sku] > 0))
            if stage:
                target = min(1, target) if stage['settlement_verified'] else 0
            targets.append({"sku": sku, "available": held[sku], "confirmed_sales_last_hour": recent[sku],
                            "profitable_sales_last_hour": profitable[sku],
                            "target": target, "needed": max(0, target - owned[sku]), 'basis': 'profitable_settlements'})
        stock_budget = max(0, cash - reserve - forecast)
        total_budget = max(0, wallet_available - reserve - forecast)
        if stage:
            total_budget = min(total_budget, stage['remaining_spend_credits'])
            stock_budget = min(stock_budget, max(0, total_budget - due))
        field = 'launch/demand/catalog'
        launch = launch_plan(data, cfg, now, stock_budget, total_budget, owned)
        if data.get('validation_batch',{}).get('enabled'):
            targets=launch['targets']  # Finite acquisition replaces automatic replenishment.
        else:
            targets.extend(t for t in launch['targets'] if t['sku'] not in profitable)
        if not any(t['needed'] > 0 and t['basis'] == 'profitable_settlements' for t in targets):
            stock_budget = min(stock_budget, launch['max_new_stock_cost_credits'])
            total_budget = min(total_budget, launch['max_supply_total_credits'])
            if not any(t['needed'] > 0 for t in targets):
                stock_budget = total_budget = 0
        field = 'service/restock'
        workflow = service_priority(data, now)
        if not workflow['restock_allowed']:
            for row in targets:
                row['needed'] = 0
            stock_budget = total_budget = 0
            launch.update(max_new_stock_cost_credits=0, max_supply_total_credits=0)
            for row in launch['targets']:
                row['needed'] = 0
        priority = restock.get("priority_skus", [])
        targets.sort(key=lambda row: (-row.get('repeat_requests',0), -bool(row.get('customer_requests', 0)), -row.get('food_priority', 0), priority.index(row["sku"]) if row["sku"] in priority else len(priority), row["sku"]))
        return {"status": "advisory", "targets": targets, "priority_skus": priority, "held_units": len(units),
                "wallet_available_credits": wallet_available, "unpaid_charges_credits": due,
                "forum_charges_require_quote": data.get('forum_due_credits') is None,
                "cash_reserve": reserve, "storage_forecast_credits": forecast,
                "max_new_stock_cost_credits": stock_budget,
                "max_supply_total_credits": total_budget,
                "initial_stock": launch, "workflow": workflow, "sales_first": stage,
                "max_units_per_run": min(restock["max_units_per_run"], max(0, restock["max_stock_units"] - len(units)),
                                         sum(row['needed'] for row in targets)),
                "qualification": "Forecast only. Profitability, refunds, demand diversity, depth, budget and supply gates still apply."}
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError) as error:
        # Do not echo exception values: malformed source data can contain credentials.
        return unavailable_analysis('invalid_observation','Incomplete/invalid normalized inventory observations',
                                    field=field, detail=type(error).__name__+': invalid or missing '+field)


def role_context(root, role, now=None):
    now = time.time() if now is None else now
    cfg = policy()
    data = read_evidence(root, "buyer" if role == "buyer" else "shop", now)
    state = None
    from strategy.buy_plan import enabled as four_roles
    if role != "buyer" and not four_roles(root):
        from strategy.control import PolicyController
        cfg, state = PolicyController(root, cfg).effective(data, now)
    result = {"round": 4, "objective": "credits", "policy": cfg["buyer" if role == "buyer" else "shop"]}
    if state is not None:
        result["operations_policy"] = state
    if role != "buyer":
        result['workflow'] = service_priority(data, now)
        result["inventory_analysis"] = inventory_analysis(data, cfg["shop"], now)
        from strategy.demand import quote_candidates
        result['quote_candidates'] = quote_candidates(data, now, cfg['shop'])
        result['purchase_handoff'] = execution_context(data, now)
        if data and data.get('market_clock'):
            result['supply_timing'] = supply_timing(data, now)
    result["calculated_terms"] = []
    if role != 'buyer':
        result['reservations'] = (data or {}).get('reservations', [])
        from reservation_watch import lifecycle
        result['reservation_lifecycle'] = lifecycle(root,data,now)
    if data:
        try:
            if role == "buyer":
                budget = min(integer(data["budget"]), wallet_cash(data))
                result["calculated_terms"] = buyer_terms(budget, data["product"], data["order"], data["fees"], cfg["buyer"])
            else:
                result["calculated_terms"] = [{"unit_id": u["id"], "sku": u['sku'], **inventory_seller_terms(u,data,cfg['shop'],now)}
                                              for u in data["units"][:64] if u.get("available") is True]
        except (KeyError, ValueError, TypeError, AttributeError):
            result["calculated_terms"] = {"status": "unavailable", "reason": "Verified cost, grade, fees and order required"}
    result["disabled_until_revalidated"] = cfg["disabled_until_revalidated"]
    if role != 'buyer':
        from strategy.buy_plan import constrain
        result = constrain(root,result,data,now)
    return json.dumps(result, ensure_ascii=False)


def checkout_policy_problem(args, context):
    """Enforce verified current terms before granting a checkout signer capability."""
    try:
        terms = context['calculated_terms']
        if not isinstance(terms, list): raise ValueError('Refresh verified inventory, costs and fees')
        term = next((r for r in terms if r['unit_id'] == args.get('unit_id')), None)
        if not term: raise ValueError('No fresh available unit with verified costs')
        if args.get('sku') not in (None, '', term['sku']): raise ValueError('SKU differs from owned unit')
        if integer(args.get('price'), 1) < integer(term['price_floor'], 1):
            raise ValueError('Price is below the verified fee-adjusted floor')
        grade = args.get('claim') or term['observed_grade']
        if grade not in ('A', 'B', 'C') or 'ABC'.index(grade) < 'ABC'.index(term['observed_grade']):
            raise ValueError('Claim exceeds observed grade')
        if integer(args.get('warranty_hours', 0)) > integer(term['warranty_hours']):
            raise ValueError('Warranty exceeds current policy')
        return None
    except (KeyError, ValueError, TypeError, AttributeError) as error:
        return POLICY_PREFIX + str(error)


def purchase_policy_problem(args, context):
    """Check the requested lot before launching a generated purchase process.

    The tool must still verify its actual quoted goods/total and transfer fields;
    this entry gate is not a substitute for quote validation.
    """
    try:
        handoff = context.get('purchase_handoff')
        quote = handoff.get('quote') if isinstance(handoff, dict) else None
        if quote:
            from strategy.purchase_quality import check
            report = check(handoff, handoff.get('checked_at', time.time()))
            if report['status'] != 'accepted':
                raise ValueError(report['reason'])
            units=(quote.get('response') or {}).get('units')
            if (not isinstance(units,list) or not units or len(units)!=quote.get('qty')
                    or any(not isinstance(u,dict) or u.get('grade') not in ('A','B','C') for u in units)):
                raise ValueError('Never buy null, missing or unknown unit.grade; require explicit A/B/C on EVERY quoted unit')
        if 'supply_timing' in context and context['supply_timing'].get('open') is not True and not quote:
            raise ValueError('Market supply window is not open; refresh or wait using supply_timing')
        if handoff is not None:
            if not quote or quote['remaining_seconds'] <= 0:
                raise ValueError('Obtain and evaluate one valid saved supply quote before purchase')
            if (args.get('sku'), args.get('qty')) != (quote['sku'], quote['qty']):
                raise ValueError('Requested lot differs from saved quote')
            if quote.get('evaluation_quote') != quote['response']['quote']:
                raise ValueError('Evaluate this exact saved quote before purchase')
        profit=context.get('purchase_profit_check',{})
        if quote and profit.get('quote')==quote['response']['quote'] and profit.get('status')=='rejected':
            from strategy.buy_plan import PROFIT_REJECTION
            raise ValueError(PROFIT_REJECTION)
        analysis = context['inventory_analysis']
        if analysis['status'] != 'advisory' or context['workflow']['restock_allowed'] is not True:
            raise ValueError('No reconciled inventory analysis')
        integer(analysis['max_new_stock_cost_credits'], 1)
        integer(analysis['max_supply_total_credits'], 1)
        if quote:
            actual = quote['response']
            if (integer(actual['goods']) > analysis['max_new_stock_cost_credits']
                    or integer(actual['total'], 1) > analysis['max_supply_total_credits']):
                raise ValueError('Actual saved quote exceeds current stock/all-in budget')
        qty = integer(args['qty'], 1)
        if qty > integer(analysis['max_units_per_run']):
            raise ValueError('Lot exceeds run quantity limit')
        target = next((r for r in analysis['targets'] if r['sku'] == args['sku']), None)
        if target is None or qty > integer(target['needed']):
            raise ValueError('SKU/quantity has no supported demand target')
        if not isinstance(args.get('request_id'), str) or not args['request_id'].strip():
            raise ValueError('Durable request_id is required')
        return None
    except (KeyError, ValueError, TypeError, AttributeError) as error:
        return 'Purchase blocked by local policy: ' + str(error)
