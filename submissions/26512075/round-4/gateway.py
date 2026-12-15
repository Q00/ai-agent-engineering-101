import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


from negotiation import Negotiator, reply
from storage import PostgresStore

class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(3)

    def do_POST(self):
        if self.path != "/negotiate":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 8192:
                self.send_error(413)
                return
            args = json.loads(self.rfile.read(length))
        except (ValueError, TimeoutError, RecursionError):
            self.send_error(400)
            return
        result = self.server.negotiator.handle(args) if isinstance(args, dict) else reply("invalid_request")
        body = json.dumps(result).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

def main():

    from psycopg_pool import ConnectionPool

    market = os.environ["R4_MARKET_ID"]
    chain_id = int(os.environ["R4_CHAIN_ID"])
    seller = os.environ["R4_SELLER_ADDRESS"].lower()

    with ConnectionPool(os.environ["R4_PG_DSN"], min_size=1, max_size=8) as pool:
 
        store = PostgresStore(pool)
        if redis_url := os.environ.get("R4_REDIS_URL") or os.environ.get("REDIS_URL"):
            from redis_cache import CachedStore
            store = CachedStore.from_url(store, redis_url, market=market, chain_id=chain_id, seller=seller)
        with ThreadingHTTPServer(("127.0.0.1", 8765), Handler) as server:
            server.negotiator = Negotiator(store, market, chain_id, seller)
            server.serve_forever()



if __name__ == "__main__":
    main()
