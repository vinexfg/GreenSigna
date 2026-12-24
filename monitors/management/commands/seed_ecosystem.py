from django.core.management.base import BaseCommand

from monitors.models import Monitor

ECOSYSTEM_MONITORS = [
    {
        'url': 'http://127.0.0.1:8001/health',
        'defaults': {
            'name': 'API Demo Local',
            'check_interval_seconds': 5,
            'timeout_seconds': 3,
            'expected_status_code': 200,
            'latency_threshold_ms': 500,
            'json_field_path': 'status',
            'json_expected_value': 'ok',
        },
    },
    {
        'url': 'http://127.0.0.1:8080/health',
        'defaults': {
            'name': 'NexusCoreERP',
            'check_interval_seconds': 10,
            'timeout_seconds': 3,
            'expected_status_code': 200,
            'latency_threshold_ms': 500,
            'json_field_path': 'status',
            'json_expected_value': 'ok',
        },
    },
    {
        'url': 'http://127.0.0.1:4174/api/health',
        'defaults': {
            'name': 'BackupRestoreChecker',
            'check_interval_seconds': 10,
            'timeout_seconds': 3,
            'expected_status_code': 200,
            'latency_threshold_ms': 500,
            'json_field_path': 'status',
            'json_expected_value': 'ok',
        },
    },
    {
        'url': 'http://127.0.0.1:4174/api/backup-health',
        'defaults': {
            'name': 'Última restauração do Checker',
            'check_interval_seconds': 10,
            'timeout_seconds': 3,
            'expected_status_code': 200,
            'latency_threshold_ms': 500,
            'json_field_path': 'status',
            'json_expected_value': 'ok',
        },
    },
]


class Command(BaseCommand):
    help = 'Cadastra os monitores do ecossistema, incluindo disponibilidade e restauração do Checker.'

    def handle(self, *args, **options):
        for spec in ECOSYSTEM_MONITORS:
            monitor, created = Monitor.objects.get_or_create(
                url=spec['url'],
                defaults=spec['defaults'],
            )
            if created:
                self.stdout.write(self.style.SUCCESS(f'Monitor "{monitor.name}" criado ({monitor.url}).'))
            else:
                self.stdout.write(self.style.WARNING(f'Monitor "{monitor.name}" já cadastrado ({monitor.url}).'))
