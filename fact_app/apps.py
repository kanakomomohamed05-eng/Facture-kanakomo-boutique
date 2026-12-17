from django.apps import AppConfig


def _set_pg_search_path(sender, connection, **kwargs):
    if connection.vendor == 'postgresql':
        from django.conf import settings
        schema = getattr(settings, 'DB_SCHEMA', '').strip()
        if schema:
            with connection.cursor() as cursor:
                cursor.execute(f'SET search_path TO "{schema}", public')


class FactAppConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'fact_app'

    def ready(self):
        from django.db.backends.signals import connection_created
        connection_created.connect(_set_pg_search_path, dispatch_uid='fact_app_set_pg_search_path')
