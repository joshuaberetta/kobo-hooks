from .base import *

DEBUG = True

CORS_ALLOWED_ORIGINS = os.environ.get(
    'CORS_ALLOWED_ORIGINS', 'http://localhost:5173'
).split(',')

# Show full errors in development
EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
