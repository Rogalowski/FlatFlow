from django.contrib.staticfiles.management.commands.runserver import Command as RunserverCommand


class Command(RunserverCommand):
    """``runserver`` on FlatFlow's local port 40088, so it does not clash with other projects."""

    default_port = "40088"
