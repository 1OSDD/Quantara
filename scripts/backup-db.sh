#!/bin/sh
# Nightly logical backup of the Quantara database (docs/DEPLOYMENT.md §Backups).
# Run on the host, e.g. from cron: 15 3 * * * /opt/quantara/scripts/backup-db.sh
# Keeps the last 14 dumps. Copy the backup folder off the server as well.
set -eu
cd "$(dirname "$0")/.."
DEST="${QUANTARA_BACKUP_DIR:-./backups}"
mkdir -p "$DEST"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
docker compose exec -T db pg_dump -U quantara -d quantara --format=custom > "$DEST/quantara-$STAMP.dump"
ls -1t "$DEST"/quantara-*.dump | tail -n +15 | xargs -r rm --
echo "backup written: $DEST/quantara-$STAMP.dump"
