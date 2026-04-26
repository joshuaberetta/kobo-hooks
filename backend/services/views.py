import logging
from django.db.models import Count, Q
from django.utils import timezone
from datetime import timedelta
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from projects.models import MonitoredProject
from .models import WebhookService, DeliveryLog
from .serializers import WebhookServiceSerializer, DeliveryLogSerializer

logger = logging.getLogger(__name__)


class WebhookServiceViewSet(viewsets.ModelViewSet):
    serializer_class = WebhookServiceSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'post', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        project_id = self.kwargs.get('project_id')
        if project_id:
            return WebhookService.objects.filter(
                project__id=project_id,
                project__connection__user=self.request.user,
            ).order_by('action', 'label')
        return WebhookService.objects.filter(
            project__connection__user=self.request.user
        ).order_by('action', 'label')

    def perform_create(self, serializer):
        project_id = self.kwargs.get('project_id')
        try:
            project = MonitoredProject.objects.get(
                id=project_id,
                connection__user=self.request.user,
            )
        except MonitoredProject.DoesNotExist:
            from rest_framework.exceptions import NotFound
            raise NotFound('Project not found.')
        serializer.save(project=project)

    @action(detail=True, methods=['get'], url_path='logs')
    def logs(self, request, pk=None):
        service = self.get_object()
        qs = service.delivery_logs.order_by('-attempted_at')
        page = self.paginate_queryset(qs)
        serializer = DeliveryLogSerializer(page, many=True)
        return self.get_paginated_response(serializer.data)


class DeliveryLogListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = DeliveryLog.objects.filter(
            service__project__connection__user=request.user
        ).order_by('-attempted_at')

        # Filters
        action = request.query_params.get('action')
        log_status = request.query_params.get('status')
        service_id = request.query_params.get('service_id')
        project_id = request.query_params.get('project_id')
        date_from = request.query_params.get('date_from')
        date_to = request.query_params.get('date_to')

        if action:
            qs = qs.filter(action=action)
        if log_status:
            qs = qs.filter(status=log_status)
        if service_id:
            qs = qs.filter(service_id=service_id)
        if project_id:
            qs = qs.filter(service__project_id=project_id)
        if date_from:
            qs = qs.filter(attempted_at__gte=date_from)
        if date_to:
            qs = qs.filter(attempted_at__lte=date_to)

        limit = min(int(request.query_params.get('limit', 50)), 200)
        offset = int(request.query_params.get('offset', 0))

        total = qs.count()
        results = qs[offset:offset + limit]
        serializer = DeliveryLogSerializer(results, many=True)
        return Response({
            'count': total,
            'limit': limit,
            'offset': offset,
            'results': serializer.data,
        })


class ProjectSummaryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, project_id):
        try:
            project = MonitoredProject.objects.get(
                id=project_id, connection__user=request.user
            )
        except MonitoredProject.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)

        cutoff = timezone.now() - timedelta(hours=24)

        logs_24h = DeliveryLog.objects.filter(
            service__project=project,
            attempted_at__gte=cutoff,
        )

        event_counts = {}
        for entry in logs_24h.values('action').annotate(count=Count('id')):
            event_counts[entry['action']] = entry['count']

        delivery_health = {
            'success': logs_24h.filter(status='success').count(),
            'failed': logs_24h.filter(status='failed').count(),
        }

        recent_logs = DeliveryLog.objects.filter(
            service__project=project
        ).order_by('-attempted_at')[:10]

        return Response({
            'project_id': project.id,
            'project_uid': project.kobo_uid,
            'project_name': project.name,
            'last_polled_at': project.last_polled_at,
            'last_cursor_date': project.last_cursor_date,
            'poller_active': project.active,
            'event_counts_24h': event_counts,
            'delivery_health': delivery_health,
            'recent_events': DeliveryLogSerializer(recent_logs, many=True).data,
        })


class DashboardView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        projects = MonitoredProject.objects.filter(
            connection__user=request.user
        ).order_by('-created_at')

        cutoff = timezone.now() - timedelta(hours=24)
        summaries = []

        for project in projects:
            logs_24h = DeliveryLog.objects.filter(
                service__project=project,
                attempted_at__gte=cutoff,
            )
            event_counts = {}
            for entry in logs_24h.values('action').annotate(count=Count('id')):
                event_counts[entry['action']] = entry['count']

            recent_logs = DeliveryLog.objects.filter(
                service__project=project
            ).order_by('-attempted_at')[:10]

            summaries.append({
                'project_id': project.id,
                'project_uid': project.kobo_uid,
                'project_name': project.name,
                'last_polled_at': project.last_polled_at,
                'last_cursor_date': project.last_cursor_date,
                'poller_active': project.active,
                'event_counts_24h': event_counts,
                'delivery_health': {
                    'success': logs_24h.filter(status='success').count(),
                    'failed': logs_24h.filter(status='failed').count(),
                },
                'recent_events': DeliveryLogSerializer(recent_logs, many=True).data,
            })

        return Response({'projects': summaries})
