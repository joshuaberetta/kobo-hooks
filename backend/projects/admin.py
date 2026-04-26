from django.contrib import admin
from .models import MonitoredProject


@admin.register(MonitoredProject)
class MonitoredProjectAdmin(admin.ModelAdmin):
    list_display = ['name', 'kobo_uid', 'connection', 'active', 'last_polled_at']
    list_filter = ['active']
    search_fields = ['name', 'kobo_uid']
