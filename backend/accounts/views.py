import logging
from django.utils import timezone
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
import requests

from .models import KoboConnection
from .serializers import KoboConnectionSerializer

logger = logging.getLogger(__name__)


class KoboConnectionViewSet(viewsets.ModelViewSet):
    serializer_class = KoboConnectionSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'post', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        return KoboConnection.objects.filter(user=self.request.user).order_by('-created_at')

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=True, methods=['post'], url_path='validate')
    def validate(self, request, pk=None):
        connection = self.get_object()
        url = f'{connection.base_url}/api/v2/assets/?format=json&limit=1'
        try:
            resp = requests.get(
                url,
                headers={'Authorization': f'Token {connection.api_key}'},
                timeout=10,
            )
        except requests.RequestException as exc:
            logger.warning('Connection validation request failed: %s', exc)
            connection.validated = False
            connection.save(update_fields=['validated'])
            return Response(
                {'detail': 'Network error reaching Kobo server.'},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        if resp.status_code == 200:
            connection.validated = True
            connection.validated_at = timezone.now()
            connection.save(update_fields=['validated', 'validated_at'])
            return Response({'detail': 'Connection validated successfully.'})

        connection.validated = False
        connection.save(update_fields=['validated'])
        return Response(
            {'detail': f'Kobo returned HTTP {resp.status_code}.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
