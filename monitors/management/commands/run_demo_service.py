from django.core.management.base import BaseCommand

from demo_service import create_demo_server


class Command(BaseCommand):
    help = 'Inicia o serviço HTTP local de demonstração com modos normal, lento e indisponível (503).'

    def add_arguments(self, parser):
        parser.add_argument('--host', default='127.0.0.1', help='Host de escuta (padrão: 127.0.0.1).')
        parser.add_argument('--port', type=int, default=8001, help='Porta de escuta (padrão: 8001).')
        parser.add_argument(
            '--mode',
            default='normal',
            choices=['normal', 'lento', 'indisponivel'],
            help='Modo inicial do serviço (padrão: normal).',
        )
        parser.add_argument(
            '--slow-delay',
            type=float,
            default=1.2,
            help='Atraso em segundos no modo lento (padrão: 1.2).',
        )

    def handle(self, *args, **options):
        host = options['host']
        port = options['port']
        mode = options['mode']
        slow_delay = options['slow_delay']

        server, _ = create_demo_server(
            host=host,
            port=port,
            initial_mode=mode,
            slow_delay=slow_delay,
        )
        self.stdout.write(
            self.style.SUCCESS(
                f'Serviço de Demo ativo em http://{host}:{port}/health '
                f'(painel de controle: http://{host}:{port}/control | modo inicial: {mode})'
            )
        )
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            self.stdout.write(self.style.WARNING('\nServiço de Demo encerrado.'))
        finally:
            server.server_close()
