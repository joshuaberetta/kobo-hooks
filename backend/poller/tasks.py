import hashlib
import json
import logging
import time
from datetime import timezone as dt_timezone

import requests
from django.utils import timezone

logger = logging.getLogger(__name__)


def _compute_event_id(asset_uid: str, action: str, username: str, date_created: str) -> str:
    raw = f'{asset_uid}{action}{username}{date_created}'
    return hashlib.sha256(raw.encode()).hexdigest()


def _fetch_new_entries(connection, kobo_uid: str, last_cursor_date, has_submission_service: bool):
    """
    Paginate the Kobo audit log and return all entries newer than last_cursor_date.
    On first run (last_cursor_date is None), returns only the first page.
    Entries are returned newest-first as received from Kobo; caller reverses them.
    """
    base_url = connection.base_url
    url = f'{base_url}/api/v2/assets/{kobo_uid}/history/?limit=100'

    if not has_submission_service:
        url += '&q=NOT+action%3A%27add-submission%27'

    headers = {'Authorization': f'Token {connection.api_key}'}
    accumulated = []
    first_run = last_cursor_date is None

    while url:
        try:
            resp = requests.get(url, headers=headers, timeout=15)
        except requests.RequestException as exc:
            logger.warning('Kobo audit log fetch failed for %s: %s', kobo_uid, exc)
            return None  # Signal to abort this cycle

        if resp.status_code != 200:
            logger.warning(
                'Kobo audit log returned HTTP %d for %s', resp.status_code, kobo_uid
            )
            return None

        data = resp.json()
        results = data.get('results', [])

        if first_run:
            return results  # Only first page on first run

        page_done = False
        for entry in results:
            entry_date = _parse_date(entry.get('date_created', ''))
            if entry_date and last_cursor_date and entry_date <= last_cursor_date:
                page_done = True
                break
            accumulated.append(entry)

        if page_done or not data.get('next'):
            break
        url = data.get('next')

    return accumulated


def _parse_date(date_str: str):
    from django.utils.dateparse import parse_datetime
    if not date_str:
        return None
    dt = parse_datetime(date_str)
    if dt and dt.tzinfo is None:
        from django.utils.timezone import make_aware
        dt = make_aware(dt)
    return dt


def poll_project(project_id: int):
    """
    Main poll task. Called by APScheduler.
    """
    # Import inside function to avoid circular imports at module load
    from projects.models import MonitoredProject
    from services.models import WebhookService, DeliveryLog

    try:
        project = MonitoredProject.objects.select_related('connection').get(id=project_id)
    except MonitoredProject.DoesNotExist:
        logger.warning('poll_project: project %d not found, skipping.', project_id)
        return

    if not project.active:
        return

    connection = project.connection

    # Determine if any active service is registered for add-submission
    has_submission_service = WebhookService.objects.filter(
        project=project,
        active=True,
        action='add-submission',
    ).exists()

    entries = _fetch_new_entries(
        connection, project.kobo_uid, project.last_cursor_date, has_submission_service
    )

    if entries is None:
        # Network/API error — skip cycle, will retry next poll
        return

    if not entries:
        project.last_polled_at = timezone.now()
        project.save(update_fields=['last_polled_at'])
        return

    first_run = project.last_cursor_date is None

    if first_run:
        # Set cursor to most recent entry and exit without dispatching
        most_recent = entries[0]  # Kobo returns newest-first
        cursor = _parse_date(most_recent.get('date_created', ''))
        if cursor:
            project.last_cursor_date = cursor
        project.last_polled_at = timezone.now()
        project.save(update_fields=['last_cursor_date', 'last_polled_at'])
        logger.info(
            'poll_project: first run for project %d, cursor set to %s.',
            project_id, project.last_cursor_date
        )
        return

    # Reverse so we process oldest-first
    entries.reverse()

    for entry in entries:
        _process_entry(project, entry)

    # Advance cursor to most recently processed entry (last in reversed list = newest)
    last_entry = entries[-1]
    cursor = _parse_date(last_entry.get('date_created', ''))
    if cursor:
        project.last_cursor_date = cursor
    project.last_polled_at = timezone.now()
    project.save(update_fields=['last_cursor_date', 'last_polled_at'])


def _process_entry(project, entry: dict):
    from services.models import WebhookService, DeliveryLog

    action = entry.get('action', '')
    username = entry.get('username', '')
    date_created = entry.get('date_created', '')
    metadata = entry.get('metadata', {})
    asset_uid = metadata.get('asset_uid', project.kobo_uid)

    kobo_event_id = _compute_event_id(asset_uid, action, username, date_created)

    # Build effective_actions list
    effective_actions = [action]
    if (
        action == 'modify-submission'
        and isinstance(metadata.get('submission'), dict)
        and metadata['submission'].get('status') is not None
    ):
        effective_actions.append('modify-submission-validation')

    for effective_action in effective_actions:
        matched_services = WebhookService.objects.filter(
            project=project,
            action=effective_action,
            active=True,
        )

        for service in matched_services:
            # Idempotency guard
            if DeliveryLog.objects.filter(service=service, kobo_event_id=kobo_event_id).exists():
                continue

            payload = _build_payload(project, entry, effective_action)
            _deliver(service, kobo_event_id, effective_action, payload)


def _build_payload(project, entry: dict, effective_action: str) -> dict:
    return {
        'kobohooks_event': effective_action,
        'project_uid': project.kobo_uid,
        'project_name': project.name,
        'kobo_server': project.connection.base_url,
        'polled_at': timezone.now().isoformat(),
        'original_log_entry': entry,
    }


def _deliver(service, kobo_event_id: str, action: str, payload: dict):
    from services.models import DeliveryLog

    try:
        custom_headers = json.loads(service.custom_headers or '{}')
        if not isinstance(custom_headers, dict):
            custom_headers = {}
    except (json.JSONDecodeError, TypeError):
        custom_headers = {}

    headers = {'Content-Type': 'application/json', **custom_headers}

    start = time.monotonic()
    response_code = None
    response_body = ''
    delivery_status = 'failed'

    try:
        resp = requests.post(
            service.target_url,
            json=payload,
            headers=headers,
            timeout=10,
        )
        response_code = resp.status_code
        response_body = resp.text[:4096]
        delivery_status = 'success' if resp.ok else 'failed'
    except requests.RequestException as exc:
        logger.warning(
            'Webhook delivery failed for service %d (%s): %s',
            service.id, service.target_url, exc
        )
        response_body = str(exc)[:4096]
    finally:
        duration_ms = int((time.monotonic() - start) * 1000)

    try:
        DeliveryLog.objects.create(
            service=service,
            kobo_event_id=kobo_event_id,
            action=action,
            payload=payload,
            status=delivery_status,
            response_code=response_code,
            response_body=response_body,
            duration_ms=duration_ms,
        )
    except Exception as exc:
        # Race condition: another process delivered it first — safe to ignore
        logger.debug('DeliveryLog insert skipped (likely duplicate): %s', exc)
