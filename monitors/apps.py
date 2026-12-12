from django.apps import AppConfig


class MonitorsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'monitors'

    def ready(self):
        from monitors.db import connect_sqlite_pragmas

        connect_sqlite_pragmas()
