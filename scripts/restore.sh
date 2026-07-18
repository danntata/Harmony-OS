#!/usr/bin/env bash
# Harmony OS restore — from a backup dir made by scripts/backup.sh.
# Usage: scripts/restore.sh <backup_dir>
set -euo pipefail

SRC="${1:?usage: restore.sh <backup_dir>}"
[ -f "$SRC/postgres.sql.gz" ] || { echo "no postgres.sql.gz in $SRC"; exit 1; }

echo "→ restoring Postgres (this overwrites the current database)"
gunzip -c "$SRC/postgres.sql.gz" \
    | docker compose exec -T postgres psql -U "${POSTGRES_USER:-harmony}" "${POSTGRES_DB:-harmony}"

echo "→ restoring secrets + certs volumes"
docker run --rm \
    -v harmony-os_secrets:/secrets -v harmony-os_certs:/certs \
    -v "$(cd "$SRC" && pwd)":/in alpine:3 \
    sh -c "tar xzf /in/secrets.tgz -C /secrets && tar xzf /in/certs.tgz -C /certs"

echo "✓ restore complete — restart the stack: docker compose up -d"
