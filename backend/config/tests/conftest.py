import json
from pathlib import Path

import pytest
from pytest_django import Settings


@pytest.fixture
def vite_build(settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A fake Vite manifest with both entries (the app, the public pages' stylesheet), so the
    pages render without `pnpm build`."""
    manifest = tmp_path / "manifest.json"
    entries = {
        "src/main.ts": {"file": "assets/main-abc123.js", "src": "src/main.ts", "isEntry": True},
        "src/public.ts": {
            "file": "assets/public-def456.js",
            "src": "src/public.ts",
            "isEntry": True,
            "css": ["assets/public-def456.css"],
        },
    }
    manifest.write_text(json.dumps(entries), encoding="utf-8")
    settings.DJANGO_VITE = {"default": {"dev_mode": False, "manifest_path": manifest}}
    # django-vite keeps one loader per process: start from these settings, restore it afterwards
    monkeypatch.setattr("django_vite.core.asset_loader.DjangoViteAssetLoader._instance", None)
    return manifest
