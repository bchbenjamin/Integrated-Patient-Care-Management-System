#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/ubuntu/ease-health-work/repo
BACKUP_DIR=/home/ubuntu/ease-health-work/backups
cd "$ROOT"
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
file="$BACKUP_DIR/ease-health-$stamp.sql.gz"
tmp="$file.tmp"
trap 'rm -f "$tmp"' EXIT
db_id=$(sudo -n docker compose ps -q db)
[[ -n "$db_id" ]]
sudo -n docker exec "$db_id" sh -c \
  'exec mariadb-dump --single-transaction --routines --triggers --events -uroot -p"$MARIADB_ROOT_PASSWORD" "$MARIADB_DATABASE"' \
  | gzip -9 > "$tmp"
gzip -t "$tmp"
mv "$tmp" "$file"
chmod 600 "$file"
sha256sum "$file" > "$file.sha256"
chmod 600 "$file.sha256"
find "$BACKUP_DIR" -type f -name 'ease-health-*.sql.gz*' -mtime +14 -delete
echo "Backup created: $file"
du -h "$file" | awk '{print "Compressed size: "$1}'
