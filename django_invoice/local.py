from .settings import *

if not DATABASE_URL:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

DEBUG = True

STATICFILES_STORAGE = "django.contrib.staticfiles.storage.StaticFilesStorage"

