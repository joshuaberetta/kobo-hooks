from unittest.mock import patch, MagicMock

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import KoboConnection
from .models import MonitoredProject
from .serializers import MonitoredProjectSerializer

User = get_user_model()


def make_token(user):
    return str(RefreshToken.for_user(user).access_token)


def make_connection(user, label='Conn', server='global'):
    return KoboConnection.objects.create(
        user=user, label=label, server=server, api_key='testkey'
    )


def make_project(connection, kobo_uid='uid123', name='My Survey'):
    return MonitoredProject.objects.create(
        connection=connection, kobo_uid=kobo_uid, name=name
    )


# ---------------------------------------------------------------------------
# Model tests
# ---------------------------------------------------------------------------

class MonitoredProjectModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='alice', password='pass')
        self.conn = make_connection(self.user)

    def test_str(self):
        p = make_project(self.conn)
        self.assertEqual(str(p), 'My Survey (uid123)')

    def test_defaults(self):
        p = make_project(self.conn)
        self.assertTrue(p.active)
        self.assertEqual(p.poll_interval_seconds, 60)
        self.assertIsNone(p.last_polled_at)
        self.assertIsNone(p.last_cursor_date)

    def test_unique_together_connection_uid(self):
        from django.db import IntegrityError
        make_project(self.conn, kobo_uid='uid_dup', name='First')
        with self.assertRaises(IntegrityError):
            make_project(self.conn, kobo_uid='uid_dup', name='Second')


# ---------------------------------------------------------------------------
# Serializer tests
# ---------------------------------------------------------------------------

class MonitoredProjectSerializerTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='bob', password='pass')
        self.conn = make_connection(self.user, label='My Conn', server='eu')

    def test_connection_label_and_server_exposed(self):
        p = make_project(self.conn)
        s = MonitoredProjectSerializer(p)
        self.assertEqual(s.data['connection_label'], 'My Conn')
        self.assertEqual(s.data['connection_server'], 'eu')

    def test_base_url_exposed(self):
        p = make_project(self.conn)
        s = MonitoredProjectSerializer(p)
        self.assertEqual(s.data['base_url'], 'https://eu.kobotoolbox.org')

    def test_connection_is_read_only(self):
        p = make_project(self.conn)
        s = MonitoredProjectSerializer(p, data={'connection': 99}, partial=True)
        # connection in read_only_fields — valid even with wrong id because it is ignored
        self.assertTrue(s.is_valid(), s.errors)


# ---------------------------------------------------------------------------
# API tests
# ---------------------------------------------------------------------------

class MonitoredProjectAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='carol', password='pass')
        self.other = User.objects.create_user(username='dave', password='pass')
        self.conn = make_connection(self.user)
        self.other_conn = make_connection(self.other, label='OtherConn')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {make_token(self.user)}')

    def _projects_url(self):
        return f'/api/connections/{self.conn.id}/projects/'

    # --- Authentication ---

    def test_list_requires_auth(self):
        self.client.credentials()
        resp = self.client.get(self._projects_url())
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    # --- List ---

    def test_list_projects_for_own_connection(self):
        make_project(self.conn, kobo_uid='p1', name='Survey A')
        make_project(self.other_conn, kobo_uid='p2', name='Survey B')
        resp = self.client.get(self._projects_url())
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        names = [p['name'] for p in resp.data['results']]
        self.assertIn('Survey A', names)
        self.assertNotIn('Survey B', names)

    # --- Create ---

    @patch('projects.views.MonitoredProjectViewSet._register_scheduler_job')
    def test_create_project(self, mock_register):
        payload = {
            'kobo_uid': 'newuid',
            'name': 'New Survey',
            'poll_interval_seconds': 120,
        }
        resp = self.client.post(self._projects_url(), payload, format='json')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertTrue(MonitoredProject.objects.filter(kobo_uid='newuid').exists())
        mock_register.assert_called_once()

    @patch('projects.views.MonitoredProjectViewSet._register_scheduler_job')
    def test_create_project_wrong_connection_id(self, mock_register):
        resp = self.client.post(
            f'/api/connections/99999/projects/',
            {'kobo_uid': 'x', 'name': 'X'},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    # --- Retrieve ---

    def test_retrieve_own_project(self):
        p = make_project(self.conn)
        resp = self.client.get(f'/api/projects/{p.id}/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['name'], 'My Survey')

    def test_retrieve_other_users_project_returns_404(self):
        p = make_project(self.other_conn, kobo_uid='other', name='Other Survey')
        resp = self.client.get(f'/api/projects/{p.id}/')
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    # --- Patch ---

    def test_patch_project_name(self):
        p = make_project(self.conn)
        with patch('poller.scheduler.get_scheduler') as mock_sched:
            mock_sched.return_value.get_job.return_value = None
            resp = self.client.patch(f'/api/projects/{p.id}/', {'name': 'Renamed'}, format='json')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        p.refresh_from_db()
        self.assertEqual(p.name, 'Renamed')

    # --- Delete ---

    def test_delete_own_project(self):
        p = make_project(self.conn)
        with patch('poller.scheduler.get_scheduler') as mock_sched:
            mock_sched.return_value.get_job.return_value = None
            resp = self.client.delete(f'/api/projects/{p.id}/')
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(MonitoredProject.objects.filter(id=p.id).exists())

    def test_delete_other_users_project_denied(self):
        p = make_project(self.other_conn, kobo_uid='otherown', name='Other')
        resp = self.client.delete(f'/api/projects/{p.id}/')
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(MonitoredProject.objects.filter(id=p.id).exists())


# ---------------------------------------------------------------------------
# AvailableProjectsView tests
# ---------------------------------------------------------------------------

class AvailableProjectsViewTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='eve', password='pass')
        self.conn = make_connection(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {make_token(self.user)}')

    def _url(self):
        return f'/api/connections/{self.conn.id}/available-projects/'

    @patch('projects.views.requests.get')
    def test_returns_project_list(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            'count': 1,
            'results': [
                {
                    'uid': 'abc123',
                    'name': 'Survey One',
                    'deployment_status': 'deployed',
                    'date_modified': '2024-01-01T00:00:00Z',
                }
            ],
        }
        mock_get.return_value = mock_resp

        resp = self.client.get(self._url())
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['count'], 1)
        self.assertEqual(resp.data['results'][0]['uid'], 'abc123')

    @patch('projects.views.requests.get')
    def test_kobo_non_200_returns_502(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.status_code = 403
        mock_get.return_value = mock_resp

        resp = self.client.get(self._url())
        self.assertEqual(resp.status_code, status.HTTP_502_BAD_GATEWAY)

    @patch('projects.views.requests.get', side_effect=__import__('requests').RequestException('timeout'))
    def test_network_error_returns_502(self, mock_get):
        resp = self.client.get(self._url())
        self.assertEqual(resp.status_code, status.HTTP_502_BAD_GATEWAY)

    def test_wrong_connection_id_returns_404(self):
        resp = self.client.get(f'/api/connections/99999/available-projects/')
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_other_users_connection_returns_404(self):
        other = User.objects.create_user(username='frank', password='pass')
        other_conn = make_connection(other, label='OtherConn')
        resp = self.client.get(f'/api/connections/{other_conn.id}/available-projects/')
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
