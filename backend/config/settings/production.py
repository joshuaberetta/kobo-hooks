from .base import *

DEBUG = False

CORS_ALLOWED_ORIGINS = os.environ.get('CORS_ALLOWED_ORIGINS', '').split(',')

SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_SSL_REDIRECT = False  # Caddy handles TLS termination
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
