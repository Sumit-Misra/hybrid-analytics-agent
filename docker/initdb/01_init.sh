#!/bin/bash
# Runs once, on first initialisation of an empty data directory.
# Creates the pgvector extension and the least-privilege role used by
# the text-to-SQL path.
set -e

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    -- Vector similarity search lives in the same database as the tables.
    CREATE EXTENSION IF NOT EXISTS vector;

    -- Least-privilege role. The text-to-SQL chain connects ONLY as this
    -- role, so a generated DROP or UPDATE fails at the engine, not at
    -- the prompt.
    CREATE ROLE haa_readonly WITH LOGIN PASSWORD '${READONLY_POSTGRES_PASSWORD}';

    REVOKE ALL ON DATABASE ${POSTGRES_DB} FROM haa_readonly;
    GRANT CONNECT ON DATABASE ${POSTGRES_DB} TO haa_readonly;
    GRANT USAGE ON SCHEMA public TO haa_readonly;

    -- Covers tables that exist now (none yet) ...
    GRANT SELECT ON ALL TABLES IN SCHEMA public TO haa_readonly;

    -- ... and every table ${POSTGRES_USER} creates from here on, so we
    -- never have to remember to re-grant after a migration.
    ALTER DEFAULT PRIVILEGES FOR ROLE ${POSTGRES_USER} IN SCHEMA public
        GRANT SELECT ON TABLES TO haa_readonly;

    -- Defence in depth: even a mistakenly granted write is refused,
    -- because every transaction opens read-only.
    ALTER ROLE haa_readonly SET default_transaction_read_only = on;

    -- A runaway LLM-generated join cannot pin the CPU indefinitely.
    ALTER ROLE haa_readonly SET statement_timeout = '15s';

    -- No object creation for anyone but the owner.
    REVOKE CREATE ON SCHEMA public FROM PUBLIC;
EOSQL

echo "init: pgvector extension and haa_readonly role created"
