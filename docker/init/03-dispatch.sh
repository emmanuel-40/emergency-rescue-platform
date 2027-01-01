#!/bin/sh
# Create the dispatch database and a least-privilege login role (DEMO-only).
set -eu

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<SQL
DO \$\$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'dispatch') THEN
    CREATE ROLE dispatch LOGIN PASSWORD '${DISPATCH_PASSWORD:-demo_only_do_not_use}';
  END IF;
END
\$\$;
SQL

DB_EXISTS="$(psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -tAc "SELECT 1 FROM pg_database WHERE datname = 'dispatch'")"
if [ "$DB_EXISTS" != "1" ]; then
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -c "CREATE DATABASE dispatch OWNER dispatch"
fi

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<SQL
REVOKE ALL ON DATABASE dispatch FROM PUBLIC;
GRANT CONNECT, TEMP ON DATABASE dispatch TO dispatch;
SQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname dispatch <<SQL
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO dispatch;
ALTER DEFAULT PRIVILEGES FOR ROLE dispatch IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO dispatch;
ALTER DEFAULT PRIVILEGES FOR ROLE dispatch IN SCHEMA public GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO dispatch;
SQL
