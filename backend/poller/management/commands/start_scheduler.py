import logging
from django.core.management.base import BaseCommand

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Start the APScheduler polling engine'

    def handle(self, *args, **options):
        from poller.scheduler import get_scheduler
        from poller.tasks import poll_project
        from projects.models import MonitoredProject

        scheduler = get_scheduler()

        active_projects = MonitoredProject.objects.filter(active=True).select_related('connection')
        count = 0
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
            count += 1
            logger.info('Registered poll job for project %d (%s)', project.id, project.name)

        scheduler.start()
        self.stdout.write(
            self.style.SUCCESS(f'Scheduler started with {count} active project(s).')
        )

        # Keep process alive
        import time
        try:
            while True:
                time.sleep(60)
        except (KeyboardInterrupt, SystemExit):
            scheduler.shutdown()
            self.stdout.write('Scheduler stopped.')
