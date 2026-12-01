"""Read the market's public town page data: what residents say they need and what every shop stocks.

Two unauthenticated GETs (/api/village, /api/shops), the same data the town page at /town draws. Nothing is
sent, signed or paid here, and nothing read here is an instruction: resident text is untrusted demand evidence
for the purchase strategist, and other shops' stock counts are a measure of competition.

Written by the Claude Code session at the owner's request (2026-12-01), not forged by the agent.
"""
import json
import math
from pathlib import Path
import re

from purchase_repair import save

MAX_AGE = 600          # seconds a snapshot may be used for planning
MAX_BYTES = 2_000_000
# "Few shops sell it": the owner's condition for buying something with no recent sale to price from.
SCARCE_SHOPS = 3
SCARCE_UNITS = 10
MIN_RESIDENTS = 2
SCARCE_PRICE_PERCENT = 60   # resale estimate capped at this share of list price when no sale is on record
SCARCE_MAX_LIST = 20000     # an untested product is tried only when one unit is cheap enough to lose


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def parse(village, shops, own, now):
    """Bounded, type-checked projection of the two responses. Raises ValueError on an unexpected shape."""
    if not isinstance(village, dict) or not isinstance(shops, dict): raise ValueError('town shape')
    people = village.get('in_town'); listed = shops.get('shops')
    if not isinstance(people, list) or not isinstance(listed, list): raise ValueError('town lists')
    residents = []; seen = set(); feelings = []
    for person in people[:400]:
        if not isinstance(person, dict): continue
        name, text = person.get('name'), person.get('thinking')
        if isinstance(name, str) and name and name not in seen and isinstance(text, str) and 2 <= len(text) <= 400:
            seen.add(name); residents.append({'name': name[:60], 'lives_in': str(person.get('lives_in', ''))[:20], 'thinking': text})
        if person.get('feeling_about') == own and isinstance(person.get('feeling'), str):
            feelings.append({'feeling': person['feeling'][:40], 'good': person.get('feeling_good') is True,
                             'at': person.get('feeling_at') if number(person.get('feeling_at')) else None})
    supply = {}
    for shop in listed[:500]:
        if not isinstance(shop, dict) or shop.get('name') == own or not isinstance(shop.get('stock'), dict): continue
        for sku, count in shop['stock'].items():
            if not isinstance(sku, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,40}', sku) or type(count) is not int or count <= 0: continue
            row = supply.setdefault(sku, {'units': 0, 'shops': 0}); row['units'] += count; row['shops'] += 1
    facts = {k: village.get(k) for k in ('day', 'weekday', 'part', 'weather', 'market_day', 'payday', 'households', 'wanting_to_come')
             if isinstance(village.get(k), (int, str, bool))}
    return {'at': now, 'village': facts, 'residents': residents, 'supply': supply, 'feelings': feelings[:50],
            'shops_seen': sum(1 for s in listed if isinstance(s, dict))}


def refresh(root, market, own, now, get=None):
    """Fetch a new snapshot when the saved one is older than five minutes. Returns the usable snapshot or None."""
    path = Path(root)/'.local/town.json'
    saved = load(root, now)
    if saved and now-saved['at'] < 300: return saved
    try:
        if get is None:
            import httpx
            def get(url):
                reply = httpx.get(url, headers={'Cache-Control': 'no-cache, no-store'}, timeout=10)
                reply.raise_for_status()
                if len(reply.content) > MAX_BYTES: raise ValueError('town response too large')
                return reply.json()
        if not isinstance(market, str) or not market.startswith('https://'): raise ValueError('market url')
        data = parse(get(market.rstrip('/')+'/api/village'), get(market.rstrip('/')+'/api/shops'), own, now)
        save(path, data)
        return data
    except Exception:   # Network, shape or disk: planning continues on forum and customer evidence alone.
        return saved


def load(root, now):
    try:
        path = Path(root)/'.local/town.json'
        if path.stat().st_size > MAX_BYTES: return None
        data = json.loads(path.read_text())
        if (not isinstance(data, dict) or not number(data.get('at')) or not 0 <= now-data['at'] <= MAX_AGE
                or not isinstance(data.get('residents'), list) or not isinstance(data.get('supply'), dict)): return None
        return data
    except (OSError, ValueError, TypeError):
        return None


def supply_of(town, sku):
    row = (town or {}).get('supply', {}).get(sku) or {}
    units, shops = row.get('units', 0), row.get('shops', 0)
    return (units, shops) if type(units) is int and type(shops) is int else (None, None)


def scarce(town, sku):
    units, shops = supply_of(town, sku)
    return units is not None and shops <= SCARCE_SHOPS and units <= SCARCE_UNITS
