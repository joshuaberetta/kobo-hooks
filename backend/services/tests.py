from unittest.mock import patch, MagicMock

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import KoboConnection
from projects.models import MonitoredProject
from .models import WebhookService, DeliveryLog
from .serializers import WebhookServiceSerializer, DeliveryLogSerializer

User = get_user_model()


def make_token(user):
    return str(RefreshToken.for_user(user).access_token)


def make_connection(user, label='Conn'):
    return KoboConnection.objects.create(
        user=user, label=label, server='global', api_key='k'
    )


def make_project(connection, kobo_uid='uid1', name='Survey'):
    return MonitoredProject.objects.create(
        connection=connection, kobo_uid=kobo_uid, name=name
    )


def make_service(project, label='Svc', action='add-submission', target_url='https://hook.example.com/'):
    return WebhookService.objects.create(
        project=project, label=label, action=action, target_url=target_url
    )


def make_log(service, event_id='evt001', action='add-submission', log_status='success'):
    return DeliveryLog.objects.create(
        service=service,
        kobo_event_id=event_id,
        action=action,
        payload={'test': True},
        status=log_status,
        response_code=200,
        duration_ms=50,
    )


# ---------------------------------------------------------------------------
# Model tests
# ---------------------------------------------------------------------------

class WebhookServiceModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='alice', password='pass')
        self.conn = make_connection(self.user)
        self.project = make_project(self.conn)

    def test_str(self):
        svc = make_service(self.project)
        self.assertEqual(str(svc), 'Svc — add-submission')

    def test_defaults(self):
        svc = make_service(self.project)
        self.assertTrue(svc.active)
        self.assertEqual(svc.custom_headers, '{}')


class DeliveryLogModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='bob', password='pass')
        self.conn = make_connection(self.user)
        self.project = make_project(self.conn)
        self.svc = make_service(self.project)

    def test_str(self):
        log = make_log(self.svc, event_id='abcdefgh12345678')
        self.assertIn('abcdefgh', str(log))
        self.assertIn('success', str(log))

    def test_unique_together_service_event_id(self):
        from django.db import IntegrityError
        make_log(self.svc, event_id='dup_event')
        with self.assertRaises(IntegrityError):
            make_log(self.svc, event_id='dup_event')


# ---------------------------------------------------------------------------
# Serializer tests
# ---------------------------------------------------------------------------

class WebhookServiceSerializerTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='carol', password='pass')
        self.conn = make_connection(self.user)
        self.project = make_project(self.conn)

    def _data(self, **overrides):
        base = {
            'label': 'Hook',
            'action': 'add-submission',
            'target_url': 'https://hook.example.com/',
            'custom_headers': '{}',
            'active': True,
        }
        base.update(overrides)
        return base

    def test_valid_data(self):
        s = WebhookServiceSerializer(data=self._data())
        self.assertTrue(s.is_valid(), s.errors)

    def test_invalid_json_headers(self):
        s = WebhookServiceSerializer(data=self._data(custom_headers='not json'))
        self.assertFalse(s.is_valid())
        self.assertIn('custom_headers', s.errors)

    def test_non_object_json_headers(self):
        s = WebhookServiceSerializer(data=self._data(custom_headers='[1,2,3]'))
        self.assertFalse(s.is_valid())
        self.assertIn('custom_headers', s.errors)

    def test_valid_custom_headers(self):
        s = WebhookServiceSerializer(
            data=self._data(custom_headers='{"X-Token": "abc"}')
        )
        self.assertTrue(s.is_valid(), s.errors)

    def test_project_name_exposed(self):
        svc = make_service(self.project)
        s = WebhookServiceSerializer(svc)
        self.assertEqual(s.data['project_name'], 'Survey')


# ---------------------------------------------------------------------------
# WebhookService API tests
# ---------------------------------------------------------------------------

class WebhookServiceAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='dave', password='pass')
        self.other = User.objects.create_user(username='eve', password='pass')
        self.conn = make_connection(self.user)
        self.project = make_project(self.conn)
        self.other_conn = make_connection(self.other, label='OtherConn')
        self.other_project = make_project(self.other_conn, kobo_uid='otheruid', name='Other Survey')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {make_token(self.user)}')

    def _services_url(self, project_id=None):
        pid = project_id or self.project.id
        return f'/api/projects/{pid}/services/'

    # --- Authentication ---

    def test_list_requires_auth(self):
        self.client.credentials()
        resp = self.client.get(self._services_url())
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    # --- List ---

    def test_list_returns_own_services(self):
        make_service(self.project, label='Mine')
        make_service(self.other_project, label='Theirs')
        resp = self.client.get(self._services_url())
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        labels = [s['label'] for s in resp.data['results']]
        self.assertIn('Mine', labels)
        self.assertNotIn('Theirs', labels)

    # --- Create ---

    def test_create_service(self):
        payload = {
            'label': 'New Hook',
            'action': 'add-submission',
            'target_url': 'https://target.example.com/',
            'custom_headers': '{}',
            'active': True,
        }
        resp = self.client.post(self._services_url(), payload, format='json')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertTrue(WebhookService.objects.filter(label='New Hook').exists())

    def test_create_service_wrong_project_returns_404(self):
        payload = {
            'label': 'Hook',
            'action': 'add-submission',
            'target_url': 'https://target.example.com/',
        }
        resp = self.client.post(f'/api/projects/99999/services/', payload, format='json')
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    # --- Retrieve ---

    def test_retrieve_own_service(self):
        svc = make_service(self.project)
        resp = self.client.get(f'/api/services/{svc.id}/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_retrieve_other_users_service_returns_404(self):
        svc = make_service(self.other_project, label='Other')
        resp = self.client.get(f'/api/services/{svc.id}/')
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    # --- Delete ---

    def test_delete_service(self):
        svc = make_service(self.project)
        resp = self.client.delete(f'/api/services/{svc.id}/')
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)

    # --- Logs sub-action ---

    def test_service_logs_action(self):
        svc = make_service(self.project)
        make_log(svc, event_id='e1')
        make_log(svc, event_id='e2', log_status='failed')
        resp = self.client.get(f'/api/services/{svc.id}/logs/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['count'], 2)


# ---------------------------------------------------------------------------
# DeliveryLogListView tests
# ---------------------------------------------------------------------------

class DeliveryLogListViewTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='frank', password='pass')
        self.other = User.objects.create_user(username='grace', password='pass')
        self.conn = make_connection(self.user)
        self.project = make_project(self.conn)
        self.svc = make_service(self.project)
        self.other_conn = make_connection(self.other, label='OtherConn')
        self.other_project = make_project(self.other_conn, kobo_uid='ouid', name='Other')
        self.other_svc = make_service(self.other_project, label='OtherSvc')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {make_token(self.user)}')

    def test_returns_only_own_logs(self):
        make_log(self.svc, event_id='mine_1')
        make_log(self.other_svc, event_id='theirs_1')
        resp = self.client.get('/api/logs/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        event_ids = [r['kobo_event_id'] for r in resp.data['results']]
        self.assertIn('mine_1', event_ids)
        self.assertNotIn('theirs_1', event_ids)

    def test_filter_by_action(self):
        make_log(self.svc, event_id='a1', action='add-submission')
        make_log(self.svc, event_id='a2', action='modify-submission')
        resp = self.client.get('/api/logs/?action=add-submission')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        actions = [r['action'] for r in resp.data['results']]
        self.assertTrue(all(a == 'add-submission' for a in actions))

    def test_filter_by_status(self):
        make_log(self.svc, event_id='s1', log_status='success')
        make_log(self.svc, event_id='s2', log_status='failed')
        resp = self.client.get('/api/logs/?status=failed')
        statuses = [r['status'] for r in resp.data['results']]
        self.assertTrue(all(s == 'failed' for s in statuses))

    def test_filter_by_project_id(self):
        other_project2 = make_project(self.conn, kobo_uid='p2', name='Survey 2')
        svc2 = make_service(other_project2, label='Svc2')
        make_log(self.svc, event_id='log_p1')
        make_log(svc2, event_id='log_p2')
        resp = self.client.get(f'/api/logs/?project_id={self.project.id}')
        event_ids = [r['kobo_event_id'] for r in resp.data['results']]
        self.assertIn('log_p1', event_ids)
        self.assertNotIn('log_p2', event_ids)

    def test_pagination_defaults(self):
        for i in range(60):
            make_log(self.svc, event_id=f'e{i:03d}')
        resp = self.client.get('/api/logs/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['limit'], 50)
        self.assertEqual(len(resp.data['results']), 50)

    def test_requires_auth(self):
        self.client.credentials()
        resp = self.client.get('/api/logs/')
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)


# ---------------------------------------------------------------------------
# ProjectSummaryView tests
# ---------------------------------------------------------------------------

class ProjectSummaryViewTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='hank', password='pass')
        self.conn = make_connection(self.user)
        self.project = make_project(self.conn)
        self.svc = make_service(self.project)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {make_token(self.user)}')

    def test_summary_structure(self):
        make_log(self.svc, event_id='e1', log_status='success')
        make_log(self.svc, event_id='e2', log_status='failed')
        resp = self.client.get(f'/api/projects/{self.project.id}/summary/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = resp.data
        self.assertEqual(data['project_id'], self.project.id)
        self.assertIn('delivery_health', data)
        self.assertIn('success', data['delivery_health'])
        self.assertIn('failed', data['delivery_health'])
        self.assertIn('recent_events', data)

    def test_wrong_project_id_returns_404(self):
        resp = self.client.get('/api/projects/99999/summary/')
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_other_users_project_returns_404(self):
        other = User.objects.create_user(username='ivy', password='pass')
        other_conn = make_connection(other, label='OC')
        other_project = make_project(other_conn, kobo_uid='oop', name='Other')
        resp = self.client.get(f'/api/projects/{other_project.id}/summary/')
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)


# ---------------------------------------------------------------------------
# DashboardView tests
# ---------------------------------------------------------------------------

class DashboardViewTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='jack', password='pass')
        self.conn = make_connection(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {make_token(self.user)}')

    def test_dashboard_returns_projects(self):
        project = make_project(self.conn)
        resp = self.client.get('/api/dashboard/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn('projects', resp.data)
        ids = [p['project_id'] for p in resp.data['projects']]
        self.assertIn(project.id, ids)

    def test_dashboard_requires_auth(self):
        self.client.credentials()
        resp = self.client.get('/api/dashboard/')
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_dashboard_excludes_other_users_projects(self):
        other = User.objects.create_user(username='kira', password='pass')
        other_conn = make_connection(other, label='OC')
        make_project(other_conn, kobo_uid='oop', name='Other')
        resp = self.client.get('/api/dashboard/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        # No projects for this user yet
        self.assertEqual(len(resp.data['projects']), 0)
