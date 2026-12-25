#!/usr/bin/env bash
#
# FlatFlow — deploy na VPS mikr.us (gunicorn + systemd, BEZ Dockera).
# Na żądanie z localhosta: buduje frontend lokalnie, wysyła źródła z gotowym
# frontend/dist, na serwerze instaluje backend i restartuje usługę.
#
# Środowiska — każde na własnym użytkowniku bez roota (katalogi pod REMOTE_BASE,
# domyślnie /cytrus):
#   prod → VPS mikr.us zack264 (alias SSH "flatflow"), użytkownik flatflow,
#          /cytrus/mieszkownik, usługa flatflow-prod, gunicorn na porcie 20264
#   test → użytkownik flatflow-test, /cytrus/mieszkownik-test, usługa flatflow-test
#          (na razie nieużywane: tylko prod; serwer, port i baza do ustalenia)
# Kroki roota na serwerze i plik backend/.env: README, „Serwer (mikr.us)”.
#
# Połączenie SSH:
#   Domyślnie alias z ~/.ssh/config o nazwie użytkownika: "flatflow-test" / "flatflow"
#   (nadpisz przez SSH_ALIAS). Tryb jawny: ustaw SSH_USER (+ opcjonalnie SSH_HOST,
#   SSH_PORT — domyślnie host i port SSH danego środowiska).
#
# Użycie:
#   ./deploy.sh test
#   ./deploy.sh prod
#   ./deploy.sh prod --with-audit     # pełny audyt bezpieczeństwa bez pytania
#   ./deploy.sh test --skip-audit     # bez audytu i bez pytania
#   ./deploy.sh test --audit-only     # sam audyt, bez połączenia z serwerem
#   ./deploy.sh prod --restart        # sam restart strony (po zmianie backend/.env), bez deployu
#   SSH_ALIAS=innyalias ./deploy.sh prod
#   GUNICORN_WORKERS=2 ./deploy.sh test   # mniej RAM na VPS
#   SSH_USER=flatflow SSH_HOST=... SSH_PORT=... ./deploy.sh prod
#
# Usługi działają jako usługi UŻYTKOWNIKA systemd (~/.config/systemd/user,
# systemctl --user) — deploy nie używa sudo ani roota i odmawia pracy jako root.
# Wymagania na serwerze (jednorazowo, root): użytkownik aplikacji właścicielem
# katalogu, `loginctl enable-linger <użytkownik>` (usługi bez sesji SSH i po restarcie
# serwera), curl + tar + sha256sum (+ rsync), plik backend/.env w katalogu danego
# środowiska. PDF (ReportLab) to czysty Python: bez bibliotek systemowych.
# .env NIE jest wysyłany. Pythona deploy instaluje sam, w ~/.local/opt użytkownika
# aplikacji (bez roota; każda aplikacja ma własną wersję). Node i pnpm na serwerze
# niepotrzebne: frontend buduje się lokalnie (pnpm build w bramce, z node_modules zgodnego z
# pnpm-lock.yaml), na serwer idzie ten sam frontend/dist, który przeszedł test E2E — budowanie
# na wspólnym VPS zjadało do ~700 MB RAM (vue-tsc) obok działających aplikacji.
#
# Przed wysyłką deploy uruchamia lokalnie bramkę jakości (scripts/predeploy_check.sh:
# ruff, mypy, pytest, pnpm check, pnpm build, test E2E w Playwright). Wymaga lokalnego
# backend/.venv, pnpm, Chromium Playwrighta (setup_dev.sh) i działającego PostgreSQL
# (pytest zakłada bazę test_*). Czerwona bramka przerywa deploy.
#
# Pełny audyt bezpieczeństwa (scripts/audit.sh: pip-audit na requirements-lock.txt,
# pnpm audit --prod, bandit) — na pytanie [t/N] (bez terminala: pominięty) albo flagą;
# nieudany przerywa deploy. Raport na końcu podaje datę ostatniego udanego audytu.
# Deploy niczego nie aktualizuje: serwer instaluje dokładnie backend/requirements-lock.txt
# (sumy SHA-256), frontend powstaje z frontend/pnpm-lock.yaml; nowsze paczki — lokalnie:
# bash scripts/setup_dev.sh --update, przegląd diffu, commit.
#
# Na serwerze, na PRAWDZIWYM backend/.env (testy pytest działają tylko lokalnie):
#   1. przed migracją i restartem: `manage.py check --deploy` (config/checks.py) —
#      błąd konfiguracji przerywa deploy, działający proces zostaje przy starej wersji
#      (ale na dysku jest już nowy kod: popraw i uruchom deploy jeszcze raz; timer
#      przypomnień stoi od wgrania kodu do końca udanego deployu);
#   2. gdy są nowe migracje: kopia bazy (`scripts/backup_db.sh`, ten sam zrzut co timer
#      kopii) przed `migrate`; nieudana kopia przerywa deploy przed zmianą schematu;
#   3. po restarcie: `manage.py smoke_live --wait 30 --probes` (komenda w config/) — tylko
#      odczyt: baza, strona i skrypt z buildu, API z ciasteczkiem CSRF, statyka admina,
#      przekierowanie http->https (SECURE_SSL_REDIRECT), logowanie do SMTP, SITE_URL po
#      HTTPS. Błąd = deploy kończy się błędem (bez automatycznego wycofania).
#
# Zadania okresowe (przypomnienia o płatnościach, sprzątaniu, serwisie, śmieciach — `send_reminders`,
# `clearsessions`, `prune_auth` — stare prośby o link i tokeny, `prune_usage` — statystyki
# użytkowania starsze niż 180 dni, `prune_demo` — kopie demo po 24 godzinach): timer użytkownika systemd
# (${SERVICE}-reminders.timer, co 15 min).
# Wysyłka Telegram / WhatsApp (`deliver_notifications`): ${SERVICE}-deliver.timer, co minutę.
# Mail do superusera, gdy w logu widać błędy albo atak, a na dysku ślady włamania (`watch_log`):
# ${SERVICE}-watch.timer, co 10 min; codzienny raport „wszystko działa”: ${SERVICE}-report.timer, 08:05.
#
set -euo pipefail

USAGE="Użycie: $0 <test|prod> [--with-audit|--skip-audit|--audit-only|--restart]"
[ $# -le 2 ] || { echo "${USAGE}"; exit 1; }
ENVIRONMENT="${1:-}"
# APP_NAME = użytkownik na serwerze = domyślny alias SSH. DIR_NAME = katalog w REMOTE_BASE. PORT = port gunicorna
# (mikr.us przekierowuje go: IPv6 VPS-a i IPv4 srvNN.mikr.us:PORT; HTTPS daje proxy hostingu).
# Domena żyje tylko w backend/.env na serwerze (SITE_URL); smoke test ją sprawdza i wypisuje.
# TODO(deploy): test — na razie tylko prod (user 2026-12-20); VPS, port i baza do ustalenia.
case "${ENVIRONMENT}" in
  test) PORT="${PORT:-}"; APP_NAME=flatflow-test; DIR_NAME=mieszkownik-test; DEFAULT_HOST="${DEFAULT_HOST:-}"; DEFAULT_SSH_PORT="${DEFAULT_SSH_PORT:-}" ;;
  prod) PORT="${PORT:-20264}"; APP_NAME=flatflow; DIR_NAME=mieszkownik; DEFAULT_HOST="${DEFAULT_HOST:-zack264.mikrus.xyz}"; DEFAULT_SSH_PORT="${DEFAULT_SSH_PORT:-}" ;;
  *) echo "${USAGE}"; exit 1 ;;
esac

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export COREPACK_ENABLE_DOWNLOAD_PROMPT=0
LAST_AUDIT_FILE="${SCRIPT_DIR}/.last-audit"
RESTART_ONLY=no
case "${2:-}" in
  --restart) RESTART_ONLY=yes ;;
  --with-audit) AUDIT=yes ;;
  --skip-audit) AUDIT=no ;;
  --audit-only) bash "${SCRIPT_DIR}/scripts/audit.sh"; exit $? ;;
  "")
    # Asked up front, so the rest of the deploy runs unattended.
    AUDIT=no
    if [ -t 0 ]; then
      read -r -p "Czy wykonać pełny audyt bezpieczeństwa przed deploymentem? [t/N] " answer || answer=""
      case "${answer}" in [tTyY]*) AUDIT=yes ;; esac
    fi ;;
  *) echo "${USAGE}"; exit 1 ;;
esac

if [ -z "${PORT}" ] || { [ -n "${SSH_USER:-}" ] && { [ -z "${SSH_HOST:-}${DEFAULT_HOST}" ] || [ -z "${SSH_PORT:-}${DEFAULT_SSH_PORT}" ]; }; }; then
  echo "BŁĄD: serwer i porty dla środowiska '${ENVIRONMENT}' nie są jeszcze uzupełnione w deploy.sh." >&2
  echo "  Ustaw PORT (i dla trybu SSH_USER: DEFAULT_HOST, DEFAULT_SSH_PORT) w deploy.sh albo przez env." >&2
  exit 1
fi

REMOTE_BASE="${REMOTE_BASE:-/cytrus}"
APP_DIR="${REMOTE_BASE}/${DIR_NAME}"
SERVICE="flatflow-${ENVIRONMENT}"
ARCHIVE="${SERVICE}-src.tar.gz"

# Połączenie: tryb jawny (SSH_USER ustawiony) albo alias z ~/.ssh/config (domyślnie APP_NAME).
if [ -n "${SSH_USER:-}" ]; then
  SSH_HOST="${SSH_HOST:-${DEFAULT_HOST}}"
  SSH_PORT="${SSH_PORT:-${DEFAULT_SSH_PORT}}"
  SSH_CMD=(ssh -p "${SSH_PORT}" "${SSH_USER}@${SSH_HOST}")
  SCP_OPTS=(-P "${SSH_PORT}")
  SCP_DEST="${SSH_USER}@${SSH_HOST}:${APP_DIR}/"
  CONN_DESC="${SSH_USER}@${SSH_HOST}:${SSH_PORT}"
else
  SSH_ALIAS="${SSH_ALIAS:-${APP_NAME}}"
  SSH_CMD=(ssh "${SSH_ALIAS}")
  SCP_OPTS=()
  SCP_DEST="${SSH_ALIAS}:${APP_DIR}/"
  CONN_DESC="alias ${SSH_ALIAS}"
fi

# --- Sam restart (--restart): strona zawiesiła się albo ma wczytać nowy backend/.env ---
# Zadania okresowe czytają .env przy każdym uruchomieniu, więc restartu potrzebuje tylko gunicorn.
if [ "${RESTART_ONLY}" = yes ]; then
  echo "==> [${ENVIRONMENT}] Restart usługi ${SERVICE} (${CONN_DESC})"
  "${SSH_CMD[@]}" APP_DIR="${APP_DIR}" SERVICE="${SERVICE}" PORT="${PORT}" bash -s <<'RESTART'
set -euo pipefail
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
cd "${APP_DIR}/backend"
# Left only by a deploy that stopped halfway: the new code is already on disk, but maybe without its
# migrations and frontend. A restart would start that mix.
if [ -e "${APP_DIR}/.deploy_unfinished" ]; then
  echo "BŁĄD: ostatni deploy został przerwany w połowie, a sam restart uruchomiłby nowy kod bez"
  echo "  migracji i nowego frontendu. Uruchom pełny deploy (bez --restart)."
  exit 1
fi
# Checked first: a mistake in .env must not take the running site down.
echo "    Kontrola konfiguracji i bazy (manage.py check --deploy, migrate --check)"
if ! ./.venv/bin/python manage.py check --deploy || ! ./.venv/bin/python manage.py migrate --check; then
  echo "BŁĄD: konfiguracja albo baza nie przeszła kontroli, więc restartu NIE było: strona działa dalej na"
  echo "  starych ustawieniach. Popraw ${APP_DIR}/backend/.env i uruchom to polecenie jeszcze raz."
  echo "  UnicodeDecodeError wyżej = zły znak w .env (tylko ASCII, bez polskich liter)."
  exit 1
fi
systemctl --user restart "${SERVICE}"
# A timer stopped by hand comes back too; a running one does not notice.
for task in reminders deliver backup watch report; do
  if systemctl --user is-enabled --quiet "${SERVICE}-${task}.timer" 2>/dev/null; then
    systemctl --user start "${SERVICE}-${task}.timer"
  fi
done
echo "    Smoke test (manage.py smoke_live --wait 30 --probes)"
if ! ./.venv/bin/python manage.py smoke_live --base-url "http://[::1]:${PORT}" --wait 30 --probes; then
  echo "BŁĄD: usługa zrestartowana, ale smoke test nie przeszedł. Logi na serwerze:"
  echo "  journalctl --user -u ${SERVICE} -n 100"
  exit 1
fi
# watch_log compares files with the end of the last deploy, so it will report this one
if [ .env -nt "${APP_DIR}/.deploy-runtime" ]; then
  echo "    backend/.env zmieniony po ostatnim deployu: strażnik może napisać o nim maila"
  echo "    „możliwe włamanie”. Jeśli na liście jest tylko ten plik i to Twoja zmiana, zignoruj go."
fi
RESTART
  echo "==> [${ENVIRONMENT}] Zrestartowane"
  exit 0
fi

# Warunki usług użytkownika — sprawdzane najpierw, zanim lokalna bramka zajmie kilka minut.
LOCAL_PY=""
for candidate in "${SCRIPT_DIR}/backend/.venv/Scripts/python.exe" "${SCRIPT_DIR}/backend/.venv/bin/python"; do
  if [ -x "${candidate}" ]; then LOCAL_PY="${candidate}"; break; fi
done
if [ -z "${LOCAL_PY}" ]; then
  echo "BŁĄD: brak backend/.venv — uruchom: bash scripts/setup_dev.sh"
  exit 1
fi
command -v node >/dev/null 2>&1 || { echo "BŁĄD: brak node w PATH — uruchom: bash scripts/setup_dev.sh"; exit 1; }
command -v pnpm >/dev/null 2>&1 || { echo "BŁĄD: brak pnpm w PATH — uruchom: bash scripts/setup_dev.sh"; exit 1; }
LOCAL_PY_VER="$("${LOCAL_PY}" -c 'import platform, sys; sys.stdout.write(platform.python_version())' | tr -d '\r')"
PYTHON_LINE="${LOCAL_PY_VER%.*}"
LOCAL_NODE="$(node -v | tr -d '\r')"
LOCAL_NODE_VER="${LOCAL_NODE#v}"
LOCAL_NODE_LINE="${LOCAL_NODE_VER%%.*}"
LOCAL_PNPM="$((cd "${SCRIPT_DIR}/frontend" && pnpm -v 2>/dev/null | tr -d '\r') || true)"

echo "==> [${ENVIRONMENT}] Warunki na serwerze (${CONN_DESC})"
PREFLIGHT_OUT=""
if ! PREFLIGHT_OUT="$("${SSH_CMD[@]}" APP_DIR="${APP_DIR}" SERVICE="${SERVICE}" bash -s <<'PREFLIGHT'
set -euo pipefail
ME="$(id -un)"
if [ "$(id -u)" -eq 0 ]; then
  echo "BŁĄD: deploy jako root. Usługi działają na użytkowniku aplikacji — użyj jego aliasu SSH."
  exit 1
fi
if [ ! -f "/var/lib/systemd/linger/${ME}" ]; then
  echo "BŁĄD: brak linger dla ${ME} — usługi użytkownika nie działałyby bez sesji SSH."
  echo "  Raz jako root: loginctl enable-linger ${ME}"
  exit 1
fi
for cmd in curl tar sha256sum; do
  if ! command -v "${cmd}" >/dev/null 2>&1; then
    echo "BŁĄD: brak polecenia ${cmd} na serwerze — raz jako root: apt install curl tar coreutils"
    exit 1
  fi
done
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
if ! systemctl --user show-environment >/dev/null 2>&1; then
  echo "BŁĄD: menedżer usług użytkownika (systemctl --user) nie odpowiada dla ${ME}."
  echo "  Sprawdź jako ${ME}: systemctl --user status"
  exit 1
fi
for unit in "/etc/systemd/system/${SERVICE}.service" "/etc/systemd/system/${SERVICE}"-*; do
  if [ -e "${unit}" ]; then
    echo "BŁĄD: została stara usługa systemowa ${unit##*/} (deploy przez roota) — trzyma port"
    echo "  albo dubluje zadania. Usuń je raz jako root."
    exit 1
  fi
done
# A unit file removed while its service was still running leaves the processes alive
# (until the next reboot): old code, double RAM. Matched by numeric uid (ps cuts long
# user names); with /proc mounted hidepid=2 other users' processes are invisible.
OTHERS="$(ps -eo uid=,pid=,user=,args= | awk -v me="$(id -u)" -v dir="${APP_DIR}/" '$1 != me && index($0, dir)')"
if [ -n "${OTHERS}" ]; then
  echo "BŁĄD: z ${APP_DIR} działają procesy innego użytkownika (np. stara usługa roota):"
  printf '%s\n' "${OTHERS}" | cut -c1-160 | sed 's/^/    /'
  echo "  Dublują aplikację i zajmują RAM. Zatrzymaj je raz jako root: kill <PID>"
  exit 1
fi
if ! mkdir -p "${APP_DIR}" 2>/dev/null; then
  echo "BŁĄD: nie ma ${APP_DIR}, a ${ME} nie może go założyć."
  echo "  Raz jako root: README, „Serwer”, krok 1 (nowy serwer) albo 9 (przeniesienie starego katalogu)"
  exit 1
fi
if [ ! -w "${APP_DIR}" ] || [ -n "$(find "${APP_DIR}" ! -user "${ME}" -print -quit 2>/dev/null)" ]; then
  echo "BŁĄD: ${APP_DIR} (albo coś w nim) nie należy do ${ME}."
  echo "  Raz jako root: chown -R ${ME}: ${APP_DIR}"
  exit 1
fi
# Other applications' users may share the VPS: close the directory before any
# secret lands in it (the first deploy stops on a missing .env, which is then written
# by hand with the default umask). Django serves media itself, so the proxy needs no
# file access.
chmod 700 "${APP_DIR}"
# Only when needed: chmod alone moves the change time, and watch_log would mail about the file
if [ -f "${APP_DIR}/backend/.env" ]; then find "${APP_DIR}/backend/.env" ! -perm 600 -exec chmod 600 {} +; fi
SRV_PY=""
if [ -x "${APP_DIR}/backend/.venv/bin/python" ]; then
  SRV_PY="$("${APP_DIR}/backend/.venv/bin/python" -c 'import platform, sys; sys.stdout.write(platform.python_version())' 2>/dev/null | tr -d '\r' || true)"
fi
SRV_NODE=""
SRV_PNPM=""
if [ -f "${APP_DIR}/.deploy-runtime" ]; then
  SRV_NODE="$(sed -n 's/^node=//p' "${APP_DIR}/.deploy-runtime" | head -n1 | tr -d '\r' || true)"
  SRV_PNPM="$(sed -n 's/^pnpm=//p' "${APP_DIR}/.deploy-runtime" | head -n1 | tr -d '\r' || true)"
  [ -n "${SRV_PY}" ] || SRV_PY="$(sed -n 's/^python=//p' "${APP_DIR}/.deploy-runtime" | head -n1 | tr -d '\r' || true)"
fi
printf '__RUNTIME__|%s|%s|%s|_\n' "${SRV_PY}" "${SRV_NODE}" "${SRV_PNPM}"
PREFLIGHT
)"; then
  [ -n "${PREFLIGHT_OUT}" ] && printf '%s\n' "${PREFLIGHT_OUT}"
  exit 1
fi

SRV_PY=""; SRV_NODE=""; SRV_PNPM=""
while IFS= read -r line; do
  line="${line%$'\r'}"
  case "${line}" in
    __RUNTIME__\|*) IFS='|' read -r _ SRV_PY SRV_NODE SRV_PNPM _ <<<"${line}" ;;
    *) [ -n "${line}" ] && printf '%s\n' "${line}" ;;
  esac
done <<<"${PREFLIGHT_OUT}"

check_deploy_runtime() {
  # shellcheck source=scripts/runtime_versions.sh
  source "${SCRIPT_DIR}/scripts/runtime_versions.sh"
  probe_upstream_runtimes "${LOCAL_PY}"
  read_pkg_runtime_meta "${SCRIPT_DIR}/frontend/package.json"

  local pkg_types_node="${PKG_TYPES_NODE}" pkg_types_node_line="${PKG_TYPES_NODE_LINE}" pkg_pnpm="${PKG_PNPM}"

  echo "==> [${ENVIRONMENT}] Wersje runtime: lokalnie Python ${LOCAL_PY_VER}, Node ${LOCAL_NODE} (serwer: Python ${SRV_PY:-brak}, Node ${SRV_NODE:-niezapisany})"

  local major_warns=() minor_warns=() py_hint="" node_hint=""

  if [ -n "${SRV_PY}" ]; then
    local srv_py_line="${SRV_PY%.*}"
    if [ "${srv_py_line}" != "${PYTHON_LINE}" ]; then
      if ver_gt "${LOCAL_PY}" "${srv_py_line}" "${PYTHON_LINE}"; then
        major_warns+=("Python: lokalnie ${LOCAL_PY_VER} (${PYTHON_LINE}), a na serwerze ${ENVIRONMENT} działa ${SRV_PY} (${srv_py_line}) — deploy ZMIENI Pythona na serwerze na starszą linię ${PYTHON_LINE}.x!")
        py_hint="Python → ${srv_py_line}: winget install Python.Python.${srv_py_line} && PYTHON_LINE=${srv_py_line} bash scripts/setup_dev.sh"
      else
        major_warns+=("Python: lokalnie ${LOCAL_PY_VER} (${PYTHON_LINE}), na serwerze ${ENVIRONMENT} działa ${SRV_PY} (${srv_py_line}) — deploy przebuduje .venv na serwerze na ${PYTHON_LINE}.x.")
      fi
    elif [ "${SRV_PY}" != "${LOCAL_PY_VER}" ]; then
      if ver_gt "${LOCAL_PY}" "${SRV_PY}" "${LOCAL_PY_VER}"; then
        minor_warns+=("Python: lokalnie ${LOCAL_PY_VER}, na serwerze ${ENVIRONMENT} działa nowsza poprawka ${SRV_PY} (lokalne testy idą na ${LOCAL_PY_VER}).")
      else
        minor_warns+=("Python: lokalnie ${LOCAL_PY_VER}, na serwerze ${ENVIRONMENT} działa ${SRV_PY} (serwer pobierze najnowszą poprawkę ${PYTHON_LINE}.x).")
      fi
    fi
  fi

  if [ -n "${SRV_NODE}" ]; then
    local srv_node_ver="${SRV_NODE#v}"
    local srv_node_line="${srv_node_ver%%.*}"
    if [ "${srv_node_line}" != "${LOCAL_NODE_LINE}" ]; then
      if ver_gt "${LOCAL_PY}" "${srv_node_line}" "${LOCAL_NODE_LINE}"; then
        major_warns+=("Node: lokalnie ${LOCAL_NODE}, a poprzedni deploy na ${ENVIRONMENT} używał ${SRV_NODE} (frontend buduje się z lokalnego Node!).")
        node_hint="Node → LTS: winget install OpenJS.NodeJS.LTS && bash scripts/setup_dev.sh"
      else
        major_warns+=("Node: lokalnie ${LOCAL_NODE}, poprzedni deploy na ${ENVIRONMENT} używał ${SRV_NODE} (frontend buduje się z lokalnego Node).")
      fi
    elif [ "${SRV_NODE}" != "${LOCAL_NODE}" ]; then
      minor_warns+=("Node: lokalnie ${LOCAL_NODE}, poprzedni deploy na ${ENVIRONMENT} używał ${SRV_NODE}.")
    fi
  fi

  if [ -n "${pkg_types_node_line}" ] && [ "${pkg_types_node_line}" != "${LOCAL_NODE_LINE}" ]; then
    major_warns+=("Node: lokalnie ${LOCAL_NODE}, a w frontend/package.json jest @types/node ${pkg_types_node} (linia ${pkg_types_node_line}).")
    [ -n "${node_hint}" ] || node_hint="Node → LTS: winget install OpenJS.NodeJS.LTS && bash scripts/setup_dev.sh"
  fi

  if [ -n "${pkg_pnpm}" ] && [ "${LOCAL_PNPM}" != "${pkg_pnpm}" ]; then
    major_warns+=("pnpm: lokalnie ${LOCAL_PNPM:-brak}, w frontend/package.json jest ${pkg_pnpm} — uruchom: bash scripts/setup_dev.sh")
  fi

  if [ -n "${PY_NEW_LINE}" ] && ver_gt "${LOCAL_PY}" "${PY_NEW_LINE}" "${PYTHON_LINE}"; then
    minor_warns+=("Python: dostępna nowsza linia ${PY_NEW_LINE} (lokalnie ${LOCAL_PY_VER}).")
    [ -n "${py_hint}" ] || py_hint="Python → ${PY_NEW_LINE}: winget install Python.Python.${PY_NEW_LINE} && PYTHON_LINE=${PY_NEW_LINE} bash scripts/setup_dev.sh --update"
  elif [ -n "${PY_LATEST}" ] && ver_gt "${LOCAL_PY}" "${PY_LATEST}" "${LOCAL_PY_VER}"; then
    minor_warns+=("Python: lokalnie ${LOCAL_PY_VER}, najnowsza poprawka to ${PY_LATEST} (serwer pobierze ${PY_LATEST}).")
  fi

  if [ -n "${NODE_LTS_LINE}" ] && ver_gt "${LOCAL_PY}" "${NODE_LTS_LINE}" "${LOCAL_NODE_LINE}"; then
    minor_warns+=("Node: dostępna nowsza linia LTS ${NODE_LTS_LINE} (lokalnie ${LOCAL_NODE}).")
    [ -n "${node_hint}" ] || node_hint="Node → LTS: winget install OpenJS.NodeJS.LTS && bash scripts/setup_dev.sh"
  elif [ -n "${NODE_LATEST}" ] && ver_gt "${LOCAL_PY}" "${NODE_LATEST}" "${LOCAL_NODE_VER}"; then
    minor_warns+=("Node: lokalnie ${LOCAL_NODE}, najnowsza poprawka to v${NODE_LATEST}.")
  fi

  if [ "${#major_warns[@]}" -gt 0 ] || [ "${#minor_warns[@]}" -gt 0 ]; then
    local c_warn="" c_reset=""
    if [ -t 1 ]; then c_warn=$'\033[33m'; c_reset=$'\033[0m'; fi
    printf '%s[!!] UWAGA — różnice wersji runtime:%s\n' "${c_warn}" "${c_reset}"
    local msg
    for msg in "${major_warns[@]}" "${minor_warns[@]}"; do
      printf '     • %s\n' "${msg}"
    done
    [ -n "${py_hint}" ] && printf '     → %s\n' "${py_hint}"
    [ -n "${node_hint}" ] && printf '     → %s\n' "${node_hint}"
  fi

  if [ "${#major_warns[@]}" -gt 0 ] && [ -t 0 ]; then
    local cont=""
    read -r -p "Czy mimo niezgodności wersji linii runtime kontynuować deploy na ${ENVIRONMENT}? [t/N] " cont || cont=""
    case "${cont}" in
      [tTyY]*) ;;
      *) echo "Deploy przerwany."; exit 1 ;;
    esac
  fi
}

check_deploy_runtime

if [ "${AUDIT}" = yes ]; then
  echo "==> [${ENVIRONMENT}] Pełny audyt bezpieczeństwa (lokalnie)"
  bash "${SCRIPT_DIR}/scripts/audit.sh"
fi

# Bramka jakości PRZED wysyłką (lokalnie): lint + typy + testy backendu i frontendu.
# Czerwony wynik = brak deployu — na test i na prod, bez flagi pomijającej.
# Testy nie zależą od backend/.env (profil config/test_profile.py). Szczegóły w skrypcie.
echo "==> [${ENVIRONMENT}] Bramka jakości (lokalnie, przed wysyłką)"
bash "${SCRIPT_DIR}/scripts/predeploy_check.sh"

# Python serwera = linia, na której właśnie przeszła bramka: minor z localhosta (na
# serwerze najnowsza poprawka tej linii). Zmiana linii = zmiana lokalnie, serwer za nią.
echo "==> [${ENVIRONMENT}] Python serwera: ${PYTHON_LINE}.x"

# Frontend: dokładnie ten build, na którym bramka przed chwilą przeszła test E2E (pnpm build w
# predeploy_check.sh, z node_modules = pnpm-lock.yaml); bundle nie zależy od środowiska
# (frontend nie czyta import.meta.env). Kopia w katalogu tymczasowym do spakowania.
echo "==> [${ENVIRONMENT}] Build frontendu (z bramki)"
BUILD_DIR="$(mktemp -d)"
trap 'rm -rf "${BUILD_DIR}"' EXIT
mkdir -p "${BUILD_DIR}/frontend"
cp -R "${SCRIPT_DIR}/frontend/dist" "${BUILD_DIR}/frontend/dist"
if [ ! -f "${BUILD_DIR}/frontend/dist/.vite/manifest.json" ]; then
  echo "BŁĄD: build bez frontend/dist/.vite/manifest.json (django-vite go wymaga)"
  exit 1
fi

echo "==> [${ENVIRONMENT}] Pakowanie źródeł (backend + frontend, z gotowym frontend/dist)"
# Sources first (their exclusions drop dot entries and the local dist), then the fresh
# build appended without exclusions — its manifest lives in dist/.vite/.
tar \
    --exclude='backend/.venv' \
    --exclude='frontend/node_modules' \
    --exclude='frontend/dist' \
    --exclude='**/__pycache__' \
    --exclude='*.pyc' \
    --exclude='**/.env' \
    --exclude='backend/db.sqlite3' \
    --exclude='backend/staticfiles' \
    --exclude='.*' \
    --owner=0 --group=0 --numeric-owner \
    -cf "/tmp/${ARCHIVE%.gz}" -C "${SCRIPT_DIR}" backend frontend
tar --owner=0 --group=0 --numeric-owner -rf "/tmp/${ARCHIVE%.gz}" -C "${BUILD_DIR}" frontend/dist
gzip -f "/tmp/${ARCHIVE%.gz}"

echo "==> [${ENVIRONMENT}] Wysyłka na ${CONN_DESC}:${APP_DIR}"
scp "${SCP_OPTS[@]}" "/tmp/${ARCHIVE}" "${SCP_DEST}"

echo "==> [${ENVIRONMENT}] Instalacja + migracje + (re)instalacja usługi systemd"
"${SSH_CMD[@]}" APP_DIR="${APP_DIR}" SERVICE="${SERVICE}" PORT="${PORT}" PYTHON_LINE="${PYTHON_LINE}" \
  LOCAL_NODE="${LOCAL_NODE}" LOCAL_PNPM="${LOCAL_PNPM}" \
  GUNICORN_WORKERS="${GUNICORN_WORKERS:-}" bash -s <<'REMOTE'
set -euo pipefail

# --- Python aplikacji w ~/.local/opt — bez roota, osobny dla każdej aplikacji ---
# Najnowsza poprawka linii z localhosta, wybrana z listy sum SHA-256 wydawcy
# (python-build-standalone — gotowy CPython z GitHub, ten sam, którego używa uv) i z nią
# sprawdzona; pobierana tylko przy nowym wydaniu. Stare wersje znikają po udanym smoke
# teście (na końcu).
OPT="${HOME}/.local/opt"
mkdir -p "${OPT}"
rm -rf "${OPT}"/.tmp.*
case "$(uname -m)" in
  x86_64)  PY_ARCH=x86_64-unknown-linux-gnu ;;
  aarch64) PY_ARCH=aarch64-unknown-linux-gnu ;;
  *) echo "BŁĄD: nieobsługiwana architektura $(uname -m)"; exit 1 ;;
esac

# $1 = checksum list URL, $2 = ERE of a file name → "sha256  name" of the newest match.
newest() {
  local sums
  sums="$(curl -fsSL "$1")" || { echo "BŁĄD: nie pobrano listy sum $1" >&2; return 1; }
  printf '%s\n' "${sums}" | grep -E "^[0-9a-f]{64}  $2\$" | sort -k2,2V | tail -n 1 || true
}
# $1 = archive URL, $2 = expected sha256, $3 = target dir (gets the archive's top folder).
install_verified() {
  local tmp
  tmp="$(mktemp -d "${OPT}/.tmp.XXXXXX")"
  curl -fsSL -o "${tmp}/pkg.tar.gz" "$1"
  if ! echo "$2  ${tmp}/pkg.tar.gz" | sha256sum -c --quiet - >/dev/null 2>&1; then
    echo "BŁĄD: suma SHA-256 się nie zgadza: $1"
    exit 1
  fi
  mkdir "${tmp}/out"
  tar -xzf "${tmp}/pkg.tar.gz" -C "${tmp}/out" --strip-components=1
  rm -rf "$3"
  mv "${tmp}/out" "$3"
  rm -rf "${tmp}"
}

PY_REL="$(newest "https://github.com/astral-sh/python-build-standalone/releases/latest/download/SHA256SUMS" \
  "cpython-${PYTHON_LINE%%.*}\.${PYTHON_LINE#*.}\.[0-9]+\+[0-9]+-${PY_ARCH}-install_only\.tar\.gz")"
if [ -z "${PY_REL}" ]; then echo "BŁĄD: brak wydania Pythona ${PYTHON_LINE}.x dla ${PY_ARCH}"; exit 1; fi
PY_FILE="${PY_REL##* }"
PY_BUILD="${PY_FILE#cpython-}"; PY_BUILD="${PY_BUILD%%-*}"   # e.g. 3.15.2+20261201
# The build date is part of the folder: the same CPython is rebuilt with patched
# dependencies (OpenSSL, SQLite) under a new date.
PY_HOME="${OPT}/python-${PY_BUILD/+/-}"
if [ ! -x "${PY_HOME}/bin/python3" ]; then
  echo "    instaluję Python ${PY_BUILD}"
  install_verified "https://github.com/astral-sh/python-build-standalone/releases/download/${PY_BUILD#*+}/${PY_FILE/+/%2B}" \
    "${PY_REL%% *}" "${PY_HOME}"
fi
echo "    Toolchain (${OPT}): $("${PY_HOME}/bin/python3" -V)"

cd "${APP_DIR}"

# Clean sync: a plain "tar -xzf" over the existing tree only *overwrites* files and
# leaves behind anything deleted from the repo. Extract into a staging dir, then
# mirror it into place with deletion, while preserving runtime artifacts that are NOT
# in the archive (.env, venv, uploaded media, Django static, the live frontend/dist).
rm -rf .deploy_stage
mkdir -p .deploy_stage
tar --no-same-owner -xzf "${SERVICE}-src.tar.gz" -C .deploy_stage
rm -f "${SERVICE}-src.tar.gz"
# The new build waits beside the live one until check --deploy and the migrations pass, then
# replaces frontend/dist and collectstatic copies it into staticfiles. The running gunicorn
# does not notice: with --preload its master parsed the manifest (django-vite) and indexed
# the static files (WhiteNoise) when it started; the restart picks both up.
rm -rf .deploy_dist
mv .deploy_stage/frontend/dist .deploy_dist

# From here on the new code is on disk while the database may still have the old schema (the
# migration comes after check --deploy): no reminders run on that mix until the end of a
# successful deploy (enable --now below). The running gunicorn keeps the old code in memory.
touch .deploy_unfinished  # until .deploy-runtime is written: --restart refuses to start that mix
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
systemctl --user stop "${SERVICE}-reminders.timer" 2>/dev/null || true
systemctl --user stop "${SERVICE}-deliver.timer" 2>/dev/null || true
systemctl --user stop "${SERVICE}-watch.timer" "${SERVICE}-report.timer" 2>/dev/null || true
# A stopped timer leaves its task running (at most TimeoutStartSec), and the watcher would mail
# about a break-in when it saw half of the new code
for task in watch report; do
  while [ "$(systemctl --user show -p ActiveState --value "${SERVICE}-${task}.service" 2>/dev/null)" = activating ]; do
    sleep 1
  done
done
trap 'echo "UWAGA: deploy przerwany po wgraniu nowego kodu. Działający proces ma starą wersję,"
      echo "  ale restart (np. po awarii) uruchomi nowy kod; timery przypomnień, wysyłki i strażnika logów wracają"
      echo "  dopiero pod koniec udanego deployu. Popraw przyczynę i uruchom deploy jeszcze raz."' ERR

if command -v rsync >/dev/null 2>&1; then
  rsync -a --delete \
    --exclude='.env' --exclude='.venv/' --exclude='media/' \
    --exclude='staticfiles/' \
    .deploy_stage/backend/ backend/
  # Media is merged (never --delete) so uploaded apartment covers are never wiped.
  [ -d .deploy_stage/backend/media ] && rsync -a .deploy_stage/backend/media/ backend/media/
  rsync -a --delete --exclude='/dist/' .deploy_stage/frontend/ frontend/
else
  # Fallback without rsync: move runtime artifacts aside, wipe the source trees so
  # deleted files disappear, drop the staged source in, then restore the artifacts.
  echo "    (rsync niedostępny — czyszczę drzewa źródeł metodą zapasową)"
  rm -rf .deploy_keep
  for p in backend/.env backend/.venv backend/media backend/staticfiles frontend/dist; do
    if [ -e "$p" ]; then mkdir -p ".deploy_keep/$(dirname "$p")"; mv "$p" ".deploy_keep/$p"; fi
  done
  rm -rf backend frontend
  mv .deploy_stage/backend backend
  mv .deploy_stage/frontend frontend
  for p in backend/.env backend/.venv backend/media backend/staticfiles frontend/dist; do
    if [ -e ".deploy_keep/$p" ]; then mkdir -p "$(dirname "$p")"; rm -rf "$p"; mv ".deploy_keep/$p" "$p"; fi
  done
  rm -rf .deploy_keep
fi
rm -rf .deploy_stage

if [ ! -f backend/.env ]; then
  echo "BŁĄD: brak ${APP_DIR}/backend/.env"
  echo "  Wzory .env* nie trafiają na serwer (archiwum pomija pliki z kropką)."
  echo "  Przygotuj plik lokalnie z backend/.env.example (wartości z linii \"Prod:\") i wklej go:"
  echo "    nano ${APP_DIR}/backend/.env   (komentarze tylko ASCII — bez polskich liter)"
  exit 1
fi

# --- Backend: venv + zależności + migracje ---
cd backend

# venv z Pythona toolchainu; nowa wersja (inny katalog) = venv od nowa.
# A venv cut off mid-creation already has pyvenv.cfg, so pip is checked as well. The programs in
# it (gunicorn, pip) start with the full path of its Python: a moved directory = built anew.
if ! grep -qxF "home = ${PY_HOME}/bin" .venv/pyvenv.cfg 2>/dev/null \
  || ! ./.venv/bin/python -m pip --version >/dev/null 2>&1 \
  || ! head -n 1 .venv/bin/pip 2>/dev/null | grep -qF "#!$(pwd -P)/.venv/bin/"; then
  echo "    (od)budowa venv → $("${PY_HOME}/bin/python3" -V)"
  rm -rf .venv
  "${PY_HOME}/bin/python3" -m venv .venv
fi

# Instalacja zależności — zawsze przez python -m pip. pip zostaje ten z Pythona
# toolchainu (archiwum sprawdzone SHA-256, nowszy z każdą poprawką Pythona): to on
# sprawdza sumy wszystkich paczek, więc nie pobieramy go osobno bez sumy.
echo "    venv: $(./.venv/bin/python -V), $(./.venv/bin/python -m pip --version)"
# Exactly the locked versions, each checked against its SHA-256 (lock: setup_dev.sh --update).
./.venv/bin/python -m pip install --quiet --require-hashes -r requirements-lock.txt

# Kontrola konfiguracji na PRAWDZIWYM backend/.env — przed migracją i restartem.
echo "    Kontrola konfiguracji (manage.py check --deploy)"
# .env musi byc w UTF-8: znak wklejony przez terminal SSH ze schowka Windows (np.
# dlugi myslnik) trafia jako pojedynczy bajt cp1252 i Django pada na starcie z
# UnicodeDecodeError, zanim cokolwiek sprawdzi. Wskaz linie zamiast tracebacku.
if ! ./.venv/bin/python -c '
import sys
data = open(".env", "rb").read()
try:
    data.decode("utf-8")
except UnicodeDecodeError as exc:
    line = data[: exc.start].count(bytes([10])) + 1
    print(f"BŁĄD: backend/.env nie jest w UTF-8 - linia {line}, bajt {data[exc.start]:#04x}.")
    sys.exit(1)
'; then
  echo "  Popraw tę linię: nano ${APP_DIR}/backend/.env (komentarze tylko ASCII, bez polskich liter"
  echo "  i długich myślników), albo zamień długi myślnik:"
  echo "    LC_ALL=C sed -i 's/\x97/-/g' ${APP_DIR}/backend/.env"
  exit 1
fi
./.venv/bin/python manage.py check --deploy

# Nowe migracje = najpierw kopia bazy (ten sam skrypt co codzienny timer, ~/backups) na wypadek
# zepsutych danych (powrót: README, „Serwer”, krok 5). Nieudana kopia przerywa deploy, zanim
# schemat się zmieni (backup_db.sh wysyła też alert do superuserów). migrate --check kończy się
# błędem także bez połączenia z bazą: wtedy pada też kopia, a deploy staje jak na migracji.
if ! ./.venv/bin/python manage.py migrate --check >/dev/null 2>&1; then
  if command -v pg_dump >/dev/null 2>&1; then
    echo "    Niezastosowane migracje (albo brak połączenia z bazą): kopia bazy (scripts/backup_db.sh)"
    bash scripts/backup_db.sh
  else
    echo "    UWAGA: nowe migracje bez kopii bazy (brak pg_dump na serwerze, README: Serwer, krok 1)"
  fi
fi

# Migracje
./.venv/bin/python manage.py migrate --noinput

cd ..

# Frontend arrives built (.deploy_dist); the package store and npm/pnpm caches from the
# times it was built here are not used.
rm -rf "${APP_DIR}/.pnpm-store" "${HOME}/.npm" "${XDG_CACHE_HOME:-${HOME}/.cache}/pnpm"

# --- Build frontendu na miejsce + statyka dla WhiteNoise (DEBUG=False) ---
# collectstatic: admin + frontend/dist (STATICFILES_DIRS) do backend/staticfiles z kopiami
# .gz; pliki poprzednich buildów zostają (otwarta stara karta dalej ładuje swoje skrypty).
rm -rf frontend/dist
mv .deploy_dist frontend/dist
./backend/.venv/bin/python backend/manage.py collectstatic --noinput

# --- Usługi użytkownika systemd (utwórz/odśwież idempotentnie) ---
# Unity w ~/.config/systemd/user, sterowane `systemctl --user` (bez roota). Działają bez
# sesji SSH i startują z serwerem dzięki linger (sprawdzone przed wysyłką).
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
UNIT_DIR="${HOME}/.config/systemd/user"
mkdir -p "${UNIT_DIR}"
SCTL=(systemctl --user)

write_unit() {  # $1=nazwa unitu, $2=treść
  printf '%s\n' "$2" > "${UNIT_DIR}/$1"
}

write_unit "${SERVICE}.service" "[Unit]
Description=FlatFlow (${SERVICE}) — gunicorn

[Service]
WorkingDirectory=${APP_DIR}/backend
# --bind [::]: dual-stack (IPv6 + IPv4 when bindv6only=0); adding 0.0.0.0 fails with EADDRINUSE.
# --workers 2: mikr.us VPS is RAM-constrained.
# --max-requests/jitter: recycle each worker periodically so its RSS can't ratchet
#   upward indefinitely until the box OOMs.
# --preload: load the app once in the master so workers share code pages (COW),
#   lowering total RSS across workers. Also the deploy relies on it: the master parsed the
#   frontend manifest and indexed the static files at start, so workers recycled by
#   --max-requests keep serving the build of that start (W16); the port opens only after
#   the app is loaded, hence smoke_live --wait.
#   The workers also share the counter of requests made before the fork (config/middleware.py).
ExecStart=${APP_DIR}/backend/.venv/bin/gunicorn config.wsgi:application --bind [::]:${PORT} --workers ${GUNICORN_WORKERS:-2} --timeout 60 --max-requests 500 --max-requests-jitter 50 --preload
# sudo, su, crontab and other setuid programs give nothing to a process started from here
NoNewPrivileges=yes
Restart=always
RestartSec=3

[Install]
WantedBy=default.target"

"${SCTL[@]}" daemon-reload
"${SCTL[@]}" enable --quiet "${SERVICE}"
"${SCTL[@]}" restart "${SERVICE}"
sleep 1
"${SCTL[@]}" --no-pager --lines=5 status "${SERVICE}" || true

# --- Zadania okresowe (timer użytkownika systemd, co 15 min) ---
# Przypomnienia (zaległe płatności, sprzątanie niedziela 18:00 / dzień 08:00, serwis,
# wywóz śmieci od 18:00 dnia poprzedniego)
# oraz czyszczenie: demo, sesje, zapisy logowania, statystyki. Czyszczenie pierwsze: nieudane
# przypomnienie przerywa łańcuch, a okresy podaje polityka prywatności.
REMIND_SVC="${SERVICE}-reminders"
write_unit "${REMIND_SVC}.service" "[Unit]
Description=FlatFlow (${SERVICE}) — przypomnienia i zadania okresowe

[Service]
Type=oneshot
TimeoutStartSec=10min
WorkingDirectory=${APP_DIR}/backend
ExecStart=/bin/sh -c './.venv/bin/python manage.py prune_demo && ./.venv/bin/python manage.py clearsessions && ./.venv/bin/python manage.py prune_auth && ./.venv/bin/python manage.py prune_usage && ./.venv/bin/python manage.py send_reminders'"

write_unit "${REMIND_SVC}.timer" "[Unit]
Description=FlatFlow (${SERVICE}) — przypomnienia co 15 min

[Timer]
OnCalendar=*:0/15
Persistent=true

[Install]
WantedBy=timers.target"

"${SCTL[@]}" daemon-reload
"${SCTL[@]}" enable --quiet --now "${REMIND_SVC}.timer"
echo "    Zadania okresowe: timer ${REMIND_SVC}.timer (co 15 min)"

# --- Wysyłka powiadomień Telegram / WhatsApp (timer co minutę, K2 Etapu 7) ---
# Kolejka NotificationDelivery: ponowienia po 1, 5 i 30 min. Bez TELEGRAM_BOT_TOKEN kanał
# Telegram jest wyłączony; FIELD_ENCRYPTION_KEYS (WhatsApp) jest na serwerze wymagany (E008).
DELIVER_SVC="${SERVICE}-deliver"
write_unit "${DELIVER_SVC}.service" "[Unit]
Description=FlatFlow (${SERVICE}) — wysyłka powiadomień Telegram / WhatsApp

[Service]
Type=oneshot
TimeoutStartSec=10min
WorkingDirectory=${APP_DIR}/backend
ExecStart=${APP_DIR}/backend/.venv/bin/python manage.py deliver_notifications"

write_unit "${DELIVER_SVC}.timer" "[Unit]
Description=FlatFlow (${SERVICE}) — wysyłka powiadomień co minutę

[Timer]
OnCalendar=*:*:00
Persistent=false

[Install]
WantedBy=timers.target"

"${SCTL[@]}" daemon-reload
"${SCTL[@]}" enable --quiet --now "${DELIVER_SVC}.timer"
echo "    Powiadomienia zewnętrzne: timer ${DELIVER_SVC}.timer (co minutę)"

# --- Codzienna kopia bazy (timer użytkownika, bez roota) ---
# backend/scripts/backup_db.sh: pg_dump do ~/backups/<katalog aplikacji>, kopie starsze niż
# 29 dni są usuwane (kopie do 30 dni), błąd = alert do właściciela.
# Test odtworzenia: bash backend/scripts/restore_check.sh
BACKUP_SVC="${SERVICE}-backup"
if command -v pg_dump >/dev/null 2>&1; then
  write_unit "${BACKUP_SVC}.service" "[Unit]
Description=FlatFlow (${SERVICE}) — kopia bazy danych

[Service]
Type=oneshot
TimeoutStartSec=10min
WorkingDirectory=${APP_DIR}/backend
ExecStart=/bin/bash ${APP_DIR}/backend/scripts/backup_db.sh"

  write_unit "${BACKUP_SVC}.timer" "[Unit]
Description=FlatFlow (${SERVICE}) — kopia bazy raz dziennie

[Timer]
OnCalendar=*-*-* 03:30:00
RandomizedDelaySec=10min
Persistent=true

[Install]
WantedBy=timers.target"

  "${SCTL[@]}" daemon-reload
  "${SCTL[@]}" enable --quiet --now "${BACKUP_SVC}.timer"
  echo "    Kopia bazy: timer ${BACKUP_SVC}.timer (codziennie ok. 03:30, katalog ~/backups)"
else
  echo "    UWAGA: brak pg_dump na serwerze - kopie bazy NIE dzialaja. Root musi zainstalowac klienta"
  echo "    PostgreSQL w wersji NIE NIZSZEJ niz serwer bazy (pg_dump odmawia zrzutu z nowszego serwera)."
fi

# --- Strażnik logów (E18, E24 Etapu 14) ---
# watch: co 10 min patrzy na ostatnią godzinę, mail tylko przy błędach, podejrzanym ruchu albo
# plikach zmienionych po deployu (kod, .env, klucze SSH, unity).
# report: codziennie; brak maila = padły timery, poczta albo serwer. TimeoutStartSec w każdym
# zadaniu: zawieszone ma się skończyć błędem, który strażnik widzi.
# Bez NoNewPrivileges: crontab (setgid) nie przeczytałby wtedy crontaba, a strażnik widziałby pusty.
WATCH_SVC="${SERVICE}-watch"
REPORT_SVC="${SERVICE}-report"
write_unit "${WATCH_SVC}.service" "[Unit]
Description=FlatFlow (${SERVICE}) — strażnik logów

[Service]
Type=oneshot
TimeoutStartSec=10min
WorkingDirectory=${APP_DIR}/backend
ExecStart=${APP_DIR}/backend/.venv/bin/python manage.py watch_log --service ${SERVICE}"

write_unit "${WATCH_SVC}.timer" "[Unit]
Description=FlatFlow (${SERVICE}) — strażnik logów co 10 min

[Timer]
OnCalendar=*:0/10
AccuracySec=1s
Persistent=false

[Install]
WantedBy=timers.target"

write_unit "${REPORT_SVC}.service" "[Unit]
Description=FlatFlow (${SERVICE}) — raport dzienny

[Service]
Type=oneshot
TimeoutStartSec=10min
WorkingDirectory=${APP_DIR}/backend
ExecStart=${APP_DIR}/backend/.venv/bin/python manage.py watch_log --service ${SERVICE} --daily"

write_unit "${REPORT_SVC}.timer" "[Unit]
Description=FlatFlow (${SERVICE}) — raport dzienny o 08:05

[Timer]
OnCalendar=*-*-* 08:05:00
Persistent=true

[Install]
WantedBy=timers.target"

"${SCTL[@]}" daemon-reload
"${SCTL[@]}" enable --quiet "${WATCH_SVC}.timer" "${REPORT_SVC}.timer"

# What is installed now: the next deploy compares the versions, and watch_log reports files changed
# after this one. So: after everything above, before the watcher starts.
SRV_PY_CUR="$("${APP_DIR}/backend/.venv/bin/python" -c 'import platform, sys; sys.stdout.write(platform.python_version())' | tr -d '\r')"
printf 'python=%s\npython_build=%s\nnode=%s\npnpm=%s\n' \
  "${SRV_PY_CUR}" "${PY_BUILD}" "${LOCAL_NODE}" "${LOCAL_PNPM}" > "${APP_DIR}/.deploy-runtime"
chmod 600 "${APP_DIR}/.deploy-runtime"
rm -f "${APP_DIR}/.deploy_unfinished"

"${SCTL[@]}" start "${WATCH_SVC}.timer" "${REPORT_SVC}.timer"
echo "    Strażnik logów: timery ${WATCH_SVC}.timer (co 10 min) i ${REPORT_SVC}.timer (raport o 08:05)"

# --- Smoke test żywej usługi na prawdziwym backend/.env (tylko odczyt) ---
# Błąd = deploy kończy się błędem. Brak automatycznego wycofania — sprawdź logi:
#   journalctl --user -u ${SERVICE} -n 100
echo "    Smoke test (manage.py smoke_live --wait 30 --probes)"
# [::1]: gunicorn binds [::], which always covers IPv6 loopback (IPv4 only when bindv6only=0)
./backend/.venv/bin/python backend/manage.py smoke_live --base-url "http://[::1]:${PORT}" --wait 30 --probes
trap - ERR  # deployed: the warning about a half-finished deploy no longer applies

# Older Pythons (the restarted services and the venv use the current one) and Node
# from earlier builds.
for old in "${OPT}"/node-v* "${OPT}"/python-*; do
  if [ -e "${old}" ] && [ "${old}" != "${PY_HOME}" ]; then
    rm -rf "${old}"
  fi
done
REMOTE

echo "==> [${ENVIRONMENT}] Gotowe (usługa ${SERVICE}, port ${PORT}; adres: SITE_URL z backend/.env, wyżej w smoke teście)"
LAST_AUDIT="$(cat "${LAST_AUDIT_FILE}" 2>/dev/null || echo "nigdy")"
if [ "${AUDIT}" = yes ]; then
  echo "    Pełny audyt: wykonany, OK (${LAST_AUDIT})"
else
  echo "    Pełny audyt: pominięty (ostatni udany: ${LAST_AUDIT})"
fi
echo ""
echo "    Test kopii bazy (uruchom sam; kopia + odtworzenie do tymczasowej bazy, ~/backups):"
echo "      ${SSH_CMD[*]} 'cd ${APP_DIR}/backend && bash scripts/backup_db.sh && bash scripts/restore_check.sh'"
