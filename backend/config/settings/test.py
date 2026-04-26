from .base import *  # noqa: F401, F403

DEBUG = True

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
    }
}

# Valid 32-byte Fernet key for tests (non-secret, test-only)
FIELD_ENCRYPTION_KEY = 'itwaHCK3QRjffUkYLAGBkINzsBH4ZrHoQOxsuxPaHiM='

CORS_ALLOWED_ORIGINS = ['http://localhost:5173']

# Silence logging during tests
import logging
logging.disable(logging.CRITICAL)
