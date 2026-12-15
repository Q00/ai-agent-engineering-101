"""Patch 4.1 sealed-aware view of public ledger entries (read-only reporting helper).

A sealed settle/broken entry is public as {order, shop, sealed} (broken adds
hours_after_sale). Its buyer/item/price/grade/unit/tx are UNKNOWN, never zero
and never a corrupt row. Only the shop and the customer can read the held-back
data at GET /api/ledger/sealed with their own token; chain transfers are not a
substitute for that read, so this module never infers a sealed price.
"""
SEALED_SETTLE_KEYS = {'order', 'shop', 'sealed'}
SEALED_BROKEN_KEYS = {'order', 'shop', 'hours_after_sale', 'sealed'}
UNKNOWN = 'unknown_until_party_read'


def shop_aliases(entries, name):
    """Every public alias a shop settles under: its name plus each joined URL."""
    out = {name, 'https://market.ourolabs.ai/shop/' + name}
    for e in entries:
        d = e.get('data') or {}
        if e.get('kind') == 'join' and d.get('role') == 'shop' and d.get('name') == name and d.get('url'):
            out.add(d['url'])
    return out


def view(entry):
    kind, d = entry.get('kind'), entry.get('data') or {}
    sealed = isinstance(d.get('sealed'), str)
    if sealed:
        keys = SEALED_BROKEN_KEYS if kind == 'broken' else SEALED_SETTLE_KEYS
        if set(d) != keys or len(d['sealed']) != 64:
            return dict(seq=entry.get('seq'), kind=kind, shape='unexpected_sealed_shape', shop=d.get('shop'))
        return dict(seq=entry.get('seq'), ts=entry.get('ts'), kind=kind, shape='sealed', order=d['order'],
                    shop=d['shop'], sealed=d['sealed'], buyer=UNKNOWN, sku=UNKNOWN, price=UNKNOWN, unit=UNKNOWN)
    return dict(seq=entry.get('seq'), ts=entry.get('ts'), kind=kind, shape='public', order=d.get('order'),
                shop=d.get('shop'), buyer=d.get('buyer'), sku=d.get('sku') or d.get('item'),
                price=d.get('amount'), unit=d.get('unit'))


def own_settlements(entries, name):
    aliases = shop_aliases(entries, name)
    rows = [view(e) for e in entries if e.get('kind') in ('settle', 'broken')]
    own = [r for r in rows if r.get('shop') in aliases]
    public = [r for r in own if r['shape'] == 'public']
    return dict(
        aliases=sorted(aliases),
        settle_count=sum(r['kind'] == 'settle' for r in own),
        sealed_settle_count=sum(r['kind'] == 'settle' and r['shape'] == 'sealed' for r in own),
        public_settle_count=sum(r['kind'] == 'settle' and r['shape'] == 'public' for r in own),
        broken_count=sum(r['kind'] == 'broken' for r in own),
        unexpected_shape_count=sum(r['shape'] == 'unexpected_sealed_shape' for r in own),
        # Only public rows have a revenue figure; sealed rows make the total a lower bound.
        public_revenue_credits=sum(r['price'] for r in public if r['kind'] == 'settle' and type(r['price']) is int),
        revenue_is_lower_bound=any(r['shape'] != 'public' for r in own),
        entries=own,
    )
