import logging
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
import requests

from accounts.models import KoboConnection
from .models import MonitoredProject
from .serializers import MonitoredProjectSerializer

logger = logging.getLogger(__name__)


class AvailableProjectsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, connection_id):
        try:
            connection = KoboConnection.objects.get(
                id=connection_id, user=request.user
            )
        except KoboConnection.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)

        url = f'{connection.base_url}/api/v2/assets/?asset_type=survey&limit=200&format=json'
        try:
            resp = requests.get(
                url,
                headers={'Authorization': f'Token {connection.api_key}'},
                timeout=15,
            )
        except requests.RequestException as exc:
            logger.warning('Available projects fetch failed: %s', exc)
            return Response(
                {'detail': 'Network error reaching Kobo server.'},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        if resp.status_code != 200:
            return Response(
                {'detail': f'Kobo returned HTTP {resp.status_code}.'},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        data = resp.json()
        results = [
            {
                'uid': item.get('uid'),
                'name': item.get('name'),
                'deployment_status': item.get('deployment_status'),
                'date_modified': item.get('date_modified'),
            }
            for item in data.get('results', [])
        ]
        return Response({'count': data.get('count', len(results)), 'results': results})


class MonitoredProjectViewSet(viewsets.ModelViewSet):
    serializer_class = MonitoredProjectSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'post', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        connection_id = self.kwargs.get('connection_id')
        if connection_id:
            return MonitoredProject.objects.filter(
                connection__id=connection_id,
                connection__user=self.request.user,
            ).order_by('-created_at')
        # Top-level /api/projects/:id/ lookups
        return MonitoredProject.objects.filter(
            connection__user=self.request.user
        ).order_by('-created_at')

    def perform_create(self, serializer):
        connection_id = self.kwargs.get('connection_id')
        try:
            connection = KoboConnection.objects.get(
                id=connection_id, user=self.request.user
            )
        except KoboConnection.DoesNotExist:
            from rest_framework.exceptions import NotFound
            raise NotFound('Connection not found.')
        project = serializer.save(connection=connection)
        # Register scheduler job for newly added active projects
        self._register_scheduler_job(project)

    def perform_update(self, serializer):
        project = serializer.save()
        try:
            from poller.scheduler import get_scheduler
            from poller.tasks import poll_project
            scheduler = get_scheduler()
            job_id = f'poll_project_{project.id}'
            if project.active:
                existing = scheduler.get_job(job_id)
                if existing:
                    existing.reschedule('interval', seconds=project.poll_interval_seconds)
                else:
                    scheduler.add_job(
                        poll_project,
                        'interval',
                        seconds=project.poll_interval_seconds,
                        id=job_id,
                        args=[project.id],
                        replace_existing=True,
                    )
            else:
                job = scheduler.get_job(job_id)
                if job:
                    job.remove()
        except Exception as exc:
            logger.warning('Could not update scheduler job for project %d: %s', project.id, exc)

    def perform_destroy(self, instance):
        try:
            from poller.scheduler import get_scheduler
            scheduler = get_scheduler()
            job_id = f'poll_project_{instance.id}'
            job = scheduler.get_job(job_id)
            if job:
                job.remove()
        except Exception as exc:
            logger.warning('Could not remove scheduler job for project %d: %s', instance.id, exc)
        instance.delete()

    def _register_scheduler_job(self, project):
        if not project.active:
            return
        try:
            from poller.scheduler import get_scheduler
            from poller.tasks import poll_project
            scheduler = get_scheduler()
            job_id = f'poll_project_{project.id}'
            scheduler.add_job(
                poll_project,
                'interval',
                seconds=project.poll_interval_seconds,
                id=job_id,
                args=[project.id],
                replace_existing=True,
            )
        except Exception as exc:
            logger.warning('Could not register scheduler job: %s', exc)
