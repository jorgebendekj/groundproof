#!/usr/bin/env bash
# Nightly backup of the database + stored evidence. Run from the repo root (cron: 0 3 * * * /opt/groundproof/deploy/backup.sh).
# Keeps 14 days locally. COPY THE OUTPUT OFF THE SERVER (see deploy/README.md): a backup on the same disk is not a backup.
set -euo pipefail
OUT="${BACKUP_DIR:-./backups}"; mkdir -p "$OUT"
STAMP=$(date +%Y%m%d-%H%M%S)
VOL=$(docker volume ls -q | grep -E '(^|_)data$' | head -1)
[ -n "$VOL" ] || { echo "data volume not found" >&2; exit 1; }
# consistent SQLite snapshot (online backup API), then the evidence files
docker run --rm -v "$VOL":/data -v "$(cd "$OUT" && pwd)":/out python:3.12-slim python - <<PY
import sqlite3, tarfile, shutil, os
src = sqlite3.connect("/data/groundproof.db"); dst = sqlite3.connect("/tmp/gp.db"); src.backup(dst); dst.close(); src.close()
with tarfile.open("/out/groundproof-$STAMP.tar.gz", "w:gz") as t:
    t.add("/tmp/gp.db", arcname="groundproof.db")
    if os.path.isdir("/data/storage"): t.add("/data/storage", arcname="storage")
PY
find "$OUT" -name 'groundproof-*.tar.gz' -mtime +14 -delete
echo "backup written: $OUT/groundproof-$STAMP.tar.gz"
