#!/bin/sh
set -eu

# DEMO bootstrap only. The image creates POSTGRES_USER (identity) as its
# superuser; incident gets a separate login role and database, so no service
# can reach another service's tables. Runs only on an empty data directory.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<EOSQL
DO \$\$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'incident') THEN
        CREATE ROLE incident LOGIN PASSWORD '$INCIDENT_PASSWORD';
    END IF;
END
\$\$;
EOSQL

if [ "$(psql --username "$POSTGRES_USER" --dbname postgres -tAc \
    "SELECT 1 FROM pg_database WHERE datname = 'incident'")" != "1" ]; then
    createdb --username "$POSTGRES_USER" --owner incident incident
fi

# PostGIS backs incident location (geography Point, SRID 4326). This runs as
# the image superuser only on an empty data directory; migrations need it.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname incident \
    -c "CREATE EXTENSION IF NOT EXISTS postgis;"

# Postgres grants CONNECT to PUBLIC by default. Revoke it so a role can only
# reach its own database, even though table ACLs already block cross-service reads.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
    -c "REVOKE CONNECT ON DATABASE incident FROM PUBLIC;"
