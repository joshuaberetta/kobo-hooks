from django.db import models
from encrypted_model_fields.fields import EncryptedTextField


class WebhookService(models.Model):
    project = models.ForeignKey(
        'projects.MonitoredProject',
        on_delete=models.CASCADE,
        related_name='services',
    )
    label = models.CharField(max_length=100)
    action = models.CharField(max_length=50)
    target_url = models.URLField()
    custom_headers = EncryptedTextField(blank=True, default='{}')
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.label} — {self.action}'


class DeliveryLog(models.Model):
    STATUS_CHOICES = [
        ('success', 'Success'),
        ('failed', 'Failed'),
    ]

    service = models.ForeignKey(
        WebhookService,
        on_delete=models.CASCADE,
        related_name='delivery_logs',
    )
    kobo_event_id = models.CharField(max_length=64, db_index=True)
    action = models.CharField(max_length=50)
    payload = models.JSONField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)
    response_code = models.IntegerField(null=True, blank=True)
    response_body = models.TextField(blank=True)
    attempted_at = models.DateTimeField(auto_now_add=True)
    duration_ms = models.IntegerField(null=True, blank=True)

    class Meta:
        unique_together = [['service', 'kobo_event_id']]

    def __str__(self):
        return f'{self.service.label} / {self.kobo_event_id[:8]} — {self.status}'
