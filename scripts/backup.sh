#!/usr/bin/env bash
# Harmony OS backup — Postgres dump + secrets/certs volumes. Personal single-user.
# Usage: scripts/backup.sh [dest_dir]   (default ./backups)
set -euo pipefail

DEST="${1:-./backups}"
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT="$DEST/harmony-$STAMP"
mkdir -p "$OUT"

echo "→ dumping Postgres"
docker compose exec -T postgres pg_dump -U "${POSTGRES_USER:-harmony}" "${POSTGRES_DB:-harmony}" \
    | gzip > "$OUT/postgres.sql.gz"

echo "→ archiving secrets + certs volumes"
docker run --rm \
    -v harmony-os_secrets:/secrets:ro -v harmony-os_certs:/certs:ro \
    -v "$(cd "$OUT" && pwd)":/out alpine:3 \
    sh -c "tar czf /out/secrets.tgz -C /secrets . && tar czf /out/certs.tgz -C /certs ."

echo "✓ backup written to $OUT"
ls -lh "$OUT"
