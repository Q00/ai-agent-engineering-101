#!/bin/sh
set -eu
# Disposable instances keep the publisher away from other pending lab events.
export POSTGRES_PASSWORD="$(node -p "require('crypto').randomBytes(24).toString('hex')")"
export EVENT_HMAC_SECRET="$(node -p "require('crypto').randomBytes(32).toString('hex')")"
pg_container=''
kafka_container=''
cleanup() {
    if [ -n "$kafka_container" ]; then docker stop -t 2 "$kafka_container" >/dev/null; fi
    if [ -n "$pg_container" ]; then docker stop -t 2 "$pg_container" >/dev/null; fi
}
trap cleanup EXIT
trap 'exit 1' INT TERM
pg_container=$(docker run --rm -d -p 127.0.0.1::5432 --tmpfs /var/lib/postgresql/data \
    -e POSTGRES_DB=payment_lab -e POSTGRES_PASSWORD postgres:16)
export PGHOST=127.0.0.1 PGUSER=postgres PGDATABASE=payment_lab PGPASSWORD="$POSTGRES_PASSWORD"
PGPORT=$(docker port "$pg_container" 5432/tcp | cut -d: -f2)
export PGPORT
for attempt in $(seq 1 60); do
    if docker exec "$pg_container" pg_isready -q -h 127.0.0.1; then break; fi
    sleep 1
done
sh ../apply-payment-migrations.sh ../migrations \
    docker exec -i "$pg_container" psql -U postgres -d payment_lab
if [ "${1:-}" = compare ]; then
    export KAFKA_BROKERS="${KAFKA_BROKERS:-127.0.0.1:9092}"
    node --test test/recovery/broker-comparison.test.mjs
    exit
fi
if [ "${1:-}" = worker ] || [ "${1:-}" = negotiation ] || [ "${1:-}" = settlement ] || [ "${1:-}" = market ]; then
    docker exec "$pg_container" createdb -U postgres round4
    docker exec -i "$pg_container" psql -X -v ON_ERROR_STOP=1 -U postgres -d round4 < ../db/schema.sql
    export DB_HOST="$PGHOST" DB_PORT="$PGPORT" DB_USERNAME="$PGUSER" DB_PASSWORD="$PGPASSWORD" DB_DATABASE=round4
    export PAYMENT_DATABASE_URL="postgresql://postgres:$PGPASSWORD@$PGHOST:$PGPORT/payment_lab"
    if [ "${1:-}" = market ]; then
        export R4_DISPOSABLE_TEST=1 R4_PG_DSN="dbname=round4" R4_MARKET_ID=test-market R4_CHAIN_ID=450815
        export KAFKA_BROKERS="${KAFKA_BROKERS:-127.0.0.1:9092}"
        node --test test/recovery/market-settlement.test.mjs
        exit
    fi
    if [ "${1:-}" = settlement ]; then
        export R4_PG_DSN="dbname=round4" R4_MARKET_ID=test-market R4_CHAIN_ID=450815 R4_TEST_MARKET_DELIVERY=1
        export KAFKA_BROKERS="${KAFKA_BROKERS-127.0.0.1:9092}"
        "${R4_PYTHON:-python3}" -B test/recovery/negotiation-grant.test.py NegotiationGrantTest.test_market_delivery -v
        exit
    fi
    if [ "${1:-}" = negotiation ]; then
        export R4_PG_DSN="dbname=round4" R4_MARKET_ID=test-market R4_CHAIN_ID=450815
        "${R4_PYTHON:-python3}" -B test/recovery/negotiation-grant.test.py -v
        exit
    fi
    export KAFKA_BROKERS="${KAFKA_BROKERS:-127.0.0.1:9092}"
    node --test test/recovery/payment-worker.test.mjs
    exit
fi
kafka_container=$(docker run --rm -d --network none --hostname localhost apache/kafka:4.1.2)
export RECOVERY_KAFKA_CONTAINER="$kafka_container"
docker exec "$kafka_container" /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 \
    --create --topic payment-recovery --partitions 1 --replication-factor 1
node --test test/recovery/payment-recovery.test.mjs
