"""Print ``export PG*=...`` lines for the database in ``backend/.env``.

Used by ``backup_db.sh`` / ``restore_check.sh`` so the password travels in the
environment of the process (readable by its owner only) and never in a command
line (visible to every user in ``ps``). Parsed by the same library as Django.
"""

from __future__ import annotations

import shlex
from pathlib import Path

import environ

env = environ.Env()
environ.Env.read_env(str(Path(__file__).resolve().parent.parent / ".env"))
db = env.db("DATABASE_URL")
options = db.get("OPTIONS") or {}
pairs = {
    "PGHOST": db.get("HOST"),
    "PGPORT": db.get("PORT"),
    "PGUSER": db.get("USER"),
    "PGPASSWORD": db.get("PASSWORD"),
    "PGDATABASE": db.get("NAME"),
    "PGSSLMODE": options.get("sslmode"),
}
for key, value in pairs.items():
    if value:
        print(f"export {key}={shlex.quote(str(value))}")
