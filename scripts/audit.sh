#!/usr/bin/env bash
#
# FlatFlow — pełny audyt bezpieczeństwa (lokalnie, na żądanie).
#
# Uruchamiany przez deploy.sh (pytanie [t/N] albo --with-audit / --audit-only)
# i przez scripts/setup_dev.sh --update; można też ręcznie:
#   bash scripts/audit.sh
#
# Blokuje (kod wyjścia 1):
#   - pip-audit na backend/requirements-lock.txt — dokładnie te wersje instaluje
#     serwer (lista PyPI/OSV nie podaje wagi, więc blokuje każda znana podatność;
#     wyjątek tylko świadomie: PIP_AUDIT_IGNORE="ID1 ID2"),
#   - pnpm audit --prod od poziomu high — kod, który trafia do przeglądarek,
#   - bandit (backend, waga medium+) — błędy bezpieczeństwa we własnym kodzie,
#   - gitleaks (hook z .pre-commit-config.yaml, wszystkie pliki) — sekrety w repo;
#     bez pre-commit krok jest pominięty z komunikatem.
# Tylko raport: podatności narzędzi frontendu (devDependencies) i paczki
# z nowszą wersją (aktualizacja: bash scripts/setup_dev.sh --update).
#
# Data ostatniego udanego audytu: .last-audit w katalogu repo (poza gitem).
#
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY=""
for candidate in "${ROOT}/backend/.venv/Scripts/python.exe" "${ROOT}/backend/.venv/bin/python"; do
  if [ -x "${candidate}" ]; then PY="${candidate}"; break; fi
done
if [ -z "${PY}" ]; then
  echo "BŁĄD: brak backend/.venv — uruchom: bash scripts/setup_dev.sh" >&2
  exit 1
fi
command -v pnpm >/dev/null || { echo "BŁĄD: brak pnpm — uruchom: bash scripts/setup_dev.sh" >&2; exit 1; }

FAILED=()
step() { echo "    → $*"; }

echo "==> Audyt: zależności backendu (pip-audit, requirements-lock.txt)"
IGNORE=()
for id in ${PIP_AUDIT_IGNORE:-}; do IGNORE+=(--ignore-vuln "${id}"); done
if ! "${PY}" -m pip_audit --progress-spinner off --disable-pip --require-hashes \
    -r "${ROOT}/backend/requirements-lock.txt" "${IGNORE[@]}"; then
  FAILED+=("pip-audit")
fi

echo "==> Audyt: zależności frontendu (pnpm audit)"
cd "${ROOT}/frontend" || exit 1
step "paczki w przeglądarce (--prod, blokuje od high)"
if ! pnpm audit --prod --audit-level high; then FAILED+=("pnpm audit --prod"); fi
step "narzędzia budowania i testów (tylko raport)"
pnpm audit --audit-level high 2>&1 | tail -n 2 || true

echo "==> Audyt: własny kod backendu (bandit, waga medium+)"
cd "${ROOT}/backend" || exit 1
if ! "${PY}" -m bandit -c pyproject.toml -r . -ll -q; then FAILED+=("bandit"); fi

echo "==> Audyt: sekrety w repozytorium (gitleaks przez pre-commit)"
cd "${ROOT}" || exit 1
# The hook from .pre-commit-config.yaml, on every tracked file (not only the next commit)
PRE_COMMIT=()  # an array: the venv path has spaces (FlatFlow — kopia)
if "${PY}" -m pre_commit --version >/dev/null 2>&1; then
  PRE_COMMIT=("${PY}" -m pre_commit)
elif command -v pre-commit >/dev/null; then
  PRE_COMMIT=(pre-commit)
fi
if [ "${#PRE_COMMIT[@]}" -eq 0 ]; then
  step "pominięte: brak pre-commit (instalacja: pip install pre-commit, potem pre-commit install)"
elif [ ! -d "${ROOT}/.git" ]; then
  step "pominięte: katalog nie jest repozytorium gita"
elif ! "${PRE_COMMIT[@]}" run gitleaks --all-files; then
  FAILED+=("gitleaks")
fi

echo "==> Raport: paczki frontendu z nowszą wersją (bez blokady)"
cd "${ROOT}/frontend" || exit 1
pnpm outdated || true

if [ "${#FAILED[@]}" -gt 0 ]; then
  echo "==> Audyt: BŁĄD (${FAILED[*]})"
  echo "    Aktualizacja w zakresie wersji głównej: bash scripts/setup_dev.sh --update"
  exit 1
fi
date '+%Y-%m-%d %H:%M' > "${ROOT}/.last-audit"
echo "==> Audyt: OK ($(cat "${ROOT}/.last-audit"))"
