#!/usr/bin/env bash
#
# FlatFlow — bramka jakości przed deployem.
#
# Wywołuje ją deploy.sh przed spakowaniem i wysłaniem źródeł; czerwony wynik
# przerywa deploy (test i prod, bez flagi pomijającej). Można odpalić ręcznie:
#   bash scripts/predeploy_check.sh
#
# Backend:  ruff check, ruff format --check, mypy (strict), pytest
# Frontend: node_modules = pnpm-lock.yaml, pnpm check (vue-tsc + eslint + vitest +
#           src/api/schema.d.ts zgodny z src/api/openapi.json)
# E2E:      pnpm build, pytest -m e2e (Playwright: Chromium z setup_dev.sh)
#
# Testy backendu działają na przypiętym profilu config/test_profile.py, więc wynik nie
# zależy od kluczy w backend/.env (lokalnych ani serwerowych). Z .env brane jest
# tylko połączenie z bazą: wymagany działający lokalny PostgreSQL, bo pytest
# zakłada tymczasową bazę test_*. Bramka sprawdza drzewo robocze — dokładnie to,
# co deploy.sh zaraz spakuje (także niezacommitowane zmiany).
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# venv: Windows (Git Bash) → .venv/Scripts/python.exe, Linux/macOS → .venv/bin/python
PY=""
for candidate in "${ROOT}/backend/.venv/Scripts/python.exe" "${ROOT}/backend/.venv/bin/python"; do
  if [ -x "${candidate}" ]; then PY="${candidate}"; break; fi
done
if [ -z "${PY}" ]; then
  echo "BŁĄD: brak backend/.venv — uruchom: bash scripts/setup_dev.sh" >&2
  exit 1
fi
command -v pnpm >/dev/null || { echo "BŁĄD: brak pnpm — uruchom: bash scripts/setup_dev.sh" >&2; exit 1; }

step() { echo "    → $*"; }

echo "==> Bramka jakości: backend"
cd "${ROOT}/backend"
# The server installs only the lock, so a requirement added or re-ranged in
# requirements*.txt without regenerating it would silently never reach the server;
# and the tests below must run on exactly the versions the server will install.
step "requirements-lock.txt: zgodny z requirements*.txt i zainstalowany w backend/.venv"
"${PY}" - <<'PYEOF'
import pathlib
import re
import sys
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as installed_version

from packaging.markers import Marker
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version

pin = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;\\]+)(?:\s*;\s*([^\\]+?))?\s*\\?$")
locked = {}
stale = []
for line in pathlib.Path("requirements-lock.txt").read_text(encoding="utf-8").splitlines():
    m = pin.match(line)
    if not m:
        continue
    locked[canonicalize_name(m[1])] = m[2]
    if m[3] and not Marker(m[3]).evaluate():
        continue
    try:
        have = installed_version(m[1])
    except PackageNotFoundError:
        have = ""
    if not have or Version(have) != Version(m[2]):
        stale.append(f"{m[1]}=={m[2]} (venv: {have or 'brak'})")
if stale:
    print("BLAD: backend/.venv nie odpowiada requirements-lock.txt - uruchom: bash scripts/setup_dev.sh")
    print("\n".join("      " + s for s in stale))
    sys.exit(1)
problems = []
for name in ("requirements.txt", "requirements-prod.txt"):
    for raw in pathlib.Path(name).read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        req = Requirement(line)
        version = locked.get(canonicalize_name(req.name))
        if version is None or not req.specifier.contains(version, prereleases=True):
            problems.append(f"{name}: {line} (lock: {version or 'brak'})")
if problems:
    print("BLAD: requirements-lock.txt nieaktualny - uruchom: bash scripts/setup_dev.sh --update")
    print("\n".join("      " + p for p in problems))
    sys.exit(1)
PYEOF
step "ruff check";          "${PY}" -m ruff check .
step "ruff format --check"; "${PY}" -m ruff format --check .
# The django-stubs plugin loads the settings: the test profile, not the keys of backend/.env
step "mypy";                FLATFLOW_TEST_PROFILE=1 "${PY}" -m mypy .
step "pytest";              "${PY}" -m pytest -q

echo "==> Bramka jakości: frontend"
cd "${ROOT}/frontend"
# deploy.sh builds the shipped frontend from this node_modules, so the checks and the
# build must run on exactly pnpm-lock.yaml (a matching tree is a no-op; a lock out of
# step with package.json fails here). CI=true: a tree that must be rebuilt (new pnpm,
# moved store) is rebuilt instead of pnpm asking — and failing without a terminal.
step "pnpm install --frozen-lockfile"; CI=true pnpm install --frozen-lockfile --reporter=silent
step "pnpm check";          pnpm check

# The browser test runs on a fresh local build of the same sources deploy.sh ships.
echo "==> Bramka jakości: E2E (Playwright na buildzie frontendu)"
step "pnpm build";          pnpm build --logLevel warn
cd "${ROOT}/backend"
step "pytest -m e2e";       "${PY}" -m pytest -q -m e2e e2e

echo "==> Bramka jakości: OK"
