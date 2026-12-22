#!/usr/bin/env bash
# Daily database dump with a fixed retention (kopie do 30 dni).
#
#   bash scripts/backup_db.sh            # run from backend/ (the systemd timer does this)
#
# Reads DATABASE_URL from backend/.env (never printed), writes a custom-format dump to
# $BACKUP_DIR (default ~/backups/<app dir name>), checks that the archive is readable
# and removes dumps older than BACKUP_KEEP_DAYS (default 29: with one run a day no dump
# is ever older than 30 days) - before dumping, so a failing dump never extends it.
# Any failure alerts the owner through `manage.py backup_alert` and exits non-zero
# (the systemd unit shows as failed).
set -euo pipefail
umask 077

BACKEND_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "${BACKEND_DIR}"
APP_NAME="$(basename "$(dirname "${BACKEND_DIR}")")"
BACKUP_DIR="${BACKUP_DIR:-${HOME}/backups/${APP_NAME}}"
KEEP_DAYS="${BACKUP_KEEP_DAYS:-29}"
PY="${BACKEND_DIR}/.venv/bin/python"
[ -x "${PY}" ] || PY="python"

on_error() {
  echo "BLAD: kopia bazy nie powiodla sie" >&2
  # its own error (e.g. the database is down, so no recipients) stays visible in journald
  "${PY}" manage.py backup_alert || true
}
trap on_error ERR

# Connection from backend/.env as PG* variables (the password stays out of the command line).
eval "$("${PY}" scripts/db_env.py)"
[ -n "${PGDATABASE:-}" ] || { echo "BLAD: brak DATABASE_URL w backend/.env" >&2; false; }
command -v pg_dump >/dev/null || { echo "BLAD: brak pg_dump (apt install postgresql-client)" >&2; false; }

mkdir -p "${BACKUP_DIR}"

# Retention first: keep copies bounded to 30 days at most, also while new dumps
# keep failing (the alert then tells the owner to fix the backup).
find "${BACKUP_DIR}" -maxdepth 1 -type f -name 'db-*.dump' -mmin "+$((KEEP_DAYS * 1440))" -delete
find "${BACKUP_DIR}" -maxdepth 1 -type f -name 'db-*.dump.partial' -mmin +60 -delete

STAMP="$(date +%Y%m%d-%H%M%S)"
TARGET="${BACKUP_DIR}/db-${STAMP}.dump"
TMP="${TARGET}.partial"
trap 'rm -f "${TMP}"; on_error' ERR

pg_dump --format=custom --no-owner --no-acl --file "${TMP}"
pg_restore --list "${TMP}" >/dev/null   # unreadable archive = failed backup
mv "${TMP}" "${TARGET}"
trap on_error ERR

echo "Kopia: ${TARGET} ($(du -h "${TARGET}" | cut -f1)); w katalogu: $(find "${BACKUP_DIR}" -maxdepth 1 -name 'db-*.dump' | wc -l)"
