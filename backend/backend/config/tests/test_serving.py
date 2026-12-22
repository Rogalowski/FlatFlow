"""Files the server answers itself (no Nginx in front, W1 of stage 5): the frontend build with
the admin files through WhiteNoise, uploaded covers through Django. The pytest profile runs
without DEBUG, like the server."""

from pathlib import Path

from django.core.management import call_command
from django.test import Client
from pytest_django import Settings


def test_frontend_build_is_collected_and_served_compressed(
    client: Client, settings: Settings, tmp_path: Path
) -> None:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "assets" / "main-abc123.js").write_text("console.log('flatflow');\n" * 200)
    (dist / ".vite").mkdir()
    (dist / ".vite" / "manifest.json").write_text("{}")
    settings.STATICFILES_DIRS = [dist]
    settings.STATIC_ROOT = tmp_path / "staticfiles"

    call_command("collectstatic", interactive=False, verbosity=0, ignore_patterns=["admin"])

    assert (settings.STATIC_ROOT / "assets" / "main-abc123.js.gz").exists()
    assert not (settings.STATIC_ROOT / ".vite").exists()  # the manifest stays in dist
    response = client.get("/static/assets/main-abc123.js", HTTP_ACCEPT_ENCODING="gzip")
    assert response.status_code == 200
    assert response["Content-Encoding"] == "gzip"
    assert response["Content-Type"].startswith("text/javascript")
    assert "immutable" not in response["Cache-Control"]  # no content hash of Vite in the name

    (dist / "assets" / "main-DpVT_d-E.js").write_text("console.log('hashed');\n")
    call_command("collectstatic", interactive=False, verbosity=0, ignore_patterns=["admin"])
    response = Client().get("/static/assets/main-DpVT_d-E.js")  # WhiteNoise indexes at start
    assert response.status_code == 200
    assert "immutable" in response["Cache-Control"]


def test_covers_are_served_without_debug(
    client: Client, settings: Settings, tmp_path: Path
) -> None:
    settings.MEDIA_ROOT = tmp_path
    (tmp_path / "covers").mkdir()
    (tmp_path / "covers" / "abc.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (tmp_path.parent / "secret.txt").write_text("x")

    response = client.get("/media/covers/abc.png")
    assert response.status_code == 200
    assert response["Content-Type"] == "image/png"
    assert response["X-Content-Type-Options"] == "nosniff"
    assert response["Cache-Control"] == "private, max-age=86400"
    for path in ("/media/covers/", "/media/covers/none.png"):
        assert client.get(path).status_code == 404, path
    assert client.get("/media/../secret.txt").status_code == 400  # SuspiciousFileOperation
