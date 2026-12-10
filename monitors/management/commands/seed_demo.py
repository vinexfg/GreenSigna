from django.core.management.base import BaseCommand

from monitors.models import Monitor


class Command(BaseCommand):
    help = 'Cadastra um monitor padrão apontando para o serviço de demonstração local.'

    def handle(self, *args, **options):
        monitor, created = Monitor.objects.get_or_create(
            url='http://127.0.0.1:8001/health',
            defaults={
                'name': 'API Demo Local',
                'check_interval_seconds': 5,
                'timeout_seconds': 3,
                'expected_status_code': 200,
                'latency_threshold_ms': 500,
                'json_field_path': 'status',
                'json_expected_value': 'ok',
            },
        )
        if created:
            self.stdout.write(self.style.SUCCESS(f'Monitor "{monitor.name}" criado com sucesso.'))
        else:
            self.stdout.write(self.style.WARNING(f'Monitor "{monitor.name}" já estava cadastrado.'))
