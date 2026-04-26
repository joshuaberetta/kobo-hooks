import os
import sys

from django.apps import AppConfig


class PollerConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'poller'

    def ready(self):
        # Skip during management commands that don't serve requests
        skip_commands = {'migrate', 'makemigrations', 'collectstatic', 'shell',
                         'test', 'createsuperuser', 'start_scheduler'}
        if any(cmd in sys.argv for cmd in skip_commands):
            return
        # With runserver's auto-reloader, ready() fires twice: once in the
        # reloader process (RUN_MAIN unset) and once in the child (RUN_MAIN=true).
        # Only start the scheduler in the child to avoid duplicate instances.
        if 'runserver' in sys.argv and os.environ.get('RUN_MAIN') != 'true':
            return
        self._start_scheduler()

    def _start_scheduler(self):
        from poller.scheduler import get_scheduler
        from poller.tasks import poll_project
        from projects.models import MonitoredProject

        scheduler = get_scheduler()
        active_projects = MonitoredProject.objects.filter(active=True).select_related('connection')
        for project in active_projects:
            job_id = f'poll_project_{project.id}'
            scheduler.add_job(
                poll_project,
                'interval',
                seconds=project.poll_interval_seconds,
                id=job_id,
                args=[project.id],
                replace_existing=True,
            )
        scheduler.start()
