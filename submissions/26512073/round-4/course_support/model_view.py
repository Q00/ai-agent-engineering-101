"""Small model observations; complete execution evidence stays in react.jsonl."""
import copy


def observation(name, args, output):
    if not isinstance(output, dict):
        return output
    view = copy.deepcopy(output)
    budget = view.get('initial_stock_budget')
    if isinstance(budget, dict) and isinstance(budget.get('purchases'), list):
        budget['purchase_count'] = len(budget.pop('purchases'))
    if name == 'initial_stock' and isinstance(view.get('purchases'), list):
        view['purchase_count'] = len(view.pop('purchases'))
    result = view.get('result')
    if not isinstance(result, dict):
        return view
    data = result.get('data')
    if name == 'wholesale_quote' and args.get('purpose') == 'initial_stock' and isinstance(data, dict) and data.get('quote'):
        view['quote_ref'] = data['quote']
        view['next_action'] = 'Inspect this invoice, then wholesale_buy {purpose:initial_stock,quote_ref:<this reference>,max_total:<your cap>}. Never copy or edit the signed payment terms.'
    if name == 'market_snapshot' and args.get('kind', 'inventory') == 'inventory' and isinstance(data, dict):
        units = data.get('units')
        if isinstance(units, list):
            query = str(args.get('match') or '').strip().casefold()
            if query:
                exact = [u for u in units if str(u.get('sku', '')).casefold() == query or str(u.get('unit', '')).casefold() == query]
                units = exact or [u for u in units if query in str(u.get('name', '')).casefold()]
            data['matched_unit_count'] = len(units)
            data['units'] = [{k: u.get(k) for k in ('unit', 'sku', 'name', 'kind', 'cost', 'list_price', 'grade', 'expires_at')}
                             | {'certificate_present': bool(u.get('cert'))} for u in units[:12]]
            data['units_truncated'] = len(units) > 12
            data['detail_hint'] = 'For a customer, use market_snapshot {kind:inventory,match:<exact SKU, unit or product name>}. Certificates stay in the full log and are retrieved by checkout; certificate_present is not independent verification.'
    return view
