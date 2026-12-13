"""Official market units and the shop's transactional inventory snapshot."""
import math
import os
import time

import httpx
import psycopg
from psycopg.rows import dict_row
import market_kit as market

from negotiation import MAX_PRICE, floor_total, identifier, integer


def unit_terms(unit, sku, now):
    if (not isinstance(unit, dict) or unit.get("sku") != sku or not identifier(unit.get("unit"))
            or unit.get("grade") not in ("A", "B", "C") or "expires_at" not in unit
            or not integer(unit.get("cost"), 1, MAX_PRICE) or opening_price(unit) > MAX_PRICE):
        return False
    expiry = unit["expires_at"]
    return expiry is None or (type(expiry) in (int, float) and expiry >= now + 1)


def opening_price(unit):
    cost = unit["cost"]
    floor = floor_total(cost, "agent")
    steps = max(0, (floor * 10_000 - cost * 12_000) // (cost * 50) + 1)
    return (cost * (12_000 + steps * 50) + 9_999) // 10_000


def market_rows(ctx, seller):
    token = ctx["tokens"].get("shop")
    if not token:
        raise ValueError("shop registration pending")
    response = httpx.get(ctx["market"].rstrip("/") + "/api/inventory",
                         headers={"Authorization": "Bearer " + token}, timeout=4)
    response.raise_for_status()
    stock = response.json()
    if (not isinstance(stock, dict) or stock.get("round") != 4 or not seller or
            market.maroo.normalize_address(stock.get("wallet")) != market.maroo.normalize_address(seller)
            or not isinstance(stock.get("units"), list)):
        raise ValueError("unexpected inventory identity")
    units = {}
    for u in stock["units"]:
        if (not isinstance(u, dict) or not identifier(u.get("sku")) or not identifier(u.get("unit"))
                or u["unit"] in units or u.get("grade") not in ("A", "B", "C", "expired")
                or not integer(u.get("cost"), 1, MAX_PRICE) or opening_price(u) > MAX_PRICE
                or "expires_at" not in u or (u["expires_at"] is not None and
                    (type(u["expires_at"]) not in (float, int) or not math.isfinite(u["expires_at"])))):
            raise ValueError("incomplete market inventory")
        units[u["unit"]] = u
    return units


def inventory_units(ctx, sku, seller):
    now = time.time()
    return {key: u for key, u in market_rows(ctx, seller).items()
            if (sku is None or sku == u["sku"]) and unit_terms(u, u["sku"], now)}


def scope(ctx):
    seller = ctx["addresses"]["shop"].lower()
    if not seller or seller != os.environ["R4_SELLER_ADDRESS"].lower():
        raise ValueError("unexpected inventory seller")
    return os.environ["R4_MARKET_ID"], int(os.environ["R4_CHAIN_ID"]), seller


def sync_inventory(ctx):
    identity = scope(ctx)
    with psycopg.connect(os.environ["R4_PG_DSN"], connect_timeout=3) as db:
        # Serialize the fetch as well as its commit. A slow older response must never win.
        db.execute("SET LOCAL lock_timeout = '5s'")
        db.execute("SELECT pg_advisory_xact_lock(26512075, 4)")
        previous = db.execute("SELECT market,chain,seller FROM public.market_inventory_sync WHERE id").fetchone()
        if previous and previous != identity:
            raise ValueError("inventory database belongs to another shop")
        units = market_rows(ctx, identity[2])
        checked = db.execute("SELECT clock_timestamp()").fetchone()[0]
        # Take the same SKU locks as reservation and issuance BEFORE reading allocations.
        # Keep inventory rows for historical grant foreign keys, including disappeared SKUs.
        minima = {}
        for u in units.values():
            sku = u["sku"]
            minima[sku] = min(minima.get(sku, u["cost"]), u["cost"])
        with db.cursor() as cur:
            cur.executemany("""INSERT INTO public.inventory(sku,unit_cost,stock,ask_unit_price)
                VALUES (%s,%s,0,%s) ON CONFLICT DO NOTHING""",
                [(sku, cost, opening_price({"cost":cost})) for sku,cost in sorted(minima.items())])
            db.execute("SELECT sku FROM public.inventory ORDER BY sku FOR UPDATE").fetchall()
            db.execute("DELETE FROM public.market_inventory_units")
            cur.executemany("""INSERT INTO public.market_inventory_units(unit,sku,name,grade,cost,expires_at,ask,category)
                            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                            [(u["unit"],u["sku"],u.get("name") or u["sku"],u["grade"],u["cost"],
                              u["expires_at"],opening_price(u),u.get("category")) for u in units.values()])
        db.execute("""WITH owned AS (
            SELECT sku,count(*) AS total,min(cost) AS cost,min(ask) AS ask FROM public.market_inventory_units GROUP BY sku
        ), available AS (
            SELECT sku,count(*) AS qty,min(cost) AS cost,min(ask) AS ask FROM public.available_market_units GROUP BY sku
        ), counts AS (
            SELECT i.sku,coalesce(o.total,0) AS total,coalesce(a.qty,0) AS qty,
                   coalesce(a.cost,o.cost,i.unit_cost) AS cost,coalesce(a.ask,o.ask,i.ask_unit_price) AS ask
            FROM public.inventory i LEFT JOIN owned o USING (sku) LEFT JOIN available a USING (sku)
        ) UPDATE public.inventory i SET market_stock=c.total,stock=c.qty,unit_cost=c.cost,ask_unit_price=c.ask
          FROM counts c WHERE i.sku=c.sku AND (i.market_stock,i.stock,i.unit_cost,i.ask_unit_price)
                      IS DISTINCT FROM (c.total,c.qty,c.cost,c.ask)""")
        db.execute("""INSERT INTO public.market_inventory_sync VALUES (true,%s,%s,%s,%s)
                      ON CONFLICT (id) DO UPDATE SET checked_at=excluded.checked_at""", (*identity,checked))


def read_snapshot(ctx):
    # A single statement reads the timestamp, physical stock and current allocations consistently.
    with psycopg.connect(os.environ["R4_PG_DSN"], connect_timeout=3, row_factory=dict_row) as db:
        rows = db.execute("""SELECT s.checked_at,u.unit,u.sku,u.name,u.category,u.grade,u.ask,u.expires_at,(a.unit IS NOT NULL) AS available
            FROM public.market_inventory_sync s LEFT JOIN public.market_inventory_units u ON true
            LEFT JOIN public.available_market_units a ON a.unit=u.unit
            WHERE s.id AND (s.market,s.chain,s.seller)=(%s,%s,%s) ORDER BY u.sku,u.unit""",scope(ctx)).fetchall()
    if not rows:
        return None, {}
    return rows[0]["checked_at"], {r["unit"]: r for r in rows if r["unit"] is not None}

def release_stock(conn, sku, quantity):
    # The unit may have expired or left market inventory while its grant was outstanding.
    conn.execute("SELECT sku FROM public.inventory WHERE sku=%s FOR UPDATE", (sku,))
    conn.execute("""UPDATE public.inventory SET stock=CASE WHEN market_stock IS NULL THEN stock+%s
                    ELSE (SELECT count(*) FROM public.available_market_units WHERE sku=%s) END
                    WHERE sku=%s""", (quantity, sku, sku))


def inquiry_snapshot(ctx):
    live = True
    try:
        sync_inventory(ctx)
    except (httpx.HTTPError, psycopg.Error, ValueError, KeyError, OSError):
        live = False
    try:
        checked, units = read_snapshot(ctx)
    except (psycopg.Error, ValueError, KeyError, OSError):
        checked, units = None, {}
    return live, checked, units


def recent_settlements(ctx):
    try:
        market_id, chain, _ = scope(ctx)
        with psycopg.connect(os.environ["R4_PG_DSN"], connect_timeout=3) as db:
            return db.execute("""SELECT count(*) OVER (), sku, amount
                FROM public.confirmed_market_settlements WHERE market=%s AND chain=%s
                ORDER BY ledger_seq DESC LIMIT 3""", (market_id, chain)).fetchall()
    except (psycopg.Error, ValueError, KeyError, OSError):
        return None
