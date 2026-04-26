from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()


def make_token(user):
    return str(RefreshToken.for_user(user).access_token)


class CurrentUserViewTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='testuser', password='pass', email='test@example.com'
        )
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {make_token(self.user)}')

    def test_returns_user_info(self):
        resp = self.client.get('/api/auth/me/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['username'], 'testuser')
        self.assertEqual(resp.data['email'], 'test@example.com')
        self.assertEqual(resp.data['id'], self.user.id)

    def test_requires_auth(self):
        self.client.credentials()
        resp = self.client.get('/api/auth/me/')
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_token_obtain_pair(self):
        self.client.credentials()
        resp = self.client.post(
            '/api/auth/token/',
            {'username': 'testuser', 'password': 'pass'},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn('access', resp.data)
        self.assertIn('refresh', resp.data)

    def test_token_obtain_wrong_credentials(self):
        self.client.credentials()
        resp = self.client.post(
            '/api/auth/token/',
            {'username': 'testuser', 'password': 'wrong'},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_token_refresh(self):
        refresh = str(RefreshToken.for_user(self.user))
        self.client.credentials()
        resp = self.client.post(
            '/api/auth/token/refresh/',
            {'refresh': refresh},
            format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn('access', resp.data)
