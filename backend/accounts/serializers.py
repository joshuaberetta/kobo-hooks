from rest_framework import serializers
from .models import KoboConnection


class KoboConnectionSerializer(serializers.ModelSerializer):
    base_url = serializers.ReadOnlyField()
    api_key = serializers.CharField(write_only=True)

    class Meta:
        model = KoboConnection
        fields = [
            'id', 'label', 'server', 'custom_url', 'api_key',
            'base_url', 'validated', 'validated_at', 'created_at', 'updated_at',
        ]
        read_only_fields = ['validated', 'validated_at', 'created_at', 'updated_at']

    def validate(self, attrs):
        server = attrs.get('server', getattr(self.instance, 'server', None))
        custom_url = attrs.get('custom_url', getattr(self.instance, 'custom_url', ''))
        if server == 'custom' and not custom_url:
            raise serializers.ValidationError(
                {'custom_url': 'custom_url is required when server is "custom".'}
            )
        return attrs
