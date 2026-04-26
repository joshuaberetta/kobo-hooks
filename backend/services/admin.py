from django.contrib import admin
from .models import WebhookService, DeliveryLog


@admin.register(WebhookService)
class WebhookServiceAdmin(admin.ModelAdmin):
    list_display = ['label', 'action', 'project', 'target_url', 'active', 'created_at']
    list_filter = ['active', 'action']
    search_fields = ['label', 'target_url']


@admin.register(DeliveryLog)
class DeliveryLogAdmin(admin.ModelAdmin):
    list_display = ['service', 'action', 'status', 'response_code', 'attempted_at', 'duration_ms']
    list_filter = ['status', 'action']
    search_fields = ['kobo_event_id']
