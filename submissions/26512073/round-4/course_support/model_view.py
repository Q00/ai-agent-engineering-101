"""Small model observations; complete execution evidence stays in react.jsonl."""
import copy
import re
import unicodedata


def product_terms(text):
    text = unicodedata.normalize('NFKC', text).casefold()
    text = re.sub(r'^\s*(?:do you (?:have|sell)|i(?: am|\x27m) looking for)\s+(?:(?:a|an|the)\s+)?', '', text)
    text = re.sub(r'\s*(?:있나요|있어요)\??\s*$', '', text)
    text = re.sub(r'키친\s*아트|\bkitchen\s*art\b', ' kitchenart ', text)
    text = re.sub(r'(?:전기\s*)?주전자|전기\s*포트|\b(?:electric\s+)?kettles?\b', ' kettle ', text)
    text = re.sub(r'(\d+(?:\.\d+)?)\s*(?:lit(?:er|re)s?|리터|l)(?![a-z])', r' \1l ', text)
    return re.findall(r'\d+(?:\.\d+)?l\b|[^\W_]+', text)


def inventory_matches(query, name):
    wanted = product_terms(query)
    listed = product_terms(name)
    if not wanted:
        return False
    # Preserve ordinary substring searches, but never match 1.8 L inside 11.8 L.
    if not any(char.isdigit() for char in query) and query.casefold() in name.casefold():
        return True
    return all(term in listed for term in wanted)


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
                units = exact or [u for u in units if inventory_matches(query, str(u.get('name') or ''))]
            data['matched_unit_count'] = len(units)
            data['units'] = [{k: u.get(k) for k in ('unit', 'sku', 'name', 'kind', 'cost', 'list_price', 'grade', 'expires_at')}
                             | {'certificate_present': bool(u.get('cert'))} for u in units[:12]]
            data['units_truncated'] = len(units) > 12
            data['detail_hint'] = 'Search by the customer’s product name, brand and size. If no match, try the local product name or a shorter search and check specifications before reporting stock. Ask about a distinguishing feature if needed. Certificates are retrieved by checkout.'
    return view
