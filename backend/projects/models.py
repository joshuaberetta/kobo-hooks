from django.db import models


class MonitoredProject(models.Model):
    connection = models.ForeignKey(
        'accounts.KoboConnection',
        on_delete=models.CASCADE,
        related_name='monitored_projects',
    )
    kobo_uid = models.CharField(max_length=100)
    name = models.CharField(max_length=255)
    poll_interval_seconds = models.IntegerField(default=60)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_polled_at = models.DateTimeField(null=True, blank=True)
    last_cursor_date = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = [['connection', 'kobo_uid']]

    def __str__(self):
        return f'{self.name} ({self.kobo_uid})'
