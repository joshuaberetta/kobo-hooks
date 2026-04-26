from unittest.mock import patch, MagicMock

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from .models import KoboConnection
from .serializers import KoboConnectionSerializer

User = get_user_model()


def make_token(user):
    return str(RefreshToken.for_user(user).access_token)


def auth_header(user):
    return {'HTTP_AUTHORIZATION': f'Bearer {make_token(user)}'}


# ---------------------------------------------------------------------------
# Model tests
# ---------------------------------------------------------------------------

class KoboConnectionModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='alice', password='pass')

    def _make(self, server, custom_url=''):
        return KoboConnection(
            user=self.user,
            label='test',
            server=server,
            custom_url=custom_url,
            api_key='key123',
        )

    def test_base_url_global(self):
        conn = self._make('global')
        self.assertEqual(conn.base_url, 'https://kf.kobotoolbox.org')

    def test_base_url_eu(self):
        conn = self._make('eu')
        self.assertEqual(conn.base_url, 'https://eu.kobotoolbox.org')

    def test_base_url_custom(self):
        conn = self._make('custom', 'https://my.kobo.example.com')
        self.assertEqual(conn.base_url, 'https://my.kobo.example.com')

    def test_str(self):
        conn = self._make('global')
        conn.save()
        self.assertEqual(str(conn), 'alice — test')

    def test_unique_together_user_label(self):
        from django.db import IntegrityError
        KoboConnection.objects.create(
            user=self.user, label='dup', server='global', api_key='k1'
        )
        with self.assertRaises(IntegrityError):
            KoboConnection.objects.create(
                user=self.user, label='dup', server='eu', api_key='k2'
            )


# ---------------------------------------------------------------------------
# Serializer tests
# ---------------------------------------------------------------------------

class KoboConnectionSerializerTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='bob', password='pass')

    def _data(self, **overrides):
        base = {
            'label': 'My Kobo',
            'server': 'global',
            'custom_url': '',
            'api_key': 'secretkey',
        }
        base.update(overrides)
        return base

    def test_valid_global(self):
        s = KoboConnectionSerializer(data=self._data())
        self.assertTrue(s.is_valid(), s.errors)

    def test_valid_custom_with_url(self):
        s = KoboConnectionSerializer(
            data=self._data(server='custom', custom_url='https://custom.example.com')
        )
        self.assertTrue(s.is_valid(), s.errors)

    def test_invalid_custom_without_url(self):
        s = KoboConnectionSerializer(
            data=self._data(server='custom', custom_url='')
        )
        self.assertFalse(s.is_valid())
        self.assertIn('custom_url', s.errors)

    def test_api_key_write_only(self):
        conn = KoboConnection.objects.create(
            user=self.user, label='tst', server='global', api_key='secret'
        )
        s = KoboConnectionSerializer(conn)
        self.assertNotIn('api_key', s.data)

    def test_base_url_read_only(self):
        conn = KoboConnection.objects.create(
            user=self.user, label='tst2', server='eu', api_key='secret'
        )
        s = KoboConnectionSerializer(conn)
        self.assertEqual(s.data['base_url'], 'https://eu.kobotoolbox.org')


# ---------------------------------------------------------------------------
# API tests
# ---------------------------------------------------------------------------

class KoboConnectionAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='carol', password='pass')
        self.other = User.objects.create_user(username='dave', password='pass')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {make_token(self.user)}')

    def _create_connection(self, user=None, label='Conn1'):
        u = user or self.user
        return KoboConnection.objects.create(
            user=u, label=label, server='global', api_key='k'
        )

    # --- Authentication ---

    def test_list_requires_auth(self):
        self.client.credentials()
        resp = self.client.get('/api/connections/')
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    # --- List ---

    def test_list_returns_only_own_connections(self):
        self._create_connection(self.user, 'Mine')
        self._create_connection(self.other, 'Theirs')
        resp = self.client.get('/api/connections/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        labels = [c['label'] for c in resp.data['results']]
        self.assertIn('Mine', labels)
        self.assertNotIn('Theirs', labels)

    # --- Create ---

    def test_create_connection(self):
        payload = {
            'label': 'New Conn',
            'server': 'global',
            'custom_url': '',
            'api_key': 'mykey',
        }
        resp = self.client.post('/api/connections/', payload, format='json')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(KoboConnection.objects.filter(user=self.user).count(), 1)

    def test_create_custom_server_without_url_fails(self):
        payload = {
            'label': 'Bad Conn',
            'server': 'custom',
            'custom_url': '',
            'api_key': 'mykey',
        }
        resp = self.client.post('/api/connections/', payload, format='json')
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    # --- Retrieve ---

    def test_retrieve_own_connection(self):
        conn = self._create_connection()
        resp = self.client.get(f'/api/connections/{conn.id}/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['label'], 'Conn1')

    def test_retrieve_other_users_connection_returns_404(self):
        conn = self._create_connection(self.other, 'Other')
        resp = self.client.get(f'/api/connections/{conn.id}/')
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    # --- Update ---

    def test_patch_label(self):
        conn = self._create_connection()
        resp = self.client.patch(f'/api/connections/{conn.id}/', {'label': 'Updated'}, format='json')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        conn.refresh_from_db()
        self.assertEqual(conn.label, 'Updated')

    # --- Delete ---

    def test_delete_own_connection(self):
        conn = self._create_connection()
        resp = self.client.delete(f'/api/connections/{conn.id}/')
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(KoboConnection.objects.filter(id=conn.id).exists())

    def test_delete_other_users_connection_denied(self):
        conn = self._create_connection(self.other, 'Other')
        resp = self.client.delete(f'/api/connections/{conn.id}/')
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(KoboConnection.objects.filter(id=conn.id).exists())

    # --- Validate action ---

    @patch('accounts.views.requests.get')
    def test_validate_success(self, mock_get):
        conn = self._create_connection()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_get.return_value = mock_resp

        resp = self.client.post(f'/api/connections/{conn.id}/validate/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        conn.refresh_from_db()
        self.assertTrue(conn.validated)
        self.assertIsNotNone(conn.validated_at)

    @patch('accounts.views.requests.get')
    def test_validate_kobo_non_200(self, mock_get):
        conn = self._create_connection()
        mock_resp = MagicMock()
        mock_resp.status_code = 401
        mock_get.return_value = mock_resp

        resp = self.client.post(f'/api/connections/{conn.id}/validate/')
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        conn.refresh_from_db()
        self.assertFalse(conn.validated)

    @patch('accounts.views.requests.get', side_effect=__import__('requests').RequestException('network error'))
    def test_validate_network_error(self, mock_get):
        conn = self._create_connection()
        resp = self.client.post(f'/api/connections/{conn.id}/validate/')
        self.assertEqual(resp.status_code, status.HTTP_502_BAD_GATEWAY)
        conn.refresh_from_db()
        self.assertFalse(conn.validated)
