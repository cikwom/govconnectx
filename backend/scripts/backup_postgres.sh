#!/usr/bin/env bash
set -Eeuo pipefail
: "${DATABASE_URL:?Set DATABASE_URL to the managed PostgreSQL connection string}"
command -v pg_dump >/dev/null 2>&1 || { echo "pg_dump is required (install PostgreSQL client tools)." >&2; exit 1; }
command -v pg_restore >/dev/null 2>&1 || { echo "pg_restore is required (install PostgreSQL client tools)." >&2; exit 1; }
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
. "$SCRIPT_DIR/postgres_connection.sh"
backup_dir="${BACKUP_DIR:-./backups}"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$backup_dir"
chmod 700 "$backup_dir"
umask 077
final_file="$backup_dir/govconnectx-$timestamp.dump"
temp_file="$final_file.partial"
cleanup() {
  rm -f "$temp_file"
  cleanup_postgres_connection
}
trap cleanup EXIT
init_postgres_connection
pg_dump --dbname="$DATABASE_URL_SAFE" --format=custom --no-owner --no-acl --file="$temp_file"
pg_restore --list "$temp_file" >/dev/null
mv "$temp_file" "$final_file"
chmod 600 "$final_file"
echo "Verified PostgreSQL backup created: $final_file"
