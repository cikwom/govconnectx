#!/usr/bin/env bash
# Shared PostgreSQL connection preparation. Keeps URL passwords out of process arguments.
prepare_postgres_connection() {
  local result
  result="$(python3 - "$DATABASE_URL" <<'PY'
import os
import sys
from urllib.parse import unquote, urlsplit, urlunsplit

raw = sys.argv[1]
parts = urlsplit(raw)
scheme = "postgresql" if parts.scheme in ("postgres", "postgresql+psycopg") else parts.scheme
if parts.password is None:
    print(urlunsplit((scheme, parts.netloc, parts.path, parts.query, parts.fragment)))
    raise SystemExit(0)

host = parts.hostname or "*"
port = str(parts.port or 5432)
database = unquote((parts.path or "/").lstrip("/")) or "*"
username = unquote(parts.username or "*")
password = unquote(parts.password)

def pgpass_escape(value):
    return value.replace("\\", "\\\\").replace(":", "\\:")

passfile = os.environ.get("PGPASSFILE")
if not passfile:
    raise SystemExit("PGPASSFILE was not initialized")
with open(passfile, "w", encoding="utf-8") as handle:
    handle.write(":".join(pgpass_escape(value) for value in (host, port, database, username, password)) + "\\n")

host_for_url = f"[{host}]" if ":" in host and not host.startswith("[") else host
netloc = (parts.username + "@" if parts.username else "") + host_for_url
if parts.port:
    netloc += f":{parts.port}"
print(urlunsplit((scheme, netloc, parts.path, parts.query, parts.fragment)))
PY
)"
  DATABASE_URL_SAFE="$result"
  export DATABASE_URL_SAFE
  if [[ -n "${PGPASSFILE:-}" ]]; then
    export PGPASSFILE
  fi
}

init_postgres_connection() {
  if [[ "$DATABASE_URL" == *"://"* && "$DATABASE_URL" == *"@"* && "$DATABASE_URL" == *":"* ]]; then
    PGPASSFILE="$(mktemp)"
    chmod 600 "$PGPASSFILE"
    export PGPASSFILE
  fi
  prepare_postgres_connection
}

cleanup_postgres_connection() {
  if [[ -n "${PGPASSFILE:-}" && -f "$PGPASSFILE" ]]; then
    rm -f "$PGPASSFILE"
  fi
}
