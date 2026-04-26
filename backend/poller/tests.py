import hashlib
import requests
from unittest.mock import patch, MagicMock, call

from django.contrib.auth import get_user_model
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from accounts.models import KoboConnection
from projects.models import MonitoredProject
from services.models import WebhookService, DeliveryLog
from poller.tasks import (
    _compute_event_id,
    _parse_date,
    _fetch_new_entries,
    _build_payload,
    _deliver,
    _process_entry,
    poll_project,
)

User = get_user_model()


def make_user(username='testuser'):
    return User.objects.create_user(username=username, password='pass')


def make_connection(user, label='Conn'):
    return KoboConnection.objects.create(
        user=user, label=label, server='global', api_key='testkey'
    )


def make_project(connection, kobo_uid='uid1', name='Survey', active=True, last_cursor_date=None):
    return MonitoredProject.objects.create(
        connection=connection,
        kobo_uid=kobo_uid,
        name=name,
        active=active,
        last_cursor_date=last_cursor_date,
    )


def make_service(project, action='add-submission', active=True):
    return WebhookService.objects.create(
        project=project,
        label='TestSvc',
        action=action,
        target_url='https://hook.example.com/',
        active=active,
    )


# ---------------------------------------------------------------------------
# _compute_event_id
# ---------------------------------------------------------------------------

class ComputeEventIdTests(TestCase):
    def test_deterministic(self):
        a = _compute_event_id('uid', 'add-submission', 'user1', '2024-01-01T00:00:00Z')
        b = _compute_event_id('uid', 'add-submission', 'user1', '2024-01-01T00:00:00Z')
        self.assertEqual(a, b)

    def test_different_inputs_produce_different_ids(self):
        a = _compute_event_id('uid', 'add-submission', 'user1', '2024-01-01T00:00:00Z')
        b = _compute_event_id('uid', 'add-submission', 'user2', '2024-01-01T00:00:00Z')
        self.assertNotEqual(a, b)

    def test_output_is_sha256_hex(self):
        result = _compute_event_id('a', 'b', 'c', 'd')
        raw = hashlib.sha256(b'abcd').hexdigest()
        self.assertEqual(result, raw)
        self.assertEqual(len(result), 64)


# ---------------------------------------------------------------------------
# _parse_date
# ---------------------------------------------------------------------------

class ParseDateTests(TestCase):
    def test_empty_string_returns_none(self):
        self.assertIsNone(_parse_date(''))

    def test_none_returns_none(self):
        self.assertIsNone(_parse_date(None))

    def test_valid_iso_string(self):
        dt = _parse_date('2024-06-15T12:30:00Z')
        self.assertIsNotNone(dt)
        self.assertIsNotNone(dt.tzinfo)

    def test_naive_datetime_made_aware(self):
        dt = _parse_date('2024-06-15T12:30:00')
        self.assertIsNotNone(dt)
        self.assertIsNotNone(dt.tzinfo)


# ---------------------------------------------------------------------------
# _fetch_new_entries
# ---------------------------------------------------------------------------

class FetchNewEntriesTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.conn = make_connection(self.user)

    def _make_response(self, results, next_url=None):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {'results': results, 'next': next_url, 'count': len(results)}
        return mock_resp

    @patch('poller.tasks.requests.get')
    def test_first_run_returns_first_page_only(self, mock_get):
        entries = [
            {'date_created': '2024-01-02T00:00:00Z', 'action': 'add-submission'},
            {'date_created': '2024-01-01T00:00:00Z', 'action': 'add-submission'},
        ]
        mock_get.return_value = self._make_response(entries, next_url='http://next.page')
        result = _fetch_new_entries(self.conn, 'uid1', None, True)
        # First run: only first page returned regardless of `next`
        self.assertEqual(len(result), 2)
        mock_get.assert_called_once()

    @patch('poller.tasks.requests.get')
    def test_returns_only_entries_newer_than_cursor(self, mock_get):
        from django.utils.dateparse import parse_datetime
        cursor = _parse_date('2024-01-01T12:00:00Z')
        entries = [
            {'date_created': '2024-01-02T00:00:00Z', 'action': 'add-submission'},
            {'date_created': '2024-01-01T00:00:00Z', 'action': 'add-submission'},  # older → stop
        ]
        mock_get.return_value = self._make_response(entries)
        result = _fetch_new_entries(self.conn, 'uid1', cursor, True)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['date_created'], '2024-01-02T00:00:00Z')

    @patch('poller.tasks.requests.get', side_effect=requests.RequestException('timeout'))
    def test_network_error_returns_none(self, mock_get):
        result = _fetch_new_entries(self.conn, 'uid1', None, True)
        self.assertIsNone(result)

    @patch('poller.tasks.requests.get')
    def test_non_200_response_returns_none(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 500
        mock_get.return_value = mock_resp
        result = _fetch_new_entries(self.conn, 'uid1', None, True)
        self.assertIsNone(result)

    @patch('poller.tasks.requests.get')
    def test_no_submission_filter_added_when_no_submission_service(self, mock_get):
        mock_get.return_value = self._make_response([])
        _fetch_new_entries(self.conn, 'uid1', None, has_submission_service=False)
        call_url = mock_get.call_args[0][0]
        self.assertIn('NOT+action', call_url)

    @patch('poller.tasks.requests.get')
    def test_no_submission_filter_absent_when_has_submission_service(self, mock_get):
        mock_get.return_value = self._make_response([])
        _fetch_new_entries(self.conn, 'uid1', None, has_submission_service=True)
        call_url = mock_get.call_args[0][0]
        self.assertNotIn('NOT+action', call_url)


# ---------------------------------------------------------------------------
# _build_payload
# ---------------------------------------------------------------------------

class BuildPayloadTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.conn = make_connection(self.user)
        self.project = make_project(self.conn)

    def test_payload_structure(self):
        entry = {'date_created': '2024-01-01T00:00:00Z', 'action': 'add-submission'}
        payload = _build_payload(self.project, entry, 'add-submission')
        self.assertEqual(payload['kobohooks_event'], 'add-submission')
        self.assertEqual(payload['project_uid'], self.project.kobo_uid)
        self.assertEqual(payload['project_name'], self.project.name)
        self.assertEqual(payload['kobo_server'], self.conn.base_url)
        self.assertIn('polled_at', payload)
        self.assertEqual(payload['original_log_entry'], entry)


# ---------------------------------------------------------------------------
# _deliver
# ---------------------------------------------------------------------------

class DeliverTests(TransactionTestCase):
    def setUp(self):
        self.user = make_user()
        self.conn = make_connection(self.user)
        self.project = make_project(self.conn)
        self.svc = make_service(self.project)

    @patch('poller.tasks.requests.post')
    def test_successful_delivery_creates_log(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.ok = True
        mock_resp.text = 'OK'
        mock_post.return_value = mock_resp

        _deliver(self.svc, 'event123', 'add-submission', {'test': True})

        log = DeliveryLog.objects.get(service=self.svc, kobo_event_id='event123')
        self.assertEqual(log.status, 'success')
        self.assertEqual(log.response_code, 200)

    @patch('poller.tasks.requests.post')
    def test_failed_delivery_creates_log_with_failed_status(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 500
        mock_resp.ok = False
        mock_resp.text = 'Server Error'
        mock_post.return_value = mock_resp

        _deliver(self.svc, 'event456', 'add-submission', {'test': True})

        log = DeliveryLog.objects.get(service=self.svc, kobo_event_id='event456')
        self.assertEqual(log.status, 'failed')
        self.assertEqual(log.response_code, 500)

    @patch('poller.tasks.requests.post', side_effect=requests.RequestException('connection refused'))
    def test_network_exception_creates_failed_log(self, mock_post):
        _deliver(self.svc, 'event789', 'add-submission', {'test': True})

        log = DeliveryLog.objects.get(service=self.svc, kobo_event_id='event789')
        self.assertEqual(log.status, 'failed')
        self.assertIsNone(log.response_code)

    @patch('poller.tasks.requests.post')
    def test_custom_headers_sent(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.ok = True
        mock_resp.text = 'ok'
        mock_post.return_value = mock_resp

        self.svc.custom_headers = '{"X-Custom": "value"}'
        self.svc.save()

        _deliver(self.svc, 'evthdrs', 'add-submission', {})

        _, kwargs = mock_post.call_args
        self.assertEqual(kwargs['headers'].get('X-Custom'), 'value')

    @patch('poller.tasks.requests.post')
    def test_duplicate_delivery_skipped_gracefully(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.ok = True
        mock_resp.text = 'ok'
        mock_post.return_value = mock_resp

        _deliver(self.svc, 'dup_event', 'add-submission', {})
        # Second call — duplicate insert is caught internally
        _deliver(self.svc, 'dup_event', 'add-submission', {})

        # Only one log should exist
        self.assertEqual(DeliveryLog.objects.filter(kobo_event_id='dup_event').count(), 1)


# ---------------------------------------------------------------------------
# _process_entry
# ---------------------------------------------------------------------------

class ProcessEntryTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.conn = make_connection(self.user)
        self.project = make_project(self.conn)

    @patch('poller.tasks._deliver')
    def test_dispatches_to_matching_service(self, mock_deliver):
        svc = make_service(self.project, action='add-submission')
        entry = {
            'action': 'add-submission',
            'username': 'tester',
            'date_created': '2024-01-01T00:00:00Z',
            'metadata': {'asset_uid': 'uid1'},
        }
        _process_entry(self.project, entry)
        mock_deliver.assert_called_once()
        args = mock_deliver.call_args[0]
        self.assertEqual(args[0], svc)

    @patch('poller.tasks._deliver')
    def test_no_dispatch_when_no_matching_service(self, mock_deliver):
        entry = {
            'action': 'delete-submission',
            'username': 'tester',
            'date_created': '2024-01-01T00:00:00Z',
            'metadata': {},
        }
        _process_entry(self.project, entry)
        mock_deliver.assert_not_called()

    @patch('poller.tasks._deliver')
    def test_idempotency_guard_prevents_duplicate_dispatch(self, mock_deliver):
        svc = make_service(self.project, action='add-submission')
        entry = {
            'action': 'add-submission',
            'username': 'tester',
            'date_created': '2024-01-01T00:00:00Z',
            'metadata': {'asset_uid': 'uid1'},
        }
        event_id = _compute_event_id('uid1', 'add-submission', 'tester', '2024-01-01T00:00:00Z')
        DeliveryLog.objects.create(
            service=svc,
            kobo_event_id=event_id,
            action='add-submission',
            payload={},
            status='success',
        )
        _process_entry(self.project, entry)
        mock_deliver.assert_not_called()

    @patch('poller.tasks._deliver')
    def test_modify_submission_with_validation_status_adds_extra_action(self, mock_deliver):
        make_service(self.project, action='modify-submission')
        make_service(self.project, action='modify-submission-validation')
        entry = {
            'action': 'modify-submission',
            'username': 'tester',
            'date_created': '2024-01-01T00:00:00Z',
            'metadata': {
                'asset_uid': 'uid1',
                'submission': {'status': 'Approved'},
            },
        }
        _process_entry(self.project, entry)
        # Should dispatch for both 'modify-submission' and 'modify-submission-validation'
        self.assertEqual(mock_deliver.call_count, 2)

    @patch('poller.tasks._deliver')
    def test_modify_submission_without_validation_status_no_extra_action(self, mock_deliver):
        make_service(self.project, action='modify-submission')
        entry = {
            'action': 'modify-submission',
            'username': 'tester',
            'date_created': '2024-01-01T00:00:00Z',
            'metadata': {'asset_uid': 'uid1', 'submission': {}},
        }
        _process_entry(self.project, entry)
        self.assertEqual(mock_deliver.call_count, 1)


# ---------------------------------------------------------------------------
# poll_project
# ---------------------------------------------------------------------------

class PollProjectTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.conn = make_connection(self.user)

    @patch('poller.tasks._fetch_new_entries')
    def test_inactive_project_skipped(self, mock_fetch):
        project = make_project(self.conn, active=False)
        poll_project(project.id)
        mock_fetch.assert_not_called()

    @patch('poller.tasks._fetch_new_entries')
    def test_nonexistent_project_skipped(self, mock_fetch):
        poll_project(99999)
        mock_fetch.assert_not_called()

    @patch('poller.tasks._fetch_new_entries', return_value=None)
    def test_network_error_skips_cycle(self, mock_fetch):
        project = make_project(self.conn)
        poll_project(project.id)
        project.refresh_from_db()
        self.assertIsNone(project.last_polled_at)

    @patch('poller.tasks._fetch_new_entries', return_value=[])
    def test_empty_entries_updates_last_polled_at(self, mock_fetch):
        project = make_project(self.conn, last_cursor_date=timezone.now())
        poll_project(project.id)
        project.refresh_from_db()
        self.assertIsNotNone(project.last_polled_at)

    @patch('poller.tasks._fetch_new_entries')
    def test_first_run_sets_cursor_without_dispatching(self, mock_fetch):
        project = make_project(self.conn, last_cursor_date=None)
        entries = [
            {'date_created': '2024-01-02T00:00:00Z', 'action': 'add-submission', 'username': 'u', 'metadata': {}},
            {'date_created': '2024-01-01T00:00:00Z', 'action': 'add-submission', 'username': 'u', 'metadata': {}},
        ]
        mock_fetch.return_value = entries

        with patch('poller.tasks._process_entry') as mock_process:
            poll_project(project.id)
            mock_process.assert_not_called()

        project.refresh_from_db()
        self.assertIsNotNone(project.last_cursor_date)
        # Cursor should point to most recent entry (index 0, Kobo returns newest-first)
        cursor_iso = project.last_cursor_date.isoformat()
        self.assertIn('2024-01-02', cursor_iso)

    @patch('poller.tasks._fetch_new_entries')
    @patch('poller.tasks._process_entry')
    def test_subsequent_run_processes_entries_oldest_first(self, mock_process, mock_fetch):
        cursor = _parse_date('2024-01-01T00:00:00Z')
        project = make_project(self.conn, last_cursor_date=cursor)
        entries = [
            {'date_created': '2024-01-03T00:00:00Z', 'action': 'add-submission', 'username': 'u', 'metadata': {}},
            {'date_created': '2024-01-02T00:00:00Z', 'action': 'add-submission', 'username': 'u', 'metadata': {}},
        ]
        mock_fetch.return_value = entries

        poll_project(project.id)

        self.assertEqual(mock_process.call_count, 2)
        # First call should be oldest entry (reversed list)
        first_call_entry = mock_process.call_args_list[0][0][1]
        self.assertEqual(first_call_entry['date_created'], '2024-01-02T00:00:00Z')

    @patch('poller.tasks._fetch_new_entries')
    @patch('poller.tasks._process_entry')
    def test_cursor_advanced_after_processing(self, mock_process, mock_fetch):
        cursor = _parse_date('2024-01-01T00:00:00Z')
        project = make_project(self.conn, last_cursor_date=cursor)
        entries = [
            {'date_created': '2024-01-03T00:00:00Z', 'action': 'add-submission', 'username': 'u', 'metadata': {}},
            {'date_created': '2024-01-02T00:00:00Z', 'action': 'add-submission', 'username': 'u', 'metadata': {}},
        ]
        mock_fetch.return_value = entries

        poll_project(project.id)

        project.refresh_from_db()
        self.assertIn('2024-01-03', project.last_cursor_date.isoformat())
