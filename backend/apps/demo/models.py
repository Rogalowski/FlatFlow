"""The public demo (stage 14): every visitor gets a copy of the example apartments for a day."""

from django.db import models


class DemoCopy(models.Model):
    """One visitor's copy: the people in it point here (``User.demo``), the apartments are theirs.
    It goes away with everything in it at ``expires_at`` (``apps.demo.services.prune``)."""

    # The visitor's address (IPv6: its /64), only for the limit of copies per network
    network = models.CharField(max_length=45, db_index=True)
    writes = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name_plural = "demo copies"

    def __str__(self) -> str:
        return f"demo {self.pk} until {self.expires_at}"
