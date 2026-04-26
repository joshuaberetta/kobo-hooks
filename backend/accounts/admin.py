from django.contrib import admin
from .models import KoboConnection


@admin.register(KoboConnection)
class KoboConnectionAdmin(admin.ModelAdmin):
    list_display = ['label', 'user', 'server', 'validated', 'created_at']
    list_filter = ['server', 'validated']
    search_fields = ['label', 'user__username']
