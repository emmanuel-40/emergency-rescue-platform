#!/bin/sh
set -eu

# DEMO bootstrap only. The image creates POSTGRES_USER (identity) as its
# superuser; registry gets a separate login role and database, so no service
# can reach another service's tables. Runs only on an empty data directory.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<EOSQL
DO \$\$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'registry') THEN
        CREATE ROLE registry LOGIN PASSWORD '$REGISTRY_PASSWORD';
    END IF;
END
\$\$;
EOSQL

if [ "$(psql --username "$POSTGRES_USER" --dbname postgres -tAc \
    "SELECT 1 FROM pg_database WHERE datname = 'registry'")" != "1" ]; then
    createdb --username "$POSTGRES_USER" --owner registry registry
fi

# Postgres grants CONNECT to PUBLIC by default. Revoke it so a role can only
# reach its own database, even though table ACLs already block cross-service reads.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
    -c "REVOKE CONNECT ON DATABASE $POSTGRES_DB FROM PUBLIC;"
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
    -c "REVOKE CONNECT ON DATABASE registry FROM PUBLIC;"
