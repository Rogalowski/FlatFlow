from django.apps import AppConfig


class ProjectConfig(AppConfig):
    """The project package as an app: its commands, templates and deployment checks."""

    name = "config"

    def ready(self) -> None:
        from config import checks  # noqa: F401 (registers the checks)
