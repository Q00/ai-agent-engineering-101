#!/bin/sh
set -eu
cd "$(dirname "$0")"

inventory() {
    docker compose --env-file .env -f compose.yaml "$@"
}

payment() {
    docker compose --env-file .env.payment -f compose.payment.yaml "$@"
}

# Init scripts only run on empty volumes. Reapply the idempotent SQL to
# existing volumes as well, without recreating running database containers.
inventory up -d --no-recreate --wait postgres
inventory exec -T postgres psql -X -v ON_ERROR_STOP=1 -U round4 -d round4 < db/schema.sql

payment up -d --no-recreate --wait payment-postgres
sh ./apply-payment-migrations.sh ./migrations \
    docker compose --env-file .env.payment -f compose.payment.yaml exec -T payment-postgres \
    psql -U payment_dev -d payment_lab
