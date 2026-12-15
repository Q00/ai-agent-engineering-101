"""Local market fixture. A checkout row stands in for a payable token."""
from dataclasses import astuple, dataclass

from pricing import minimum_price


@dataclass(frozen=True)
class Terms:
    unit: str
    sku: str
    quantity: int
    price: int


def setup_market(db):
    db.executescript("""
        CREATE TABLE identity (order_id TEXT PRIMARY KEY, buyer_type TEXT NOT NULL);
        CREATE TABLE units (unit TEXT PRIMARY KEY, sku TEXT, cost INTEGER, expires INTEGER);
        CREATE TABLE checkout (order_id TEXT PRIMARY KEY, unit TEXT UNIQUE, sku TEXT,
                               quantity INTEGER, price INTEGER, route TEXT);
        CREATE TABLE transfers (hash TEXT PRIMARY KEY, order_id TEXT, leg TEXT, amount INTEGER);
        CREATE TABLE settlements (order_id TEXT PRIMARY KEY, goods TEXT UNIQUE, fee TEXT UNIQUE);
        CREATE TABLE balances (wallet INTEGER, customer_credits INTEGER, seller_credits INTEGER);
        INSERT INTO balances VALUES (500000, 500000, 0);
        INSERT INTO units VALUES ('unit-1', 'apple', 90000, 100);
    """)


def verified_quote(db, request, unit):
    # claimed_from is unverified. Only the mock market supplies the route.
    row = db.execute("""SELECT buyer_type, cost FROM identity, units
                        WHERE order_id=? AND unit=?""", (request["order_id"], unit)).fetchone()
    return minimum_price(row[1], row[0]) if row else None


def issue_checkout(db, order_id, agreed, requested, now):
    if requested != agreed or agreed.quantity != 1:
        return None
    floor = verified_quote(db, {"order_id": order_id}, agreed.unit)
    if floor is None or agreed.price < floor:
        return None
    with db:
        # The UNIQUE(unit) constraint arbitrates concurrent requests for the last unit.
        created = db.execute("""
            INSERT INTO checkout
            SELECT ?, ?, ?, ?, ?, buyer_type FROM identity, units
            WHERE order_id=? AND unit=? AND sku=? AND expires>?
            ON CONFLICT DO NOTHING
        """, (order_id, *astuple(agreed), order_id, agreed.unit, agreed.sku, now))
    return order_id if created.rowcount == 1 else None


def payment_amounts(price):
    market_fee = price // 100
    return {"goods": price - market_fee - 210, "fee": 2 * market_fee}


def settle(db, order_id, hashes):
    """Apply the mock settlement, binding each payment to its order, leg and amount."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        unit, price, route = db.execute("SELECT unit, price, route FROM checkout WHERE order_id=?",
                                        (order_id,)).fetchone()
        proceeds = price
        if route == "agent":
            amounts = payment_amounts(price)
            for leg, amount in amounts.items():
                payment = db.execute("SELECT order_id, leg, amount FROM transfers WHERE hash=?",
                                     (hashes.get(leg),)).fetchone()
                if payment != (order_id, leg, amount):
                    raise ValueError("payment does not match order")
            proceeds = amounts["goods"]
        else:
            db.execute("UPDATE balances SET customer_credits=customer_credits-?", (price,))
        db.execute("INSERT INTO settlements VALUES (?, ?, ?)",
                   (order_id, hashes.get("goods"), hashes.get("fee")))
        if db.execute("DELETE FROM units WHERE unit=?", (unit,)).rowcount != 1:
            raise ValueError("stock unavailable")
        db.execute("UPDATE balances SET seller_credits=seller_credits+?", (proceeds,))
