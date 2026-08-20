#!/bin/bash
# Apply a SQL file to the running Postgres container.
# Usage: ./scripts/apply_sql.sh sql/001_schema.sql
set -euo pipefail

if [ $# -ne 1 ]; then
    echo "usage: $0 <path-to-sql-file>" >&2
    exit 1
fi

SQL_FILE="$1"
[ -f "$SQL_FILE" ] || { echo "no such file: $SQL_FILE" >&2; exit 1; }

set -a
# shellcheck disable=SC1091
source .env
set +a

# -T disables TTY allocation, which is required when piping stdin.
docker compose exec -T postgres \
    psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" < "$SQL_FILE"

echo "applied: $SQL_FILE"
