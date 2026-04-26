from django.db import models
from django.conf import settings
from encrypted_model_fields.fields import EncryptedCharField


class KoboConnection(models.Model):
    SERVER_CHOICES = [
        ('global', 'Global (kf.kobotoolbox.org)'),
        ('eu', 'EU (eu.kobotoolbox.org)'),
        ('custom', 'Custom'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='kobo_connections',
    )
    label = models.CharField(max_length=100)
    server = models.CharField(max_length=10, choices=SERVER_CHOICES)
    custom_url = models.URLField(blank=True)
    api_key = EncryptedCharField(max_length=512)
    validated = models.BooleanField(default=False)
    validated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [['user', 'label']]

    def __str__(self):
        return f'{self.user.username} — {self.label}'

    @property
    def base_url(self):
        return {
            'global': 'https://kf.kobotoolbox.org',
            'eu': 'https://eu.kobotoolbox.org',
        }.get(self.server) or self.custom_url
