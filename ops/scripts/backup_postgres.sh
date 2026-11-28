#!/usr/bin/env bash
# Compressed PostgreSQL/PostGIS backup with SHA-256 checksum and retention pruning.
# Requires: PGHOST, PGPORT, PGUSER, PGDATABASE, PGPASSWORD (from secret manager).
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-/backups}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="${BACKUP_DIR}/townpulse_${PGDATABASE}_${TIMESTAMP}.dump"

mkdir -p "${BACKUP_DIR}"
chmod 700 "${BACKUP_DIR}"

echo "[backup] Starting pg_dump -> ${OUT_FILE}"
pg_dump \
  --format=custom \
  --compress=9 \
  --no-owner \
  --no-privileges \
  --file="${OUT_FILE}" \
  "${PGDATABASE}"

sha256sum "${OUT_FILE}" > "${OUT_FILE}.sha256"
echo "[backup] Checksum recorded: $(cat "${OUT_FILE}.sha256")"

# Optional off-host upload (configure BACKUP_S3_URI in production)
if [ -n "${BACKUP_S3_URI:-}" ]; then
  aws s3 cp "${OUT_FILE}" "${BACKUP_S3_URI}/" --sse AES256
  aws s3 cp "${OUT_FILE}.sha256" "${BACKUP_S3_URI}/" --sse AES256
  echo "[backup] Uploaded to ${BACKUP_S3_URI}"
fi

# Prune local backups older than RETENTION_DAYS
find "${BACKUP_DIR}" -type f -name "townpulse_*.dump*" -mtime +"${RETENTION_DAYS}" -delete
echo "[backup] Completed successfully."
