"""Recover unissued reservations and consume direct checkouts from the official market ledger."""
import asyncio
from contextlib import asynccontextmanager
import hashlib
import logging
import os

import httpx
import psycopg

from psycopg.rows import dict_row

from checkout_service import market
from market_inventory import release_stock, sync_inventory


def expire_reservations(conn):
    with conn.transaction():
        conn.execute("""DELETE FROM public.checkout_request_nonce
                        WHERE expires_at <= extract(epoch FROM clock_timestamp()) * 1000""")
        # A receipt alone holds nothing. A delivered JWT can still settle at the market,
        # so expiration closes local use but never recycles that unit.
        conn.execute("""UPDATE negotiation_grant g SET forum_stage=CASE
                WHEN customer_receipt IS NULL THEN 'offer_inactive'
                WHEN fingerprint IS NULL THEN 'receipt_expired' ELSE 'jwt_expired' END,
                forum_stage_at=clock_timestamp()
            WHERE buyer LIKE 'talk:%' AND revoked_at IS NULL
              AND expires_at <= extract(epoch FROM clock_timestamp())
              AND forum_stage NOT IN ('receipt_expired','jwt_expired','offer_inactive','settled')
              AND NOT EXISTS (SELECT 1 FROM negotiation_checkout c WHERE c.trade_id=g.trade_id
                              AND c.acp_session->>'status' IN ('settling','completed'))""")
        trades = conn.execute("""SELECT g.trade_id FROM public.negotiation_grant g
            WHERE g.revoked_at IS NULL AND g.fingerprint IS NOT NULL
              AND g.expires_at <= extract(epoch FROM clock_timestamp())
              AND NOT EXISTS (SELECT 1 FROM public.negotiation_checkout c WHERE c.trade_id=g.trade_id)
            ORDER BY g.expires_at,g.trade_id LIMIT 200 FOR UPDATE OF g SKIP LOCKED""").fetchall()
        # Recheck issuance in a fresh READ COMMITTED snapshot after locking the grants.
        restored = conn.execute("""UPDATE public.negotiation_grant g SET revoked_at=clock_timestamp(),fingerprint=NULL
            WHERE trade_id=ANY(%s) AND NOT EXISTS (SELECT 1 FROM public.negotiation_checkout c
                                                   WHERE c.trade_id=g.trade_id) RETURNING sku,quantity""",
                                ([row[0] for row in trades],)).fetchall()
        for sku, quantity in sorted(restored):
            release_stock(conn, sku, quantity)
        return len(restored)


def recover_confirmed_sessions(conn, scope):
    # A ledger entry proves settlement, but cannot replace a signed mandate receipt.
    return conn.execute("""UPDATE public.negotiation_checkout c
        SET acp_session=c.acp_session || jsonb_build_object(
            'status','settled_receipt_pending','ledger_seq',s.ledger_seq,
            'order',jsonb_build_object('id',s.order_id,'status','confirmed'))
        FROM public.confirmed_market_settlements s
        WHERE c.trade_id=s.trade_id AND c.route='receipt' AND (s.market,s.chain)=(%s,%s)
          AND c.acp_session->>'status'='settling'
          AND c.acp_session->>'settlement_order'=s.order_id""", scope[:2]).rowcount


def reconcile_page(conn, base, scope):
    with conn.transaction():
        conn.execute("""INSERT INTO public.checkout_ledger_cursor(market,chain,seller)
                        VALUES (%s,%s,%s) ON CONFLICT DO NOTHING""", scope)
        cursor = conn.execute("""SELECT LEAST(seq, settlement_delivery_seq) FROM public.checkout_ledger_cursor
            WHERE (market,chain,seller)=(%s,%s,%s) FOR UPDATE""", scope).fetchone()[0]
        response = httpx.get(base.rstrip("/") + "/api/ledger", params={"after": cursor}, timeout=3)
        response.raise_for_status()
        rows = response.json()
        if not isinstance(rows, list):
            raise ValueError("invalid market ledger page")
        for row in rows:
            if (not isinstance(row, dict) or type(row.get("seq")) is not int or row["seq"] != cursor + 1
                    or not isinstance(row.get("data"), dict) or not isinstance(row.get("kind"), str)):
                raise ValueError("incomplete market ledger page")
            cursor = row["seq"]
            data = row["data"]
            if row["kind"] != "settle" or not isinstance(data.get("unit"), str):
                continue
            if not isinstance(data.get("order"), str) or not data["order"].strip():
                continue
            saved = conn.execute("""SELECT c.trade_id, CASE c.route WHEN 'jwt' THEN c.artifact->>'checkout_jwt'
                    ELSE c.acp_session->>'checkout_jwt' END, g.sku, g.unit_price, g.quantity, c.route,
                    c.acp_session->>'settlement_order'
                FROM public.negotiation_checkout c JOIN public.negotiation_grant g USING (trade_id)
                WHERE c.inventory_unit=%s AND g.inventory_unit=c.inventory_unit
                  AND NOT EXISTS (SELECT 1 FROM public.confirmed_market_settlements s WHERE s.trade_id=c.trade_id)
                  AND (c.direct_settled_seq IS NULL OR
                       (c.direct_settled_seq=%s AND c.direct_settled_order=%s))""",
                                 (data["unit"], cursor, data["order"])).fetchone()
            if not saved:
                continue
            trade, token, sku, price, quantity, route, expected_order = saved
            if not isinstance(token, str):
                continue
            digest = market.b64url(hashlib.sha256(token.encode()).digest())
            # Historical settlements must still match after JWT expiry or local cancellation.
            payload = market.jwt_payload(token, scope[2])
            if (not isinstance(payload, dict) or digest != data.get("checkout_hash")
                    or not isinstance(payload.get("shop_url"), str) or payload["shop_url"].rstrip("/") != data.get("shop")
                    or type(data.get("amount")) is not int or not (payload.get("price") == data["amount"] == price)
                    or not (payload.get("item") == data.get("item") == sku) or data.get("sku", sku) != sku
                    or payload.get("unit") != data["unit"] or quantity != 1):
                continue
            shop_fee, buyer_fee = data.get("shop_fee", 0), data.get("buyer_fee", 0)
            if (("shop_fee" in data) != ("buyer_fee" in data) or ("tx_hash" in data and "shop_fee" not in data)
                    or type(shop_fee) is not int or not 0 <= shop_fee <= price
                    or type(buyer_fee) is not int or not 0 <= buyer_fee <= 2**53 - 1 - price):
                raise ValueError("incomplete market fee evidence")
            if expected_order and expected_order != data["order"]:
                conn.execute("""INSERT INTO public.settlement_conflicts
                    (market,chain,ledger_seq,trade_id,order_id,reason)
                    VALUES (%s,%s,%s,%s,%s,'session_order_mismatch') ON CONFLICT DO NOTHING""",
                    (*scope[:2], cursor, trade, data["order"]))
                continue
            inserted = conn.execute("""INSERT INTO public.confirmed_market_settlements
                (market,chain,order_id,trade_id,ledger_seq,checkout_hash,sku,inventory_unit,quantity,amount,shop_fee,buyer_fee)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (market,chain,order_id) DO NOTHING""",
                         (*scope[:2], data["order"], trade, cursor, digest, payload["item"], payload["unit"], quantity, price, shop_fee, buyer_fee))
            if not inserted.rowcount:
                conn.execute("""INSERT INTO public.settlement_conflicts
                    (market,chain,ledger_seq,trade_id,order_id,reason)
                    VALUES (%s,%s,%s,%s,%s,'duplicate_market_order') ON CONFLICT DO NOTHING""",
                    (*scope[:2], cursor, trade, data["order"]))
                continue
            if route == "jwt":
                conn.execute("""UPDATE public.negotiation_checkout SET direct_settled_seq=%s,direct_settled_order=%s
                    WHERE trade_id=%s AND direct_settled_seq IS NULL""", (cursor, data["order"], trade))
            if route == "receipt":
                conn.execute("""UPDATE negotiation_grant SET forum_stage='settled',forum_stage_at=clock_timestamp()
                    WHERE trade_id=%s AND buyer LIKE 'talk:%%'""", (trade,))
        recover_confirmed_sessions(conn, scope)
        if rows:
            conn.execute("""UPDATE public.checkout_ledger_cursor SET seq=GREATEST(seq,%s), settlement_delivery_seq=%s
                WHERE (market,chain,seller)=(%s,%s,%s)""", (cursor, cursor, *scope))
        return len(rows)


def maintenance_pass(ctx):
    with psycopg.connect(os.environ["R4_PG_DSN"], autocommit=True, connect_timeout=3) as conn:
        seller = market.maroo.normalize_address(ctx["addresses"]["shop"])
        if not seller or seller != market.maroo.normalize_address(os.environ["R4_SELLER_ADDRESS"]):
            raise ValueError("unexpected shop identity")
        released = expire_reservations(conn)
        rows = reconcile_page(conn, ctx["market"], (os.environ["R4_MARKET_ID"], int(os.environ["R4_CHAIN_ID"]), seller))
        return rows == 500 or released == 200


def deliver_next(ctx):
    """Claim one confirmed order durably. A lost response leaves it eligible for replay."""
    with psycopg.connect(os.environ["R4_PG_DSN"], autocommit=True, connect_timeout=3, row_factory=dict_row) as conn:
        if market.maroo.normalize_address(ctx["addresses"]["shop"]) != market.maroo.normalize_address(os.environ["R4_SELLER_ADDRESS"]):
            raise ValueError("unexpected shop identity")
        row = conn.execute("""WITH pending AS (
                SELECT trade_id FROM public.confirmed_market_settlements
                WHERE delivered_at IS NULL AND delivery_conflict IS NULL AND next_attempt_at <= now() AND market=%s AND chain=%s
                ORDER BY next_attempt_at, ledger_seq LIMIT 1 FOR UPDATE SKIP LOCKED
            ) UPDATE public.confirmed_market_settlements s SET attempts=attempts+1,
                next_attempt_at=now() + (5 * (1 << LEAST(attempts,6))) * interval '1 second'
              FROM pending WHERE s.trade_id=pending.trade_id
              RETURNING market, chain::text, order_id, checkout_hash, sku, inventory_unit, quantity, amount, shop_fee, buyer_fee""",
                           (os.environ["R4_MARKET_ID"], int(os.environ["R4_CHAIN_ID"]))).fetchone()
        if not row:
            return False
        url = os.environ.get("R4_NEST_SETTLEMENT_URL", "http://127.0.0.1:3000/payment/market-settlements")
        response = httpx.post(url, json=row, timeout=3)
        if response.status_code == 409:
            conn.execute("""UPDATE public.confirmed_market_settlements SET delivery_conflict='nest_409'
                WHERE (market,chain,order_id)=(%s,%s,%s) AND delivered_at IS NULL""",
                (row["market"], row["chain"], row["order_id"]))
            return True
        response.raise_for_status()
        ack = response.json()
        if not isinstance(ack, dict) or not ack.get("event_id") or any(ack.get(k) != row[k] for k in ("market", "chain", "order_id", "checkout_hash")):
            raise ValueError("invalid Nest settlement acknowledgement")
        conn.execute("""UPDATE public.confirmed_market_settlements SET delivered_at=now(), delivery_conflict=NULL
                        WHERE (market,chain,order_id)=(%s,%s,%s) AND delivered_at IS NULL""",
                     (row["market"], row["chain"], row["order_id"]))
        return True


def attach_maintenance(app, ctx):
    original = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(application):
        stop = asyncio.Event()

        async def worker(operation, interval=5, ready=None):
            while not stop.is_set():
                delay = interval
                try:
                    if ready is not None and not ready():
                        # The HTTP server starts before the market returns the shop token.
                        delay = 1
                    elif await asyncio.to_thread(operation, ctx):
                        continue
                except (KeyError, ValueError, OSError, psycopg.Error, httpx.HTTPError) as error:
                    logging.getLogger(__name__).warning("%s retry (%s)", operation.__name__, type(error).__name__)
                try:
                    await asyncio.wait_for(stop.wait(), timeout=delay)
                except asyncio.TimeoutError:
                    pass

        async with original(application) as state:
            tasks = [asyncio.create_task(worker(op)) for op in (maintenance_pass, deliver_next)]
            tasks.append(asyncio.create_task(worker(sync_inventory, interval=30,
                                                    ready=lambda: ctx["tokens"].get("shop"))))
            try:
                yield state
            finally:
                stop.set()
                await asyncio.gather(*tasks)
    app.router.lifespan_context = lifespan
