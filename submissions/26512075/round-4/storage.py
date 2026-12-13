from contextlib import contextmanager
from threading import Lock
from negotiation  import Product, decision, reply


GRANT_FIELDS = ("buyer", "context_id", "task_id", "sku", "quantity", "unit_price", "expires_at")


def reservation(payload, fingerprint, grant, product, clock):
    if grant is None or grant[:3] != tuple(payload[k] for k in GRANT_FIELDS[:3]):
        return reply("unauthorized_trade")
    saved = grant[-1]
    if saved is not None:
        if saved != fingerprint:
            return reply("idempotency_conflict")
        if clock() >= payload["expires_at"]:
            return reply("expired_authorization")
        return reply("reserved", "completed", trade_id=payload["trade_id"])
    if grant[:-1] != tuple(payload[k] for k in GRANT_FIELDS):
        return reply("unauthorized_terms")
    if clock() >= payload["expires_at"]:
        return reply("expired_authorization")
    result = decision(product, payload["quantity"], payload["unit_price"], "agent")
    if result["data"]["code"] != "review":
        return result
    return reply("reserved", "completed", trade_id=payload["trade_id"])

class MemoryStore:

    def __init__(self, products, grants):
        self.products = products
        self.grants = grants
        self.lock = Lock()

    def product(self, sku):
        with self.lock:
            return self.products.get(sku)
        
    def reserve(self, payload, fingerprint, clock):
        trade, sku = payload["trade_id"], payload["sku"]
        with self.lock:
            grant, product = self.grants.get(trade), self.products.get(sku)
            result = reservation(payload, fingerprint, grant, product, clock)
            if result["data"]["code"] == "reserved" and grant[-1] is None:
                self.products[sku] = Product(
                    product.unit_cost, product.stock - payload["quantity"], product.ask_unit_price
                )
                self.grants[trade] = (*grant[:-1], fingerprint)
            
            return result
        

class PostgresStore:

    def __init__(self, pool):
        self.pool = pool
    
    @contextmanager
    def transaction(self):
        import psycopg
        from psycopg_pool import PoolTimeout

        try:
            with self.pool.connection(timeout=0.25) as conn, conn.transaction():
                conn.execute("SET LOCAL statement_timeout = '500ms'")
                conn.execute("SET LOCAL lock_timeout = '200ms'")

                yield conn
            
        except (PoolTimeout, psycopg.OperationalError, psycopg.errors.QueryCanceled, psycopg.errors.LockNotAvailable) as error:
            raise TimeoutError("PostgreSQL not available") from error
    
    @staticmethod
    def read_product(conn, sku, *, locked=False):
        query = "SELECT unit_cost, stock, ask_unit_price FROM inventory WHERE sku = %s"
        if locked:
            query += " FOR UPDATE"
        row = conn.execute(query, (sku,)).fetchone()
        return Product(*row) if row else None
    
    def product(self, sku):
        with self.transaction() as conn:
            return self.read_product(conn, sku)
    
    def reserve(self, payload, fingerprint, clock):
        trade, sku = payload["trade_id"], payload["sku"]
        with self.transaction() as conn:
            grant = conn.execute(
                """SELECT buyer, context_id, task_id, sku, quantity, unit_price, expires_at, fingerprint, revoked_at FROM negotiation_grant
                   WHERE trade_id = %s FOR UPDATE""", (trade,)
            ).fetchone()
            if grant:
                if grant[-1] is not None:
                    return reply("revoked_authorization")
                grant = grant[:-1]
            product = None
            if grant and grant[-1] is None and grant[:-1] == tuple(payload[k] for k in GRANT_FIELDS):
                product = self.read_product(conn, sku, locked=True)
            result = reservation(payload, fingerprint, grant, product, clock)
            if result["data"]["code"] == "reserved" and grant[-1] is None:
                if conn.execute("""SELECT 1 FROM inventory i JOIN negotiation_grant g ON g.sku=i.sku
                    WHERE g.trade_id=%s AND i.market_stock IS NOT NULL AND g.inventory_unit IS NOT NULL
                    AND NOT EXISTS (SELECT 1 FROM available_market_units a WHERE a.unit=g.inventory_unit AND a.sku=i.sku)""",
                    (trade,)).fetchone():
                    return reply("insufficient_stock")
                conn.execute("UPDATE inventory SET stock = stock - %s WHERE sku = %s", (payload["quantity"], sku))
                conn.execute("UPDATE negotiation_grant SET fingerprint = %s WHERE trade_id = %s", (fingerprint, trade))
            return result
