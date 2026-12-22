#!/usr/bin/env bash
# Restore test: load the newest dump into a scratch database and count rows.
#
#   bash scripts/restore_check.sh [plik.dump]    # run from backend/
#
# Needs a database user that may CREATE DATABASE; without it only the archive is
# listed (weaker check) and the script says so. The scratch database is always
# dropped. Never touches the real database.
set -euo pipefail

BACKEND_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "${BACKEND_DIR}"
APP_NAME="$(basename "$(dirname "${BACKEND_DIR}")")"
BACKUP_DIR="${BACKUP_DIR:-${HOME}/backups/${APP_NAME}}"
DUMP="${1:-$(ls -1t "${BACKUP_DIR}"/db-*.dump 2>/dev/null | head -n1 || true)}"
[ -n "${DUMP}" ] && [ -f "${DUMP}" ] || { echo "BLAD: brak pliku kopii w ${BACKUP_DIR}" >&2; exit 1; }

PY="${BACKEND_DIR}/.venv/bin/python"
[ -x "${PY}" ] || PY="python"
eval "$("${PY}" scripts/db_env.py)"   # PG* variables: no password in the command line
SCRATCH="${PGDATABASE}_restorecheck"

echo "Kopia: ${DUMP}"
pg_restore --list "${DUMP}" >/dev/null
echo "Archiwum czytelne ($(pg_restore --list "${DUMP}" | grep -c ' TABLE DATA ') tabel z danymi)"

if ! psql -qAt -c "DROP DATABASE IF EXISTS \"${SCRATCH}\"" -c "CREATE DATABASE \"${SCRATCH}\"" >/dev/null 2>&1; then
  echo "UWAGA: uzytkownik bazy nie moze tworzyc baz - sprawdzono tylko czytelnosc archiwum, nie przywrocenie." >&2
  exit 0
fi
trap 'psql -qAt -c "DROP DATABASE IF EXISTS \"${SCRATCH}\"" >/dev/null 2>&1 || true' EXIT

# Only the restore and the counts talk to the scratch database; the real one is never touched.
PGDATABASE="${SCRATCH}" pg_restore --no-owner --no-acl --exit-on-error --dbname "${SCRATCH}" "${DUMP}"
USER_TABLE="$(PGDATABASE="${SCRATCH}" psql -qAt -c "SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename IN ('users_user','accounts_user','core_user','auth_user') LIMIT 1" || true)"
USERS="0"
if [ -n "${USER_TABLE}" ]; then
  USERS="$(PGDATABASE="${SCRATCH}" psql -qAt -c "SELECT count(*) FROM \"${USER_TABLE}\"")"
fi
TABLES="$(PGDATABASE="${SCRATCH}" psql -qAt -c "SELECT count(*) FROM information_schema.tables WHERE table_schema='public'")"
echo "Przywrocono do ${SCRATCH}: ${TABLES} tabel, ${USERS} kont. OK - baza tymczasowa zostanie usunieta."
