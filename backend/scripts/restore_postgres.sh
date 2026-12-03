#!/usr/bin/env bash
set -Eeuo pipefail
: "${DATABASE_URL:?Set DATABASE_URL to the intended restore target}"
: "${BACKUP_FILE:?Set BACKUP_FILE to a verified .dump backup}"
command -v pg_restore >/dev/null 2>&1 || { echo "pg_restore is required (install PostgreSQL client tools)." >&2; exit 1; }
if [[ ! -f "$BACKUP_FILE" || ! -s "$BACKUP_FILE" ]]; then
  echo "BACKUP_FILE must point to a non-empty backup file." >&2
  exit 1
fi
pg_restore --list "$BACKUP_FILE" >/dev/null
if [[ "${ALLOW_DESTRUCTIVE_RESTORE:-}" != "YES" ]]; then
  echo "Refusing restore: set ALLOW_DESTRUCTIVE_RESTORE=YES after verifying the target." >&2
  exit 1
fi
echo "WARNING: this replaces objects in the target database:"
echo "$DATABASE_URL" | sed -E 's#(://[^:/]+):[^@]*@#\1:***@#'
read -r -p 'Type RESTORE-GOVCONNECTX to continue: ' confirmation
if [[ "$confirmation" != "RESTORE-GOVCONNECTX" ]]; then
  echo "Restore cancelled."
  exit 1
fi
pg_restore --dbname="$DATABASE_URL" --clean --if-exists --no-owner --no-acl --exit-on-error --single-transaction "$BACKUP_FILE"
echo "Restore completed. Run application smoke tests before returning traffic."
