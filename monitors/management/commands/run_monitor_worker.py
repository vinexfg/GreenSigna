import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.db.models import F, Q
from django.utils import timezone

from monitors.models import Monitor
from monitors.services import execute_monitor_check


class Command(BaseCommand):
    help = 'Executa o worker de checagem automática e manual dos monitores em processo separado.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--poll-interval',
            type=float,
            default=1.0,
            help='Intervalo em segundos entre varreduras da fila (padrão: 1.0).',
        )
        parser.add_argument(
            '--workers',
            type=int,
            default=4,
            help='Número máximo de checagens paralelas de monitores distintos (padrão: 4).',
        )
        parser.add_argument(
            '--once',
            action='store_true',
            help='Executa apenas uma rodada de checagens pendentes e encerra.',
        )

    def handle(self, *args, **options):
        poll_interval = max(0.2, options['poll_interval'])
        max_workers = max(1, options['workers'])
        run_once = options['once']

        self.stdout.write(
            self.style.SUCCESS(
                f'Green Signal Worker iniciado (poll={poll_interval}s, workers={max_workers}).'
            )
        )

        try:
            while True:
                close_old_connections()
                due_ids = self._get_due_monitor_ids()

                if due_ids:
                    self._process_batch(due_ids, max_workers)

                if run_once:
                    break

                time.sleep(poll_interval)
        except KeyboardInterrupt:
            self.stdout.write(self.style.WARNING('\nWorker encerrado pelo usuário.'))

    def _get_due_monitor_ids(self) -> list[int]:
        now = timezone.now()
        due_monitors = (
            Monitor.objects.filter(
                is_paused=False,
                is_checking=False,
            )
            .filter(
                Q(manual_check_requested_at__isnull=False)
                | Q(next_check_at__isnull=True)
                | Q(next_check_at__lte=now)
            )
            .order_by(
                F('manual_check_requested_at').asc(nulls_last=True),
                F('next_check_at').asc(nulls_first=True),
                'id',
            )
            .values_list('id', flat=True)
        )
        return list(due_monitors)

    def _process_batch(self, monitor_ids: list[int], max_workers: int) -> None:
        if max_workers == 1 or len(monitor_ids) == 1:
            for monitor_id in monitor_ids:
                self._run_single(monitor_id)
            return

        with ThreadPoolExecutor(max_workers=min(max_workers, len(monitor_ids))) as pool:
            futures = {pool.submit(self._run_single, mid): mid for mid in monitor_ids}
            for future in as_completed(futures):
                try:
                    future.result()
                except Exception as exc:
                    self.stderr.write(
                        self.style.ERROR(f'Erro inesperado ao checar monitor {futures[future]}: {exc}')
                    )

    def _run_single(self, monitor_id: int) -> None:
        close_old_connections()
        try:
            result = execute_monitor_check(monitor_id)
            if result is None:
                return
            timestamp = timezone.localtime(result.checked_at).strftime('%H:%M:%S')
            manual_tag = ' [MANUAL]' if result.is_manual else ''
            if result.success:
                slow_tag = ' (LENTO)' if result.is_slow else ''
                self.stdout.write(
                    self.style.SUCCESS(
                        f'[{timestamp}] {result.monitor.name}{manual_tag} -> '
                        f'OK ({result.status_code}) em {result.response_time_ms}ms{slow_tag}'
                    )
                )
            else:
                self.stdout.write(
                    self.style.ERROR(
                        f'[{timestamp}] {result.monitor.name}{manual_tag} -> '
                        f'FALHA: {result.failure_reason}'
                    )
                )
        finally:
            close_old_connections()
