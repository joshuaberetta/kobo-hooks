from rest_framework import serializers
from .models import WebhookService, DeliveryLog


class WebhookServiceSerializer(serializers.ModelSerializer):
    project_name = serializers.ReadOnlyField(source='project.name')
    custom_headers = serializers.CharField(default='{}')

    class Meta:
        model = WebhookService
        fields = [
            'id', 'project', 'project_name', 'label', 'action',
            'target_url', 'custom_headers', 'active', 'created_at',
        ]
        read_only_fields = ['project', 'created_at']

    def validate_custom_headers(self, value):
        import json
        try:
            parsed = json.loads(value)
            if not isinstance(parsed, dict):
                raise serializers.ValidationError('custom_headers must be a JSON object.')
        except json.JSONDecodeError:
            raise serializers.ValidationError('custom_headers must be valid JSON.')
        return value


class DeliveryLogSerializer(serializers.ModelSerializer):
    service_label = serializers.ReadOnlyField(source='service.label')
    project_id = serializers.ReadOnlyField(source='service.project.id')
    project_name = serializers.ReadOnlyField(source='service.project.name')

    class Meta:
        model = DeliveryLog
        fields = [
            'id', 'service', 'service_label', 'project_id', 'project_name',
            'kobo_event_id', 'action', 'payload', 'status',
            'response_code', 'response_body', 'attempted_at', 'duration_ms',
        ]
