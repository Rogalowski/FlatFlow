"""``manage.py export_openapi``: the API schema for the frontend's TypeScript types.

After any change of the API schemas: ``manage.py export_openapi``, then ``pnpm api:types`` in
``frontend/`` (product rule 5). ``config/tests/test_frontend.py`` fails while the file is
out of date.
"""

import json
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandParser

from config.api import api

SCHEMA_PATH = settings.FRONTEND_DIR / "src" / "api" / "openapi.json"


def schema_json() -> str:
    """The OpenAPI document as stable, readable JSON."""
    return json.dumps(api.get_openapi_schema(), indent=2, ensure_ascii=False) + "\n"


class Command(BaseCommand):
    help = "Write the OpenAPI schema of /api/ to frontend/src/api/openapi.json."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--output", type=Path, default=SCHEMA_PATH)

    def handle(self, *args: Any, output: Path, **options: Any) -> None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(schema_json(), encoding="utf-8", newline="\n")
        self.stdout.write(f"Wrote {output}")
