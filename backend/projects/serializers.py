from rest_framework import serializers
from .models import MonitoredProject


class MonitoredProjectSerializer(serializers.ModelSerializer):
    connection_label = serializers.ReadOnlyField(source='connection.label')
    connection_server = serializers.ReadOnlyField(source='connection.server')
    base_url = serializers.ReadOnlyField(source='connection.base_url')

    class Meta:
        model = MonitoredProject
        fields = [
            'id', 'connection', 'connection_label', 'connection_server',
            'base_url', 'kobo_uid', 'name', 'poll_interval_seconds',
            'active', 'created_at', 'last_polled_at', 'last_cursor_date',
        ]
        read_only_fields = ['connection', 'created_at', 'last_polled_at', 'last_cursor_date']
