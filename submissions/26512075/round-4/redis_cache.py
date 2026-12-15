""" Redis snapshots """
import hashlib
import json
from uuid import uuid4

from redis import Redis
from redis.exceptions import RedisError

from negotiation import MAX_PRICE, Product, canonical, integer


_PUBLISH_SNAPSHOT = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
    return redis.call('SET', KEYS[1], ARGV[2], 'EX', 2)
end
return 0
"""

class CachedStore:

    def __init__(self, backing, client, *, market, chain_id, seller):
        self.backing = backing
        self.client = client
        scope = hashlib.sha256(canonical([market, chain_id, seller])).hexdigest()
        self.prefix = f"r4:quote:v1:({scope})"
    
    @classmethod
    def from_url(cls, backing, url, **scope):
        from redis.backoff import NoBackoff
        from redis.retry import Retry

        client = Redis.from_url(
            url, socket_connect_timeout=0.05, socket_timeout=0.05,
            retry = Retry(NoBackoff(), 0), max_connections=16,
        )
        return cls(backing, client, **scope)
    
    def product(self, sku):
        key = self.prefix + sku

        try:
            raw = self.client.get(key)
        except RedisError:
            return self.backing.product(sku)
        
        if raw is not None and len(raw) <= 120:
            try:
                fields = json.loads(raw)
            except (ValueError, UnicodeError, RecursionError):
                fields = None
            
            if isinstance(fields, list) and len(fields) == 3:
                cost, stock, ask = fields

                if (integer(cost, 1, MAX_PRICE) and integer(stock, 0, 2**31 - 1)
                    and integer(ask, 1, MAX_PRICE)):
                    return Product(cost, stock, ask)
        
        # Deleting the key during a reservation also cancels this pending fill.
        fill_token = "fill:" + uuid4().hex
        try:
            self.client.set(key, fill_token, ex=2)
        except RedisError:
            return self.backing.product(sku)

        product = self.backing.product(sku)
        
        if product is not None:
            try:
                snapshot = json.dumps([
                    product.unit_cost, product.stock, product.ask_unit_price
                ])
                self.client.eval(_PUBLISH_SNAPSHOT, 1, key, fill_token, snapshot)
            except RedisError:
                pass
        
        return product

    def reserve(self, payload, fingerprint, clock):
        try:
            result = self.backing.reserve(payload, fingerprint, clock)
        except TimeoutError:
            self.invalidate(payload["sku"])
            raise
        
        if result["data"]["code"] == "reserved":
            self.invalidate(payload["sku"])

        return result
    
    def invalidate(self, sku):
        try:
            self.client.delete(self.prefix + sku)
        except RedisError:
            pass
