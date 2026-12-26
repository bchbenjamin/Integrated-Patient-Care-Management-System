#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/ubuntu/ease-health-work/repo
BACKUP=$1
if [[ -z "$BACKUP" || ! -f "$BACKUP" ]]; then
  echo "Usage: restore_drill.sh /path/to/backup.sql.gz" >&2
  exit 2
fi
cd "$ROOT"
gzip -t "$BACKUP"
db_id=$(sudo -n docker compose ps -q db)
[[ -n "$db_id" ]]
tmpdb=ease_health_restore_drill
cleanup() {
  sudo -n docker exec "$db_id" sh -c \
    'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" -e "DROP DATABASE IF EXISTS ease_health_restore_drill"' >/dev/null
}
trap cleanup EXIT
sudo -n docker exec "$db_id" sh -c \
  'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" -e "DROP DATABASE IF EXISTS ease_health_restore_drill; CREATE DATABASE ease_health_restore_drill"'
gzip -dc "$BACKUP" | sudo -n docker exec -i "$db_id" sh -c \
  'exec mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" ease_health_restore_drill'
tables=$(sudo -n docker exec "$db_id" sh -c \
  'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" -Nse "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='\''ease_health_restore_drill'\''"')
restored_users=$(sudo -n docker exec "$db_id" sh -c \
  'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" -Nse "SELECT COUNT(*) FROM ease_health_restore_drill.users"')
live_users=$(sudo -n docker exec "$db_id" sh -c \
  'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" -Nse "SELECT COUNT(*) FROM $MARIADB_DATABASE.users"')
[[ "$tables" -gt 0 && "$restored_users" == "$live_users" ]]
echo "Restore drill passed: tables=$tables users=$restored_users (matches live DB)."
