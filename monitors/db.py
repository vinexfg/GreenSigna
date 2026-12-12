"""Ajustes do SQLite aplicados em cada conexão nova."""

from django.db.backends.signals import connection_created

WAL_SIGNAL_UID = 'monitors.sqlite_wal'


def apply_sqlite_pragmas(sender, connection, **kwargs):
    """Liga o modo WAL para o painel ler enquanto o worker grava."""
    if connection.vendor != 'sqlite':
        return
    name = connection.settings_dict.get('NAME')
    if not name or name == ':memory:':
        return
    with connection.cursor() as cursor:
        cursor.execute('PRAGMA journal_mode=WAL;')
        cursor.execute('PRAGMA synchronous=NORMAL;')


def connect_sqlite_pragmas():
    connection_created.connect(
        apply_sqlite_pragmas,
        dispatch_uid=WAL_SIGNAL_UID,
    )
