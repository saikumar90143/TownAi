#!/usr/bin/env bash
# Verified PostgreSQL/PostGIS restore procedure.
# Usage: ./ops/scripts/restore_postgres.sh /backups/townpulse_prod_20261125T000000Z.dump
set -euo pipefail

DUMP_FILE="${1:?Usage: $0 <path-to-dump-file>}"

if [ ! -f "${DUMP_FILE}" ]; then
  echo "[restore] ERROR: Dump file not found: ${DUMP_FILE}" >&2
  exit 1
fi

if [ -f "${DUMP_FILE}.sha256" ]; then
  echo "[restore] Verifying SHA-256 checksum..."
  sha256sum -c "${DUMP_FILE}.sha256"
else
  echo "[restore] WARNING: No .sha256 checksum file alongside ${DUMP_FILE}" >&2
fi

echo "[restore] Restoring into database=${PGDATABASE} on host=${PGHOST:-localhost}..."
pg_restore \
  --clean \
  --if-exists \
  --no-owner \
  --no-privileges \
  --single-transaction \
  --dbname="${PGDATABASE}" \
  "${DUMP_FILE}"

echo "[restore] Verifying PostGIS extension and core table counts..."
psql -d "${PGDATABASE}" -c "SELECT PostGIS_Version();" \
  -c "SELECT count(*) AS towns FROM towns; SELECT count(*) AS businesses FROM businesses;"

echo "[restore] Completed successfully. Run 'alembic current' to verify schema revision."
