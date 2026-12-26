#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/ubuntu/ease-health-work/repo
cd "$ROOT"
db_id=$(sudo -n docker compose ps -q db)
app_id=$(sudo -n docker compose ps -q ease-health)
[[ -n "$db_id" && -n "$app_id" ]]
db_state=$(sudo -n docker inspect -f '{{.State.Health.Status}}' "$db_id")
app_state=$(sudo -n docker inspect -f '{{.State.Health.Status}}' "$app_id")
[[ "$db_state" == healthy && "$app_state" == healthy ]]
curl --fail --silent --show-error --max-time 8 http://127.0.0.1:8000/healthz >/dev/null
curl --fail --silent --show-error --max-time 8 http://127.0.0.1:8000/readyz >/dev/null
latest_backup=$(python3 - <<'PYBACKUP'
from pathlib import Path
folder = Path("/home/ubuntu/ease-health-work/backups")
files = list(folder.glob("ease-health-*.sql.gz"))
if files:
    print(max(files, key=lambda item: item.stat().st_mtime))
PYBACKUP
)
if [[ -z "$latest_backup" || ! -f "$latest_backup.sha256" ]]; then
  echo "CRITICAL: no verified Ease Health database backup exists" >&2
  exit 1
fi
sha256sum -c "$latest_backup.sha256" >/dev/null
backup_epoch=$(stat -c %Y "$latest_backup")
backup_age=$(( $(date +%s) - backup_epoch ))
if (( backup_age > 129600 )); then
  echo "CRITICAL: latest Ease Health backup is older than 36 hours" >&2
  exit 1
fi
disk_pct=$(df -P /home/ubuntu/ease-health-work | awk 'NR==2 {gsub(/%/,"",$5); print $5}')
if (( disk_pct >= 85 )); then
  echo "CRITICAL: Ease Health data volume is $disk_pct% full" >&2
  exit 1
fi
echo "OK app=$app_state db=$db_state workspace_fs=$disk_pct%"
