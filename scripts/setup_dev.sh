#!/usr/bin/env bash
# =============================================================================
# setup_dev.sh — lokalne środowisko FlatFlow (Windows / Git Bash)
#
#   bash scripts/setup_dev.sh                  przygotuj / zsynchronizuj środowisko
#   bash scripts/setup_dev.sh --update         to samo + aktualizacja paczek, audyt, bramka
#   bash scripts/setup_dev.sh --update-major   jak --update + pytanie [t/N] o każdą
#                                              nowszą wersję główną paczki
#   bash scripts/setup_dev.sh --restore [KAT]  cofnij aktualizację: pliki zależności
#                                              z kopii (domyślnie najnowszej) + synchronizacja
#   PYTHON_LINE=3.15 bash scripts/setup_dev.sh --update   venv od nowa na tej linii Pythona
#
# Zawsze (idempotentnie — można puszczać wielokrotnie):
#   1. Node/npm i pnpm w wersji z frontend/package.json (packageManager)
#   2. baza z backend/.env (DATABASE_URL) — tworzona, jeśli jej nie ma
#   3. backend/.venv (najnowszy dostępny Python >= 3.12 lub PYTHON_LINE); paczki aplikacji
#      dokładnie z requirements-lock.txt (te same wersje co na serwerze, sprawdzane
#      sumami SHA-256) + narzędzia z requirements-dev.txt
#   4. migrate + seed_2026 (idempotentny, gdy komenda jest dostępna)
#   5. frontend: pnpm install --frozen-lockfile
#   6. graf kodu: graphify (uv tool, wersja przypięta), hook pre-commit i sterownik merge
#   7. raport nowszej poprawki / linii (LTS) lokalnego Node i Pythona oraz @types/node
#
# --update (przed krokami 3–5):
#   - frontend: paczki do najnowszej wersji w tej samej wersji głównej (dla 0.x —
#     w tej samej minor) — także gdy wyszła już nowsza wersja główna; pnpm tak samo
#     (packageManager z sumą +sha512 z rejestru npm); potem pnpm audit --fix update dla
#     zależności pośrednich. Nowsze wersje główne tylko w raporcie (decyzja ręczna).
#     Paczki powodujące konflikty peerDependencies są automatycznie pomijane.
#   - backend: requirements-lock.txt od nowa przez uv — najnowsze wersje w zakresach
#     requirements.txt / requirements-prod.txt; narzędzia z requirements-dev.txt
#     w tej samej wersji głównej. Aktualizacje powodujące konflikty zależności
#     (między paczkami aplikacji albo między requirements-dev.txt a lockiem) są
#     pomijane, aby zaktualizować wszystko to, co da się bez konfliktów.
#   - raport nowych wersji głównych paczek (frontend i backend) — do --update-major.
#   - na końcu scripts/audit.sh i scripts/predeploy_check.sh. Zmiany zostają
#     w drzewie roboczym — przejrzyj git diff i zrób commit.
#
# --update-major: wszystko z --update, a dla każdej paczki z nowszą wersją główną
#   pytanie [t/N] (odpowiedzi ze standardowego wejścia; koniec wejścia = nie):
#   frontend — wersja w package.json, backend — zakres w requirements*.txt (~=X.Y)
#   albo pin w requirements-dev.txt. Django tylko do wersji LTS (X.2).
#
# Kopia przed --update / --update-major: .deps-backup/<data>/ (poza gitem, 5 ostatnich):
#   package.json, pnpm-lock.yaml, requirements*.txt, requirements-lock.txt + wersje
#   Node / pnpm / Pythona. --restore kładzie pliki z powrotem i synchronizuje środowisko
#   (pnpm z packageManager, venv na linii Pythona z kopii, paczki z locków).
# =============================================================================
set -uo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND="$REPO_DIR/backend"
FRONTEND="$REPO_DIR/frontend"
GRAPHIFY_VER=0.9.50 # graphifyy (uv tool); another version may build a different graph.json
MODE=sync
case "${1:-}" in
  "") ;;
  --update) MODE=update ;;
  --update-major) MODE=major ;;
  --restore) MODE=restore ;;
  *) echo "Użycie: bash scripts/setup_dev.sh [--update | --update-major | --restore [KATALOG]]"; exit 1 ;;
esac
UPDATE=0
case "$MODE" in update|major) UPDATE=1 ;; esac
CLEANUP_DIRS=()
cleanup_tmp() {
  [ "${#CLEANUP_DIRS[@]}" -gt 0 ] && rm -rf "${CLEANUP_DIRS[@]}" 2>/dev/null || true
}
trap cleanup_tmp EXIT

ok()   { printf '\033[32m[OK]\033[0m %s\n' "$*"; }
info() { printf '\033[36m[..]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[!!]\033[0m %s\n' "$*"; }
die() {
  printf '\033[31m[XX]\033[0m %s\n' "$*"
  # After the backup the dependency files may already be changed: say how to go back.
  [ -n "${BACKUP_DIR:-}" ] && printf '     cofnięcie: bash scripts/setup_dev.sh --restore %s\n' "${BACKUP_DIR##*/}"
  exit 1
}
# Yes/no from stdin, so answers can also be piped in; end of input = no.
ask() {
  local answer=""
  printf '\033[35m[??]\033[0m %s [t/N] ' "$1"
  read -r answer || answer=""
  [ -t 0 ] || echo "${answer}"
  case "$answer" in [tTyY]*) return 0 ;; *) return 1 ;; esac
}

PY="$BACKEND/.venv/Scripts/python.exe"; [ -x "$PY" ] || PY="$BACKEND/.venv/bin/python"
venv_ok() { [ -x "$PY" ] && "$PY" -c "import sys" >/dev/null 2>&1; }
# Corepack reads packageManager from cwd; checking in $FRONTEND avoids falling back to
# Corepack's default when a root package.json exists without packageManager.
export COREPACK_ENABLE_DOWNLOAD_PROMPT=0
pnpm_version() {
  command -v pnpm >/dev/null 2>&1 || return 1
  (cd "$FRONTEND" && pnpm -v 2>/dev/null | tr -d '\r')
}

# -----------------------------------------------------------------------------
# 0. Kopia plików zależności (--update*) / przywrócenie kopii (--restore)
# -----------------------------------------------------------------------------
BACKUP_ROOT="$REPO_DIR/.deps-backup"
DEP_FILES=(frontend/package.json frontend/pnpm-lock.yaml backend/requirements.txt
  backend/requirements-prod.txt backend/requirements-dev.txt backend/requirements-lock.txt)
# $1 = target dir: the dependency files + runtime versions (versions.txt last, so its
# presence marks a complete copy; --restore rebuilds the venv on its Python line).
snapshot() {
  for f in "${DEP_FILES[@]}"; do
    mkdir -p "$1/$(dirname "$f")" && cp "$REPO_DIR/$f" "$1/$f" || die "Kopia $f nie powiodła się."
  done
  {
    echo "node=$(node -v 2>/dev/null)"
    echo "pnpm=$(pnpm_version || true)"
    if venv_ok; then echo "python=$("$PY" -c 'import platform; print(platform.python_version())' | tr -d '\r')"; fi
  } >"$1/versions.txt"
}
# Dated copies only ("pre-restore" is not one of them), oldest first.
dated_backups() { ls -1d "$BACKUP_ROOT"/[0-9]*/ 2>/dev/null | sort; }
if [ "$UPDATE" = 1 ]; then
  LATEST="$(dated_backups | tail -n1)"; LATEST="${LATEST%/}"
  SAME=0
  if [ -n "$LATEST" ]; then
    SAME=1
    for f in "${DEP_FILES[@]}"; do cmp -s "$REPO_DIR/$f" "$LATEST/$f" || SAME=0; done
  fi
  if [ "$SAME" = 1 ]; then
    # Unchanged since the last copy (e.g. after a failed run): reuse it rather than
    # push an older, different copy out of the rotation.
    BACKUP_DIR="$LATEST"
  else
    NEW_BACKUP="$BACKUP_ROOT/$(date +%Y%m%d-%H%M%S)"
    snapshot "$NEW_BACKUP"
    BACKUP_DIR="$NEW_BACKUP"   # set once complete: die() points --restore at it
    dated_backups | head -n -5 | while read -r old; do rm -rf "$old"; done
  fi
  ok "Kopia przed aktualizacją: ${BACKUP_DIR#"$REPO_DIR"/} (cofnięcie: bash scripts/setup_dev.sh --restore)"
fi
if [ "$MODE" = restore ]; then
  SRC="${2:-}"
  if [ -z "$SRC" ]; then SRC="$(dated_backups | tail -n1)"
  elif [ ! -d "$SRC" ]; then SRC="$BACKUP_ROOT/$SRC"; fi
  SRC="${SRC%/}"
  [ -n "$SRC" ] && [ -f "$SRC/versions.txt" ] \
    || die "Brak kopii do przywrócenia (szukam w ${BACKUP_ROOT#"$REPO_DIR"/}/<data>/ — tworzy ją --update / --update-major)."
  for f in "${DEP_FILES[@]}"; do
    [ -f "$SRC/$f" ] || die "W kopii brak $f — nic nie zmieniono."
  done
  # The current files first, so the restore itself can be undone (--restore pre-restore).
  if [ "${SRC##*/}" != pre-restore ]; then
    rm -rf "$BACKUP_ROOT/pre-restore"
    snapshot "$BACKUP_ROOT/pre-restore"
    ok "Bieżące pliki zależności zapisane w ${BACKUP_ROOT#"$REPO_DIR"/}/pre-restore (cofnięcie: bash scripts/setup_dev.sh --restore pre-restore)"
  fi
  for f in "${DEP_FILES[@]}"; do
    cp "$SRC/$f" "$REPO_DIR/$f" || die "Przywrócenie $f nie powiodło się."
  done
  ok "Przywrócono pliki zależności z ${SRC#"$REPO_DIR"/}"
  BACKUP_PY="$(sed -n 's/^python=//p' "$SRC/versions.txt" | tr -d '\r')"
  BACKUP_NODE="$(sed -n 's/^node=//p' "$SRC/versions.txt" | tr -d '\r')"
  # The venv goes back to the backup's Python line (step 3), unless PYTHON_LINE says otherwise.
  [ -n "$BACKUP_PY" ] && PYTHON_LINE="${PYTHON_LINE:-${BACKUP_PY%.*}}"
fi

# -----------------------------------------------------------------------------
# 1. Node / npm / pnpm
# -----------------------------------------------------------------------------
command -v node >/dev/null 2>&1 || die "Brak Node.js w PATH — zainstaluj Node LTS (nodejs.org) i uruchom ponownie."
command -v npm  >/dev/null 2>&1 || die "Brak npm w PATH."
ok "Node $(node -v), npm $(npm -v | tr -d '\r')"
pnpm_wanted() { sed -n 's/.*"packageManager": *"pnpm@\([0-9][0-9.]*\).*/\1/p' "$FRONTEND/package.json"; }
PNPM_VER="$(pnpm_wanted)"
[ -n "$PNPM_VER" ] || die "Brak \"packageManager\": \"pnpm@…\" w frontend/package.json."
if [ "$(pnpm_version || true)" = "$PNPM_VER" ]; then
  ok "pnpm $PNPM_VER"
else
  info "Instaluję pnpm@$PNPM_VER…"
  npm install -g --no-fund --no-audit "pnpm@$PNPM_VER" || die "Instalacja pnpm nie powiodła się."
  hash -r
  GOT_PNPM="$(pnpm_version || true)"
  if [ "$GOT_PNPM" = "$PNPM_VER" ]; then
    ok "pnpm $GOT_PNPM"
  else
    warn "Zainstalowano pnpm@$PNPM_VER (npm), ale w PATH wygrywa pnpm ${GOT_PNPM:-?} ($(command -v pnpm || echo brak))"
  fi
fi

# -----------------------------------------------------------------------------
# 2. Baza danych (z backend/.env -> DATABASE_URL)
# -----------------------------------------------------------------------------
[ -f "$BACKEND/.env" ] || die "Brak backend/.env (skopiuj z backend/.env.example i uzupełnij DATABASE_URL)."
PG_BIN="${PG_BIN:-}"
if [ -z "$PG_BIN" ]; then
  for base in "/c/Program Files/PostgreSQL" "/d/Program Files/PostgreSQL" "/d/PostgreSQL" "/c/PostgreSQL"; do
    [ -d "$base" ] || continue
    cand="$(ls -1d "$base"/*/bin 2>/dev/null | sort -V | tail -n1)"
    if [ -n "$cand" ] && [ -x "$cand/psql.exe" ]; then PG_BIN="$cand"; fi
  done
fi
if [ -z "$PG_BIN" ] && command -v psql >/dev/null 2>&1; then PG_BIN="$(dirname "$(command -v psql)")"; fi
[ -n "$PG_BIN" ] || die "Nie znalazłem psql. Podaj ścieżkę: PG_BIN='/c/Program Files/PostgreSQL/18/bin' bash scripts/setup_dev.sh"
PSQL_EXE="$PG_BIN/psql"; [ -x "$PSQL_EXE.exe" ] && PSQL_EXE="$PSQL_EXE.exe"

DB_URL="$(grep -E '^DATABASE_URL=' "$BACKEND/.env" | tail -n1 | cut -d= -f2- | tr -d '\r')"
[ -n "$DB_URL" ] || die "Brak DATABASE_URL w backend/.env."
rest="${DB_URL#*://}"; rest="${rest%%\?*}"
# Split on the last "@" and decode %XX in the password, like django-environ does.
creds="${rest%@*}"; hostpart="${rest##*@}"
DB_USER="${creds%%:*}"; DB_PASS="${creds#*:}"
hex='\x'; DB_PASS="$(printf '%b' "${DB_PASS//%/$hex}")"
hostport="${hostpart%%/*}"; DB_NAME="${hostpart#*/}"
DB_HOST="${hostport%%:*}"; DB_PORT="${hostport#*:}"
[ "$DB_PORT" = "$hostport" ] && DB_PORT=5432
export PGPASSWORD="$DB_PASS"
PSQL=("$PSQL_EXE" -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -v ON_ERROR_STOP=1)
"${PSQL[@]}" -d postgres -tAc "SELECT 1;" >/dev/null \
  || die "Brak połączenia z PostgreSQL $DB_USER@$DB_HOST:$DB_PORT — czy serwer działa i DATABASE_URL jest dobry?"
if [ "$("${PSQL[@]}" -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='$DB_NAME'" | tr -d '\r')" = "1" ]; then
  ok "Baza '$DB_NAME' ($DB_HOST:$DB_PORT)"
else
  "${PSQL[@]}" -d postgres -c "CREATE DATABASE \"$DB_NAME\" ENCODING 'UTF8' TEMPLATE template0;" \
    || die "Nie udało się utworzyć bazy '$DB_NAME'."
  ok "Utworzono bazę '$DB_NAME'"
fi
unset PGPASSWORD

# -----------------------------------------------------------------------------
# 3. backend/.venv
# -----------------------------------------------------------------------------
# PYTHON_LINE (e.g. 3.15): force that exact line (also used by --restore).
# Without it, pick the newest installed Python >= 3.12 and upgrade .venv if needed.
WANT_LINE="${PYTHON_LINE:-}"
pick_python() {
  local want="$WANT_LINE"
  local venv_dir="$BACKEND/.venv"
  local cands=() seen=""

  _add_cand() {
    local p="$1"
    [ -n "$p" ] || return 0
    if command -v cygpath >/dev/null 2>&1; then
      case "$p" in [A-Za-z]:\\*|[A-Za-z]:/*) p="$(cygpath -u "$p" 2>/dev/null || echo "$p")" ;; esac
    fi
    case "$p" in "$venv_dir"/*|*/Microsoft/WindowsApps|*/Microsoft/WindowsApps/*) return 0 ;; esac
    [ -x "$p" ] || return 0
    case $'\n'"$seen"$'\n' in *$'\n'"$p"$'\n'*) return 0 ;; esac
    seen+="$p"$'\n'
    cands+=("$p")
  }

  local p dir
  if command -v py >/dev/null 2>&1; then
    if [ -n "$want" ]; then
      p="$(py -"$want" -c 'import sys; print(sys.executable)' 2>/dev/null | tr -d '\r' || true)"
      _add_cand "$p"
    else
      while IFS= read -r p; do
        _add_cand "$p"
      done <<<"$(py -0p 2>/dev/null | tr -d '\r' | sed -n 's/^[[:space:]]*-[^[:space:]]*[[:space:]]*\(\*[[:space:]]*\)\{0,1\}\([A-Za-z]:[\\/].*\)$/\2/p' || true)"
    fi
  fi

  if [ -n "${LOCALAPPDATA:-}" ]; then
    local local_app
    local_app="$(cygpath -u "$LOCALAPPDATA" 2>/dev/null || echo "$LOCALAPPDATA")"
    for p in "$local_app"/Programs/Python/Python*/python.exe "$local_app"/Python/pythoncore-*/python.exe; do
      _add_cand "$p"
    done
  fi
  for p in "/c/Program Files"/Python*/python.exe "/c/Python"*/python.exe; do
    _add_cand "$p"
  done

  local _path_dirs=()
  IFS=: read -ra _path_dirs <<<"$PATH"
  for dir in "${_path_dirs[@]}"; do
    [ -n "$dir" ] && [ -d "$dir" ] || continue
    case "$dir" in "$venv_dir"*|*/Microsoft/WindowsApps|*/Microsoft/WindowsApps/*) continue ;; esac
    for p in "$dir"/python3.[0-9]* "$dir"/python3 "$dir"/python3.exe "$dir"/python "$dir"/python.exe; do
      [[ "${p##*/}" =~ ^python(3(\.[0-9]+)?)?(\.exe)?$ ]] || continue
      _add_cand "$p"
    done
  done

  [ "${#cands[@]}" -gt 0 ] || return 1
  local best_line="" line_out
  for p in "${cands[@]}"; do
    line_out="$("$p" -c '
import sys
v = sys.version_info
if sys.prefix != sys.base_prefix:
    sys.exit(1)
want = sys.argv[1]
if want:
    if f"{v[0]}.{v[1]}" != want:
        sys.exit(1)
elif v < (3, 12):
    sys.exit(1)
rel = 1 if v[3] == "final" else 0
print(f"{rel:01d}.{v[0]:04d}.{v[1]:04d}.{v[2]:04d}\t{sys.executable}")
' "$want" 2>/dev/null | tr -d '\r' || true)"
    [ -n "$line_out" ] || continue
    if [ -z "$best_line" ] || [[ "${line_out%%$'\t'*}" > "${best_line%%$'\t'*}" ]]; then
      best_line="$line_out"
    fi
  done
  [ -n "$best_line" ] || return 1
  local chosen="${best_line#*$'\t'}"
  if command -v cygpath >/dev/null 2>&1; then
    chosen="$(cygpath -u "$chosen" 2>/dev/null || echo "$chosen")"
  fi
  echo "$chosen"
}
if [ -n "$WANT_LINE" ]; then
  BASE_PY="$(pick_python)" || die "Nie znalazłem Pythona $WANT_LINE — winget install Python.Python.$WANT_LINE (backend/.venv bez zmian)."
else
  BASE_PY="$(pick_python)" || die "Nie znalazłem Pythona >= 3.12 (ani 'py', ani 'python'). Zainstaluj go (python.org) i uruchom ponownie."
fi
BASE_LINE="$("$BASE_PY" -c 'import sys; print("%d.%d" % sys.version_info[:2])' | tr -d '\r')"
if venv_ok; then
  CUR_LINE="$("$PY" -c 'import sys; print("%d.%d" % sys.version_info[:2])' | tr -d '\r')"
  if [ -n "$WANT_LINE" ] && [ "$CUR_LINE" != "$WANT_LINE" ]; then
    warn "backend/.venv nie jest na Pythonie $WANT_LINE — usuwam i tworzę od nowa"
    rm -rf "$BACKEND/.venv" || die "Nie udało się usunąć .venv (zamknij VS Code / procesy Pythona)."
  elif [ -z "$WANT_LINE" ] && [ "$CUR_LINE" != "$BASE_LINE" ] \
    && "$BASE_PY" -c "import sys; sys.exit(0 if tuple(map(int, sys.argv[1].split('.'))) > tuple(map(int, sys.argv[2].split('.'))) else 1)" "$BASE_LINE" "$CUR_LINE" 2>/dev/null; then
    warn "backend/.venv jest na Pythonie $CUR_LINE, dostępny nowszy $BASE_LINE — usuwam i tworzę od nowa"
    rm -rf "$BACKEND/.venv" || die "Nie udało się usunąć .venv (zamknij VS Code / procesy Pythona)."
  fi
fi
if ! venv_ok; then
  if [ -d "$BACKEND/.venv" ]; then
    warn "backend/.venv nie startuje (brak bazowego Pythona) — usuwam i tworzę od nowa"
    rm -rf "$BACKEND/.venv" || die "Nie udało się usunąć .venv (zamknij VS Code / procesy Pythona)."
  fi
  info "Tworzę backend/.venv z: $BASE_PY ($("$BASE_PY" --version 2>&1))"
  (cd "$BACKEND" && "$BASE_PY" -m venv .venv) || die "Nie udało się utworzyć venv."
  PY="$BACKEND/.venv/Scripts/python.exe"; [ -x "$PY" ] || PY="$BACKEND/.venv/bin/python"
fi
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
PY_LINE="$("$PY" -c 'import sys; sys.stdout.write("%d.%d" % sys.version_info[:2])')"
ok "venv: $("$PY" -V 2>&1 | tr -d '\r')"

# -----------------------------------------------------------------------------
# --update: nowsze wersje paczek (frontend, lock backendu, narzędzia dev)
# -----------------------------------------------------------------------------
if [ "$UPDATE" = 1 ]; then
  command -v uv >/dev/null 2>&1 || die "--update potrzebuje uv (winget install astral-sh.uv)."

  info "Frontend: paczki w tej samej wersji głównej…"
  cd "$FRONTEND" || die "Brak katalogu frontend"
  OUTDATED="$(pnpm outdated --format json 2>/dev/null </dev/null)"; rc=$?
  # Exit 1 only means "something is outdated"; anything else, or no JSON, is an error.
  if [ "$rc" -gt 1 ] || { [ "$rc" = 1 ] && [ -z "$OUTDATED" ]; }; then
    die "pnpm outdated nie powiódł się (sieć / rejestr?)."
  fi
  [ -n "$OUTDATED" ] || OUTDATED='{}'
  # Plan updates without touching package.json yet; conflict filtering applies only
  # compatible upgrades later.
  PLAN="$(OUTDATED_JSON="$OUTDATED" node - <<'JS'
const fs = require('node:fs')
const rows = JSON.parse(process.env.OUTDATED_JSON)
const pkg = JSON.parse(fs.readFileSync('package.json', 'utf8'))
const parts = (v) => v.split('.').map(Number)
const sameLine = (cur, v) => {
  const [a0, a1] = parts(cur)
  const [b0, b1] = parts(v)
  return a0 === 0 ? b0 === 0 && a1 === b1 : a0 === b0
}
const newer = (a, b) => {
  const [x, y] = [parts(a), parts(b)]
  for (let i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] > y[i]
  return false
}
const registry = async (path, headers = {}) => {
  const res = await fetch(`https://registry.npmjs.org/${path}`, { headers })
  if (!res.ok) throw new Error(`rejestr npm: ${path} -> HTTP ${res.status}`)
  return res.json()
}
;(async () => {
  for (const [name, row] of Object.entries(rows)) {
    const depType = row.dependencyType
      || (pkg.dependencies && name in pkg.dependencies ? 'dependencies'
        : pkg.devDependencies && name in pkg.devDependencies ? 'devDependencies' : 'packageManager')
    if (!sameLine(row.current, row.latest)) console.log(`MAJOR\t${name}\t${depType}\t${row.current}\t${row.latest}`)
    const { versions } = await registry(name.replace('/', '%2f'), {
      accept: 'application/vnd.npm.install-v1+json',
    })
    const best = Object.keys(versions)
      .filter((v) => /^\d+\.\d+\.\d+$/.test(v) && sameLine(row.current, v))
      .reduce((a, b) => (newer(b, a) ? b : a), row.current)
    if (!newer(best, row.current)) continue
    if (name === 'pnpm') {
      console.log(`PNPM\t${row.current}\t${best}`)
      continue
    }
    const section = pkg[depType]
    if (!section || !(name in section)) throw new Error(`${name}: brak w ${depType}`)
    console.log(`BUMP\t${name}\t${depType}\t${row.current}\t${best}`)
  }
})().catch((err) => {
  console.error(err.message)
  process.exit(1)
})
JS
)" || die "Wyliczenie aktualizacji frontendu nie powiodło się."
  BUMPED=(); MAJOR=(); MAJOR_LEFT=(); SKIPPED_ALL=()
  FE_CANDS=(); PNPM_OLD=""; PNPM_NEW=""; PNPM_IS_MAJOR=0
  while IFS=$'\t' read -r kind a b c d; do
    case "$kind" in
      BUMP) FE_CANDS+=("$a"$'\t'"$b"$'\t'"$c"$'\t'"$d"$'\tminor') ;;
      MAJOR) MAJOR+=("$a"$'\t'"$b"$'\t'"$c"$'\t'"$d") ;;
      PNPM) PNPM_OLD="$a"; PNPM_NEW="$b" ;;
    esac
  done <<<"$(tr -d '\r' <<<"$PLAN")"
  if [ "${#MAJOR[@]}" -gt 0 ]; then
    for row in "${MAJOR[@]}"; do
      IFS=$'\t' read -r name depType current newest <<<"$row"
      if [ "$MODE" = major ] && ask "Frontend: $name $current → $newest (nowa wersja główna) — podbić?"; then
        if [ "$name" = pnpm ]; then
          PNPM_OLD="$current"
          PNPM_NEW="$newest"
          PNPM_IS_MAJOR=1
        else
          FE_CANDS+=("$name"$'\t'"$depType"$'\t'"$current"$'\t'"$newest"$'\tmajor')
        fi
      else
        MAJOR_LEFT+=("$name $current → $newest")
      fi
    done
  fi
  if [ -n "$PNPM_NEW" ]; then
    PNPM_TARGET="$PNPM_NEW" node - <<'JS' || die "Aktualizacja packageManager (pnpm) nie powiodła się."
const fs = require('node:fs')
const pkg = JSON.parse(fs.readFileSync('package.json', 'utf8'))
;(async () => {
  const version = process.env.PNPM_TARGET
  const res = await fetch(`https://registry.npmjs.org/pnpm/${version}`)
  if (!res.ok) throw new Error(`rejestr npm: pnpm/${version} -> HTTP ${res.status}`)
  const { dist } = await res.json()
  const hex = Buffer.from(dist.integrity.replace(/^sha512-/, ''), 'base64').toString('hex')
  pkg.packageManager = `pnpm@${version}+sha512.${hex}`
  fs.writeFileSync('package.json', JSON.stringify(pkg, null, 2) + '\n')
})().catch((err) => {
  console.error(err.message)
  process.exit(1)
})
JS
    # packageManager decides the pnpm version everywhere (here and in the gate).
    npm install -g --no-fund --no-audit "pnpm@$PNPM_NEW" </dev/null || die "Instalacja pnpm@$PNPM_NEW nie powiodła się."
    hash -r
    ok "pnpm $PNPM_NEW (packageManager)"
    if [ "$PNPM_IS_MAJOR" = 1 ]; then
      BUMPED+=("pnpm → $PNPM_NEW (wersja główna)")
    else
      BUMPED+=("pnpm $PNPM_OLD → $PNPM_NEW")
    fi
  fi

  fe_apply_cands() {
    local joined=""
    [ "$#" -gt 0 ] && joined="$(printf '%s\n' "$@")"
    FE_CANDS_STR="$joined" node - <<'JS'
const fs = require('node:fs')
const pkg = JSON.parse(fs.readFileSync('package.json', 'utf8'))
for (const line of (process.env.FE_CANDS_STR || '').split('\n').filter(Boolean)) {
  const [name, depType, , newest] = line.split('\t')
  const section = pkg[depType]
    || [pkg.dependencies, pkg.devDependencies].find((s) => s && name in s)
  if (!section || !(name in section)) throw new Error(`${name}: brak w package.json`)
  section[name] = (/^[\^~]/.exec(section[name])?.[0] ?? '') + newest
}
fs.writeFileSync('package.json', JSON.stringify(pkg, null, 2) + '\n')
JS
  }

  # Compare baseline vs current pnpm peers JSON and identify the single best candidate to drop.
  fe_check_peers_diff() {
    node - <<'JS'
const parseJson = (raw) => {
  const idx = (raw || '').indexOf('{')
  return idx >= 0 ? JSON.parse(raw.slice(idx)) : {}
}
const extract = (data) => {
  const out = []
  for (const [ws, block] of Object.entries(data)) {
    if (!block || typeof block !== 'object') continue
    for (const [peer, items] of Object.entries(block.bad || {})) {
      for (const item of items || []) {
        const parents = (item.parents || []).map((p) => p.name)
        const top = item.parents?.[0]
        const who = top ? `${top.name}@${top.version}` : ws
        out.push({
          sig: `bad:${ws}:${peer}:${parents.join('>')}:${item.wantedRange || ''}:${item.foundVersion || ''}`,
          direct: peer,
          parents,
          reason: `konflikt peerDependencies: ${who} wymaga ${peer} ${item.wantedRange || ''} (jest ${item.foundVersion || '?'})`.trim(),
        })
      }
    }
    for (const [peer, items] of Object.entries(block.missing || {})) {
      for (const item of items || []) {
        const parents = (item.parents || []).map((p) => p.name)
        const top = item.parents?.[0]
        const who = top ? `${top.name}@${top.version}` : ws
        out.push({
          sig: `missing:${ws}:${peer}:${parents.join('>')}:${item.wantedRange || ''}`,
          direct: peer,
          parents,
          reason: `brakująca peerDependency: ${who} wymaga ${peer} ${item.wantedRange || ''}`.trim(),
        })
      }
    }
    for (const item of block.conflicts || []) {
      const names = typeof item === 'string' ? [item] : [item?.name, item?.pkg].filter(Boolean)
      out.push({
        sig: `conflict:${ws}:${JSON.stringify(item)}`,
        direct: names[0] || '',
        parents: names.slice(1),
        reason: `konflikt peerDependencies: ${names.join(', ') || 'niezgodne wersje'}`,
      })
    }
  }
  return out
}
const baseSigs = new Set(extract(parseJson(process.env.FE_BASE_PEERS)).map((i) => i.sig))
const issues = extract(parseJson(process.env.FE_CUR_PEERS)).filter((i) => !baseSigs.has(i.sig))
if (issues.length === 0) {
  console.log('OK')
  process.exit(0)
}
const cands = (process.env.FE_CANDS_STR || '').split('\n').filter(Boolean).map((line, idx) => {
  const [name, , , , kind] = line.split('\t')
  return { idx, name, kind }
})
let best = null
for (const c of cands) {
  let score = 0
  let firstReason = ''
  for (const issue of issues) {
    if (issue.direct === c.name) {
      score += 100
      if (!firstReason) firstReason = issue.reason
    } else if (issue.parents.includes(c.name)) {
      score += 20
      if (!firstReason) firstReason = issue.reason
    }
  }
  if (score === 0) continue
  if (c.kind === 'major') score += 50
  if (!best || score > best.score) best = { idx: c.idx, score, reason: firstReason }
}
if (best) {
  console.log(`SUSPECT\t${best.idx}\t${best.reason}`)
} else {
  console.log(`NONE\t${issues.length}\t${issues[0].reason}`)
}
JS
  }

  # Snapshot package.json + pnpm-lock.yaml and evaluate a candidate array via --lockfile-only.
  # Sets FE_PROBE_STATUS ("ok" | "peers" | "install"), FE_PROBE_SUSPECT, FE_PROBE_COUNT, FE_PROBE_REASON.
  fe_probe() {
    local snap="$1"; shift
    cp "$snap/package.json" "$snap/pnpm-lock.yaml" . || die "Przywrócenie stanu tymczasowego frontendu nie powiodło się."
    fe_apply_cands "$@" || die "Zapis tymczasowego package.json nie powiódł się."
    local inst_out=""
    if ! inst_out="$(pnpm install --no-frozen-lockfile --lockfile-only 2>&1 </dev/null)"; then
      if printf '%s' "$inst_out" | grep -Eqi 'ERR_PNPM_FETCH|ECONNREFUSED|ENOTFOUND|ETIMEDOUT|error sending request|dns error'; then
        cp "$snap/package.json" "$snap/pnpm-lock.yaml" . || true
        die "pnpm install nie powiódł się (sieć / rejestr?)."
      fi
      FE_PROBE_STATUS="install"
      FE_PROBE_SUSPECT=""
      FE_PROBE_COUNT=999999
      FE_PROBE_REASON="$(printf '%s\n' "$inst_out" | grep -m1 -E 'ERR_PNPM|×|╰─▶' | tr -d '\r' | sed 's/^[[:space:]]*//')"
      [ -n "$FE_PROBE_REASON" ] || FE_PROBE_REASON="konflikt zależności w pnpm install"
      return 0
    fi
    local cur_peers=""
    cur_peers="$(pnpm peers check --lockfile-only --json 2>/dev/null </dev/null || true)"
    local joined=""
    [ "$#" -gt 0 ] && joined="$(printf '%s\n' "$@")"
    local verdict=""
    verdict="$(FE_BASE_PEERS="$FE_BASE_PEERS" FE_CUR_PEERS="$cur_peers" FE_CANDS_STR="$joined" fe_check_peers_diff | tr -d '\r')"
    local tag a b
    IFS=$'\t' read -r tag a b <<<"$verdict"
    case "$tag" in
      OK)
        FE_PROBE_STATUS="ok"
        FE_PROBE_SUSPECT=""
        FE_PROBE_COUNT=0
        FE_PROBE_REASON=""
        ;;
      SUSPECT)
        FE_PROBE_STATUS="peers"
        FE_PROBE_SUSPECT="$a"
        FE_PROBE_COUNT=1
        FE_PROBE_REASON="$b"
        ;;
      *)
        FE_PROBE_STATUS="peers"
        FE_PROBE_SUSPECT=""
        FE_PROBE_COUNT="${a:-1}"
        FE_PROBE_REASON="${b:-konflikt peerDependencies}"
        ;;
    esac
  }

  FE_ACTIVE=()
  FE_SKIPPED=()
  if [ "${#FE_CANDS[@]}" -gt 0 ]; then
    FE_SNAP="$(mktemp -d)"
    CLEANUP_DIRS+=("$FE_SNAP")
    cp package.json pnpm-lock.yaml "$FE_SNAP/" || die "Kopia tymczasowa frontendu nie powiodła się."
    FE_BASE_PEERS="$(pnpm peers check --lockfile-only --json 2>/dev/null </dev/null || true)"
    FE_ACTIVE=("${FE_CANDS[@]}")
    while [ "${#FE_ACTIVE[@]}" -gt 0 ]; do
      fe_probe "$FE_SNAP" "${FE_ACTIVE[@]}"
      [ "$FE_PROBE_STATUS" = ok ] && break
      drop_idx=""
      drop_reason="$FE_PROBE_REASON"
      if [ "$FE_PROBE_STATUS" = peers ] && [ -n "$FE_PROBE_SUSPECT" ]; then
        drop_idx="$FE_PROBE_SUSPECT"
      else
        # Leave-one-out fallback (major candidates first, then minor) when pnpm install failed or no suspect matched.
        order=()
        for ((i=${#FE_ACTIVE[@]}-1; i>=0; i--)); do
          [[ "${FE_ACTIVE[$i]}" == *$'\tmajor' ]] && order+=("$i")
        done
        for ((i=${#FE_ACTIVE[@]}-1; i>=0; i--)); do
          [[ "${FE_ACTIVE[$i]}" != *$'\tmajor' ]] && order+=("$i")
        done
        best_idx=""
        best_count="$FE_PROBE_COUNT"
        best_reason="$FE_PROBE_REASON"
        for i in "${order[@]}"; do
          trial=()
          for ((j=0; j<${#FE_ACTIVE[@]}; j++)); do
            [ "$j" = "$i" ] || trial+=("${FE_ACTIVE[$j]}")
          done
          if [ "${#trial[@]}" -gt 0 ]; then
            fe_probe "$FE_SNAP" "${trial[@]}"
          else
            fe_probe "$FE_SNAP"
          fi
          if [ "$FE_PROBE_STATUS" = ok ]; then
            drop_idx="$i"
            break
          fi
          if [ "$FE_PROBE_COUNT" -lt "$best_count" ]; then
            best_count="$FE_PROBE_COUNT"
            best_idx="$i"
          fi
        done
        [ -n "$drop_idx" ] || drop_idx="$best_idx"
        [ -n "$drop_idx" ] || drop_idx="${order[0]}"
        drop_reason="${best_reason:-konflikt zależności}"
      fi
      FE_SKIPPED+=("${FE_ACTIVE[$drop_idx]}"$'\t'"$drop_reason")
      next_active=()
      for ((j=0; j<${#FE_ACTIVE[@]}; j++)); do
        [ "$j" = "$drop_idx" ] || next_active+=("${FE_ACTIVE[$j]}")
      done
      FE_ACTIVE=()
      [ "${#next_active[@]}" -gt 0 ] && FE_ACTIVE=("${next_active[@]}")
    done
    if [ "${#FE_ACTIVE[@]}" -eq 0 ]; then
      cp "$FE_SNAP/package.json" "$FE_SNAP/pnpm-lock.yaml" . || die "Przywrócenie stanu frontendu nie powiodło się."
    fi
  fi

  if [ "${#FE_SKIPPED[@]}" -gt 0 ]; then
    for row in "${FE_SKIPPED[@]}"; do
      IFS=$'\t' read -r name depType current newest kind reason <<<"$row"
      warn "Pomijam frontend: $name $current → $newest ($reason)"
      SKIPPED_ALL+=("frontend: $name $current → $newest ($reason)")
      [ "$kind" = major ] && MAJOR_LEFT+=("$name $current → $newest (konflikt — pominięto)")
    done
  fi
  if [ "${#FE_ACTIVE[@]}" -gt 0 ]; then
    for row in "${FE_ACTIVE[@]}"; do
      IFS=$'\t' read -r name depType current newest kind <<<"$row"
      if [ "$kind" = major ]; then
        BUMPED+=("$name $current → $newest (wersja główna)")
      else
        BUMPED+=("$name $current → $newest")
      fi
    done
  fi

  # A new pnpm may rewrite the lock even with no package bumped.
  if [ "${#FE_ACTIVE[@]}" -gt 0 ] || [ -n "$PNPM_NEW" ]; then
    pnpm install --no-frozen-lockfile </dev/null || die "pnpm install po podbiciu wersji nie powiódł się."
    ok "Zaktualizowano:"; printf '      %s\n' "${BUMPED[@]}"
  else
    ok "Frontend: brak nowszych wersji do bezpiecznej aktualizacji"
  fi
  info "Frontend: zależności pośrednie z podatnościami (pnpm audit --fix update)…"
  AUDIT_FIX="$(pnpm audit --fix update 2>&1 </dev/null)" \
    || warn "pnpm audit --fix update: zostały podatności, których nie usunie aktualizacja w zakresach (niżej; blokują tylko te z --prod — audit.sh)."
  tail -n 3 <<<"$AUDIT_FIX"

  cd "$BACKEND" || die "Brak katalogu backend"
  uv pip install --python "$PY" --quiet packaging || die "Instalacja packaging nie powiodła się."
  info "Backend: narzędzia z requirements-dev.txt w tej samej wersji głównej, nowe wersje główne…"
  # Plan backend updates without writing files yet; conflict filtering applies compatible ones below.
  BE_PLAN="$("$PY" - <<'PYEOF'
import json
import pathlib
import platform
import re
import urllib.request

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

PYTHON = Version(platform.python_version())
LTS_ONLY = {"django"}
SPEC = re.compile(r"^(?P<name>[A-Za-z0-9][A-Za-z0-9_.-]*)(?P<extras>\[[^\]]*\])?(?P<spec>(?:~=|==)[^\s;#]+)")


def line_of(version: Version) -> tuple[int, ...]:
    return version.release[:2] if version.major == 0 else version.release[:1]


def releases(name: str) -> list[Version]:
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/json", timeout=30) as resp:
        data = json.load(resp)["releases"]
    found = []
    for raw, files in data.items():
        try:
            version = Version(raw)
        except InvalidVersion:
            continue
        if version.is_prerelease or not files or all(f.get("yanked") for f in files):
            continue
        needs = next((f["requires_python"] for f in files if f.get("requires_python")), None)
        try:
            if needs and not SpecifierSet(needs).contains(PYTHON):
                continue
        except InvalidSpecifier:
            pass
        found.append(version)
    if canonicalize_name(name) in LTS_ONLY:
        found = [v for v in found if v.release[1:2] == (2,)]
    return found


for name in ("requirements.txt", "requirements-prod.txt", "requirements-dev.txt"):
    path = pathlib.Path(name)
    for line in path.read_text(encoding="utf-8").splitlines():
        m = SPEC.match(line)
        if not m:
            continue
        spec = m["spec"]
        current = Version(spec[2:])
        available = releases(m["name"])
        if spec.startswith("=="):
            best = max((v for v in available if line_of(v) == line_of(current)), default=current)
            if best > current:
                print(f"BUMP\t{name}\t{m['name']}\t{spec}\t=={best}\t{current}\t{best}")
                spec, current = f"=={best}", best
        newest = max(available, default=current)
        if newest > current and line_of(newest) != line_of(current):
            wanted = f"=={newest}" if spec.startswith("==") else f"~={newest.major}.{newest.minor}"
            if not SpecifierSet(spec).contains(newest):
                print(f"MAJOR\t{name}\t{m['name']}\t{spec}\t{wanted}")
PYEOF
)" || die "Sprawdzenie wersji paczek backendu nie powiodło się (sieć / PyPI?)."
  BE_APP_CANDS=(); BE_DEV_CANDS=(); BE_MAJOR=()
  while IFS=$'\t' read -r kind file pkg spec wanted old_d new_d; do
    case "$kind" in
      BUMP)
        row="$file"$'\t'"$pkg"$'\t'"$spec"$'\t'"$wanted"$'\tminor\t'"$old_d"$'\t'"$new_d"
        if [ "$file" = "requirements-dev.txt" ]; then BE_DEV_CANDS+=("$row"); else BE_APP_CANDS+=("$row"); fi
        ;;
      MAJOR) BE_MAJOR+=("$file"$'\t'"$pkg"$'\t'"$spec"$'\t'"$wanted") ;;
    esac
  done <<<"$(tr -d '\r' <<<"$BE_PLAN")"
  if [ "${#BE_MAJOR[@]}" -gt 0 ]; then
    for row in "${BE_MAJOR[@]}"; do
      IFS=$'\t' read -r file name spec wanted <<<"$row"
      if [ "$MODE" = major ] && ask "Backend: $name $spec → $wanted ($file, nowa wersja główna) — podbić?"; then
        cand="$file"$'\t'"$name"$'\t'"$spec"$'\t'"$wanted"$'\tmajor\t'"$spec"$'\t'"$wanted"
        if [ "$file" = "requirements-dev.txt" ]; then BE_DEV_CANDS+=("$cand"); else BE_APP_CANDS+=("$cand"); fi
      else
        MAJOR_LEFT+=("$name $spec → $wanted (backend, $file)")
      fi
    done
  fi

  be_apply_specs() {
    local joined=""
    [ "$#" -gt 0 ] && joined="$(printf '%s\n' "$@")"
    BE_CANDS_STR="$joined" "$PY" - <<'PYEOF'
import os
import pathlib
import re

SPEC = re.compile(r"^(?P<name>[A-Za-z0-9][A-Za-z0-9_.-]*)(?P<extras>\[[^\]]*\])?(?P<spec>(?:~=|==)[^\s;#]+)")
by_file = {}
for row in filter(None, os.environ.get("BE_CANDS_STR", "").splitlines()):
    file, package, spec, wanted, *_ = row.split("\t")
    by_file.setdefault(file, []).append((package, spec, wanted))

for file, items in by_file.items():
    path = pathlib.Path(file)
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    for package, spec, wanted in items:
        for i, line in enumerate(lines):
            m = SPEC.match(line)
            if m and m["name"] == package and m["spec"] == spec:
                lines[i] = line[:m.start("spec")] + wanted + line[m.end("spec"):]
                break
        else:
            raise SystemExit(f"{file}: brak {package}{spec}")
    path.write_text("".join(lines), encoding="utf-8", newline="")
PYEOF
  }

  be_rank_candidates() {
    local joined=""
    [ "$#" -gt 0 ] && joined="$(printf '%s\n' "$@")"
    BE_CANDS_STR="$joined" UV_ERR_MSG="$UV_LAST_ERR" "$PY" - <<'PYEOF'
import os
import re

err = os.environ.get("UV_ERR_MSG", "").lower()
tokens = set(re.findall(r"[a-z0-9]+(?:[-_.][a-z0-9]+)*", err))
norm = lambda s: re.sub(r"[-_.]+", "-", s.lower())
norm_tokens = {norm(t) for t in tokens}

cands = []
for idx, row in enumerate(filter(None, os.environ.get("BE_CANDS_STR", "").splitlines())):
    _, pkg, _, _, kind, *_ = row.split("\t")
    mentioned = norm(pkg) in norm_tokens
    # Priority: mentioned major > unmentioned major > mentioned minor > unmentioned minor (reverse index tiebreak).
    rank = (0 if kind == "major" else 2) + (0 if mentioned else 1)
    cands.append((rank, -idx, idx))

cands.sort()
print(" ".join(str(i) for _, _, i in cands))
PYEOF
  }

  be_extract_uv_reason() {
    local reason=""
    reason="$(printf '%s\n' "$1" | grep -m1 -E 'Because |unsatisfiable|requires ' | tr -d '\r' | sed 's/^[[:space:]╰─▶×]*//')"
    [ -n "$reason" ] || reason="konflikt zależności"
    printf '%s' "$reason"
  }

  be_run_check() {
    local mode="$1"
    UV_LAST_ERR=""
    if [ "$mode" = app ]; then
      UV_LAST_ERR="$(uv pip compile requirements.txt requirements-prod.txt --universal --python "$PY" --python-version "$PY_LINE" \
        --generate-hashes --upgrade --quiet --custom-compile-command "bash scripts/setup_dev.sh --update" \
        --output-file requirements-lock.txt 2>&1 </dev/null)"
      return $?
    fi
    UV_LAST_ERR="$(uv pip compile requirements-dev.txt -c requirements-lock.txt --python "$PY" --python-version "$PY_LINE" \
      --upgrade --quiet 2>&1 >/dev/null </dev/null)"
    return $?
  }

  be_restore_phase() {
    local snap="$1" mode="$2"
    if [ "$mode" = app ]; then
      cp "$snap/requirements.txt" "$snap/requirements-prod.txt" "$snap/requirements-lock.txt" . \
        || die "Przywrócenie plików backendu nie powiodło się."
    else
      cp "$snap/requirements-dev.txt" . || die "Przywrócenie requirements-dev.txt nie powiodło się."
    fi
  }

  # Filter conflicting candidates from BE_PHASE_ACTIVE (writes BE_PHASE_SKIPPED).
  be_filter_phase() {
    local snap="$1" mode="$2"
    BE_PHASE_SKIPPED=()
    while true; do
      be_restore_phase "$snap" "$mode"
      [ "${#BE_PHASE_ACTIVE[@]}" -gt 0 ] && { be_apply_specs "${BE_PHASE_ACTIVE[@]}" || die "Zapis plików backendu nie powiódł się."; }
      if be_run_check "$mode"; then
        return 0
      fi
      if printf '%s' "$UV_LAST_ERR" | grep -Eqi 'Failed to fetch|Request failed|error sending request|dns error|timed out' \
        && ! printf '%s' "$UV_LAST_ERR" | grep -Eqi 'No solution found|unsatisfiable'; then
        be_restore_phase "$snap" "$mode"
        die "uv pip compile nie powiódł się (sieć / PyPI?): $(be_extract_uv_reason "$UV_LAST_ERR")"
      fi
      [ "${#BE_PHASE_ACTIVE[@]}" -gt 0 ] || return 1

      local err_reason
      err_reason="$(be_extract_uv_reason "$UV_LAST_ERR")"
      local ranked_str
      ranked_str="$(be_rank_candidates "${BE_PHASE_ACTIVE[@]}" | tr -d '\r')"
      local ranked=()
      read -r -a ranked <<<"$ranked_str"
      local drop_idx=""
      for idx in "${ranked[@]}"; do
        local trial=()
        for ((j=0; j<${#BE_PHASE_ACTIVE[@]}; j++)); do
          [ "$j" = "$idx" ] || trial+=("${BE_PHASE_ACTIVE[$j]}")
        done
        be_restore_phase "$snap" "$mode"
        if [ "${#trial[@]}" -gt 0 ]; then
          be_apply_specs "${trial[@]}"
        fi
        if be_run_check "$mode"; then
          drop_idx="$idx"
          break
        fi
      done
      [ -n "$drop_idx" ] || drop_idx="${ranked[0]}"
      BE_PHASE_SKIPPED+=("${BE_PHASE_ACTIVE[$drop_idx]}"$'\t'"$err_reason")
      local next_active=()
      for ((j=0; j<${#BE_PHASE_ACTIVE[@]}; j++)); do
        [ "$j" = "$drop_idx" ] || next_active+=("${BE_PHASE_ACTIVE[$j]}")
      done
      BE_PHASE_ACTIVE=()
      [ "${#next_active[@]}" -gt 0 ] && BE_PHASE_ACTIVE=("${next_active[@]}")
    done
  }

  BE_SNAP="$(mktemp -d)"
  CLEANUP_DIRS+=("$BE_SNAP")
  cp requirements.txt requirements-prod.txt requirements-dev.txt requirements-lock.txt "$BE_SNAP/" \
    || die "Kopia tymczasowa backendu nie powiodła się."

  info "Backend: requirements-lock.txt od nowa (uv, najnowsze wersje w zakresach)…"
  BE_PHASE_ACTIVE=()
  [ "${#BE_APP_CANDS[@]}" -gt 0 ] && BE_PHASE_ACTIVE=("${BE_APP_CANDS[@]}")
  be_filter_phase "$BE_SNAP" app || die "uv pip compile nie powiódł się: $(be_extract_uv_reason "$UV_LAST_ERR")"
  BE_APP_ACTIVE=()
  [ "${#BE_PHASE_ACTIVE[@]}" -gt 0 ] && BE_APP_ACTIVE=("${BE_PHASE_ACTIVE[@]}")
  BE_SKIPPED=()
  [ "${#BE_PHASE_SKIPPED[@]}" -gt 0 ] && BE_SKIPPED=("${BE_PHASE_SKIPPED[@]}")

  # Check requirements-dev.txt against the freshly generated requirements-lock.txt.
  BE_PHASE_ACTIVE=()
  [ "${#BE_DEV_CANDS[@]}" -gt 0 ] && BE_PHASE_ACTIVE=("${BE_DEV_CANDS[@]}")
  if ! be_filter_phase "$BE_SNAP" dev; then
    # Even with all dev bumps dropped, an app bump in BE_APP_ACTIVE clashed with requirements-dev.txt.
    while [ "${#BE_APP_ACTIVE[@]}" -gt 0 ]; do
      ranked_str="$(be_rank_candidates "${BE_APP_ACTIVE[@]}" | tr -d '\r')"
      read -r -a ranked <<<"$ranked_str"
      drop_idx="${ranked[0]}"
      BE_SKIPPED+=("${BE_APP_ACTIVE[$drop_idx]}"$'\t'"konflikt z requirements-dev.txt: $(be_extract_uv_reason "$UV_LAST_ERR")")
      next_app=()
      for ((j=0; j<${#BE_APP_ACTIVE[@]}; j++)); do
        [ "$j" = "$drop_idx" ] || next_app+=("${BE_APP_ACTIVE[$j]}")
      done
      BE_APP_ACTIVE=()
      [ "${#next_app[@]}" -gt 0 ] && BE_APP_ACTIVE=("${next_app[@]}")
      be_restore_phase "$BE_SNAP" app
      [ "${#BE_APP_ACTIVE[@]}" -gt 0 ] && be_apply_specs "${BE_APP_ACTIVE[@]}"
      be_run_check app || continue
      BE_PHASE_ACTIVE=()
      [ "${#BE_DEV_CANDS[@]}" -gt 0 ] && BE_PHASE_ACTIVE=("${BE_DEV_CANDS[@]}")
      if be_filter_phase "$BE_SNAP" dev; then
        break
      fi
    done
    if ! be_run_check dev; then
      be_restore_phase "$BE_SNAP" dev
      BE_PHASE_ACTIVE=()
      BE_PHASE_SKIPPED=()
      warn "Sprawdzenie zgodności requirements-dev.txt z lockiem nie przeszło: $(be_extract_uv_reason "$UV_LAST_ERR")"
    fi
  fi
  BE_DEV_ACTIVE=()
  [ "${#BE_PHASE_ACTIVE[@]}" -gt 0 ] && BE_DEV_ACTIVE=("${BE_PHASE_ACTIVE[@]}")
  [ "${#BE_PHASE_SKIPPED[@]}" -gt 0 ] && BE_SKIPPED+=("${BE_PHASE_SKIPPED[@]}")

  BE_BUMPED=()
  if [ "${#BE_SKIPPED[@]}" -gt 0 ]; then
    for row in "${BE_SKIPPED[@]}"; do
      IFS=$'\t' read -r file name spec wanted kind old_d new_d reason <<<"$row"
      warn "Pomijam backend: $name $spec → $wanted ($file — $reason)"
      SKIPPED_ALL+=("backend ($file): $name $spec → $wanted ($reason)")
      [ "$kind" = major ] && MAJOR_LEFT+=("$name $spec → $wanted (backend, $file — konflikt)")
    done
  fi
  if [ "${#BE_APP_ACTIVE[@]}" -gt 0 ]; then
    for row in "${BE_APP_ACTIVE[@]}"; do
      IFS=$'\t' read -r file name spec wanted kind old_d new_d <<<"$row"
      [ "$kind" = major ] && BUMPED+=("$name $spec → $wanted (backend, wersja główna)")
    done
  fi
  if [ "${#BE_DEV_ACTIVE[@]}" -gt 0 ]; then
    for row in "${BE_DEV_ACTIVE[@]}"; do
      IFS=$'\t' read -r file name spec wanted kind old_d new_d <<<"$row"
      if [ "$kind" = major ]; then
        BUMPED+=("$name $spec → $wanted (backend, wersja główna)")
      else
        BE_BUMPED+=("$name $old_d → $new_d")
      fi
    done
  fi
  [ "${#BE_BUMPED[@]}" -gt 0 ] && { ok "requirements-dev.txt:"; printf '      %s\n' "${BE_BUMPED[@]}"; }
  ok "requirements-lock.txt"
fi

# -----------------------------------------------------------------------------
# 3b. Zależności backendu: narzędzia, potem dokładne wersje aplikacji z locka
# -----------------------------------------------------------------------------
cd "$BACKEND" || die "Brak katalogu backend"
[ -f requirements-lock.txt ] || die "Brak backend/requirements-lock.txt — uruchom: bash scripts/setup_dev.sh --update"
# Windows blocks deleting/overwriting a running .exe (e.g. VS Code's ruff.exe server),
# while renaming within the same NTFS directory succeeds and keeps the process alive.
run_without_locked_exes() {
  "$PY" - "$@" <<'PYEOF'
import os
import pathlib
import subprocess
import sys

scripts = pathlib.Path(sys.executable).parent
for stale in scripts.glob("*.exe.in-use*"):
    try:
        stale.unlink()
    except OSError:
        pass

moved = []
skip = {"python.exe", "pythonw.exe", "venvlauncher.exe", "venvwlauncher.exe"}
if scripts.name.lower() == "scripts":
    for exe in scripts.glob("*.exe"):
        name = exe.name.lower()
        if name in skip or name.startswith("pip"):
            continue
        try:
            with open(exe, "r+b"):
                pass
        except PermissionError:
            bak = exe.with_name(f"{exe.name}.in-use.{os.getpid()}")
            try:
                os.replace(exe, bak)
                moved.append((exe, bak))
            except OSError:
                pass

try:
    rc = subprocess.run(sys.argv[1:], stdin=subprocess.DEVNULL).returncode
finally:
    for orig, bak in moved:
        if orig.exists():
            try:
                bak.unlink()
            except OSError:
                pass
        elif bak.exists():
            os.replace(bak, orig)
raise SystemExit(rc)
PYEOF
}
PIP_HINT="Przy 'Odmowa dostępu' do .venv/Scripts/*.exe: zamknij programy, które go używają (VS Code: okno projektu / rozszerzenie Ruff), i uruchom ponownie."
if command -v uv >/dev/null 2>&1; then
  info "uv pip: requirements-dev.txt + requirements-lock.txt…"
  DEV_UPGRADE=(); [ "$UPDATE" = 1 ] && DEV_UPGRADE=(--upgrade)
  # Constrain dev installs against requirements-lock.txt first so shared deps stay pinned.
  UV_ERR=""
  if ! UV_ERR="$(run_without_locked_exes uv pip install --python "$PY" --quiet "${DEV_UPGRADE[@]}" -c requirements-lock.txt -r requirements-dev.txt 2>&1)"; then
    if printf '%s' "$UV_ERR" | grep -Eqi 'No solution found|unsatisfiable|cannot be installed'; then
      run_without_locked_exes uv pip install --python "$PY" --quiet "${DEV_UPGRADE[@]}" -r requirements-dev.txt \
        || die "uv pip install requirements-dev.txt nie powiódł się. $PIP_HINT"
    else
      [ -n "$UV_ERR" ] && printf '%s\n' "$UV_ERR" >&2
      die "uv pip install requirements-dev.txt nie powiódł się. $PIP_HINT"
    fi
  fi
  # Installed last, so the app runs (and is tested) on exactly the server's versions.
  run_without_locked_exes uv pip install --python "$PY" --quiet --require-hashes -r requirements-lock.txt \
    || die "uv pip install requirements-lock.txt nie powiódł się. $PIP_HINT"
else
  info "pip: requirements-dev.txt + requirements-lock.txt…"
  run_without_locked_exes "$PY" -m pip install --quiet --upgrade pip || die "Aktualizacja pip nie powiodła się. $PIP_HINT"
  DEV_UPGRADE=(); [ "$UPDATE" = 1 ] && DEV_UPGRADE=(--upgrade --upgrade-strategy eager)
  run_without_locked_exes "$PY" -m pip install --quiet "${DEV_UPGRADE[@]}" -r requirements-dev.txt \
    || die "pip install requirements-dev.txt nie powiódł się. $PIP_HINT"
  # Installed last, so the app runs (and is tested) on exactly the server's versions.
  run_without_locked_exes "$PY" -m pip install --quiet -r requirements-lock.txt \
    || die "pip install requirements-lock.txt nie powiódł się. $PIP_HINT"
fi
"$PY" -m pip check >/dev/null 2>&1 || warn "pip check zgłasza konflikt wersji: $("$PY" -m pip check 2>&1 | head -n 3)"
ok "Zależności backendu zsynchronizowane"
# Przeglądarka testów E2E (pytest -m e2e) w wersji zainstalowanego playwright; gdy już jest — nic.
info "Playwright: Chromium dla testów E2E…"
"$PY" -m playwright install chromium >/dev/null || die "python -m playwright install chromium nie powiódł się."
ok "Chromium dla testów E2E"

# -----------------------------------------------------------------------------
# 4. Django: migracje + seed
# -----------------------------------------------------------------------------
info "manage.py migrate…"
"$PY" manage.py migrate --noinput >/dev/null || die "Migracje nie powiodły się."
# seed_2026 jest idempotentny (powtórzenie nie dubluje danych ani nie czyści bazy).
if "$PY" manage.py help seed_2026 >/dev/null 2>&1; then
  SEED_OWNER="${SEED_OWNER_EMAIL:-}"
  if [ -n "$SEED_OWNER" ]; then
    info "manage.py seed_2026…"
    "$PY" manage.py seed_2026 --owner-email "$SEED_OWNER" >/dev/null || die "Seed (seed_2026) nie powiódł się."
  elif SEED_ERR="$("$PY" manage.py seed_2026 2>&1 >/dev/null)"; then
    :
  elif printf '%s' "$SEED_ERR" | grep -q -- '--owner-email'; then
    SEED_FILE="$REPO_DIR/NaKrzywka_Wydatki_Sprzątanko.xlsx"
    [ -f "$SEED_FILE" ] || SEED_FILE="$REPO_DIR/NaKrzywka_Wydatki_Sprzątanko (1).xlsx"
    if [ -f "$SEED_FILE" ]; then
      info "manage.py seed_2026…"
      "$PY" manage.py seed_2026 --file "$SEED_FILE" >/dev/null || die "Seed (seed_2026) nie powiódł się."
    else
      warn "Pominięto seed_2026: utwórz superusera (createsuperuser) albo podaj SEED_OWNER_EMAIL=..."
    fi
  else
    printf '%s\n' "$SEED_ERR" >&2
    die "Seed (seed_2026) nie powiódł się."
  fi
fi
ok "Migracje + seed"

# -----------------------------------------------------------------------------
# 5. Frontend: pnpm install
# -----------------------------------------------------------------------------
cd "$FRONTEND" || die "Brak katalogu frontend"
CI=true pnpm install --frozen-lockfile >/dev/null || die "pnpm install nie powiódł się."
ok "Paczki frontendu zainstalowane"

# -----------------------------------------------------------------------------
# 6. Graf kodu: graphify + hook pre-commit + sterownik merge (GRAPHIFY.md → „Graf w gicie”)
# -----------------------------------------------------------------------------
# Optional tool: a missing uv / graphify only warns, the environment is usable without it.
setup_graphify() {
  if ! command -v graphify >/dev/null 2>&1; then
    if ! command -v uv >/dev/null 2>&1; then
      warn "Brak uv — pomijam graphify (winget install astral-sh.uv, potem uruchom skrypt ponownie)."
      return 0
    fi
    info "uv tool install graphifyy==$GRAPHIFY_VER…"
    uv tool install --quiet "graphifyy==$GRAPHIFY_VER" || warn "Instalacja graphify nie powiodła się."
    hash -r
  fi
  cd "$REPO_DIR" || die "Brak katalogu repo"
  if command -v graphify >/dev/null 2>&1; then
    local have_ver
    have_ver="$(graphify --version 2>/dev/null | tr -d '\r')"
    [ "$have_ver" = "graphify $GRAPHIFY_VER" ] \
      || warn "graphify: masz „$have_ver”, repo używa $GRAPHIFY_VER — uv tool install --force graphifyy==$GRAPHIFY_VER"
    info "graphify update . (raport i widok HTML lokalnie; graph.json jest w gicie)…"
    if PYTHONHASHSEED=0 GRAPHIFY_NO_BACKUP=1 graphify update . >/dev/null 2>&1; then
      ok "Graf kodu: graphify-out/"
    else
      warn "graphify update nie powiódł się — uruchom ręcznie: PYTHONHASHSEED=0 graphify update ."
    fi
  fi
  # Silent when everything is in place; says what it installed or what is missing.
  CLAUDE_PROJECT_DIR="$REPO_DIR" node "$REPO_DIR/.claude/hooks/graphify-ensure.cjs" --plain
}
[ "$MODE" = restore ] || setup_graphify

# -----------------------------------------------------------------------------
# 7. Raport nowszych wersji Node / Pythona
# -----------------------------------------------------------------------------
report_toolchain_updates() {
  # shellcheck source=scripts/runtime_versions.sh
  source "$REPO_DIR/scripts/runtime_versions.sh"
  probe_upstream_runtimes "$PY"
  read_pkg_runtime_meta "$FRONTEND/package.json"
  if [ -n "$PKG_TYPES_NODE_LINE" ] && [ "$PKG_TYPES_NODE_LINE" != "$NODE_LINE" ]; then
    warn "Node: lokalnie $(node -v), a w frontend/package.json jest @types/node $PKG_TYPES_NODE (linia $PKG_TYPES_NODE_LINE) — winget install OpenJS.NodeJS.LTS"
  fi
  if [ -n "$NODE_LATEST" ] && ver_gt "$PY" "$NODE_LATEST" "$NODE_CUR"; then
    warn "Node: lokalnie $(node -v), najnowsza poprawka v$NODE_LATEST (z niego powstaje build wysyłany na serwer) — winget upgrade OpenJS.NodeJS.LTS"
  fi
  if [ -n "$NODE_LTS_LINE" ] && ver_gt "$PY" "$NODE_LTS_LINE" "$NODE_LINE"; then
    warn "Node: nowa linia LTS $NODE_LTS_LINE (masz $(node -v)) — winget install OpenJS.NodeJS.LTS, potem bash scripts/setup_dev.sh --update (bramka na nowym Node); @types/node idzie za linią"
  fi
  if [ -n "$PY_LATEST" ] && ver_gt "$PY" "$PY_LATEST" "$PY_CUR"; then
    warn "Python: lokalnie $PY_CUR, najnowsza poprawka $PY_LATEST (serwer bierze ją sam) — python.org albo winget upgrade Python.Python.$PY_LINE"
  fi
  if [ -n "$PY_NEW_LINE" ] && ver_gt "$PY" "$PY_NEW_LINE" "$PY_LINE"; then
    local py_cmd="PYTHON_LINE=$PY_NEW_LINE bash scripts/setup_dev.sh"
    local py_note="venv na nowej linii; z --update też nowy lock"
    if [ "$UPDATE" = 1 ]; then
      py_cmd+=" --update"
      py_note="venv i lock na nowej linii; cofnięcie: --restore"
    fi
    warn "Python: nowa linia $PY_NEW_LINE (masz $PY_LINE) — winget install Python.Python.$PY_NEW_LINE, potem $py_cmd ($py_note; serwer przejdzie na nią przy najbliższym deployu)"
  fi
}

if [ "$MODE" = restore ]; then
  if [ -n "$BACKUP_NODE" ] && [ "$BACKUP_NODE" != "$(node -v)" ]; then
    warn "Node: teraz $(node -v), w kopii $BACKUP_NODE — powrót: winget install OpenJS.NodeJS.LTS --version ${BACKUP_NODE#v} --force"
  fi
  echo; ok "Przywrócono. Sprawdź: bash scripts/predeploy_check.sh, potem git diff (pliki zależności jak w kopii)."
  exit 0
fi
if [ "$UPDATE" != 1 ]; then
  report_toolchain_updates
  echo; ok "Gotowe."; exit 0
fi

# -----------------------------------------------------------------------------
# --update: raport toolchainu, audyt, bramka, podsumowanie
# -----------------------------------------------------------------------------
report_toolchain_updates

echo
AUDIT_OK=1; GATE_OK=1
bash "$REPO_DIR/scripts/audit.sh" || AUDIT_OK=0
bash "$REPO_DIR/scripts/predeploy_check.sh" || GATE_OK=0

echo
info "Zmienione pliki:"
git -c core.safecrlf=false -C "$REPO_DIR" diff --stat -- "${DEP_FILES[@]}"
if [ "$MODE" = major ] && [ "${#BUMPED[@]}" -gt 0 ]; then
  ok "Podbite w tym przebiegu:"; printf '      %s\n' "${BUMPED[@]}"
fi
if [ "${#SKIPPED_ALL[@]}" -gt 0 ]; then
  warn "Pominięte z powodu konfliktów zależności:"
  printf '      %s\n' "${SKIPPED_ALL[@]}"
fi
if [ "${#MAJOR_LEFT[@]}" -gt 0 ]; then
  warn "Nowe wersje główne (nie podbite — bash scripts/setup_dev.sh --update-major):"
  printf '      %s\n' "${MAJOR_LEFT[@]}"
fi
[ "$AUDIT_OK" = 1 ] || warn "Audyt NIE przeszedł — szczegóły wyżej (scripts/audit.sh)."
[ "$GATE_OK" = 1 ] || die "Bramka NIE przeszła — popraw kod albo cofnij aktualizację."
[ "$AUDIT_OK" = 1 ] || exit 1
ok "Aktualizacja gotowa: przejrzyj git diff i zrób commit (cofnięcie: bash scripts/setup_dev.sh --restore)."
