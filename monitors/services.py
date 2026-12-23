import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import requests
from django.db import transaction
from django.db.models import Q, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from .models import CheckResult, Incident, Monitor
from .notifications import aviso_incidente_aberto, aviso_incidente_resolvido


@dataclass
class HttpCheckOutcome:
    success: bool
    status_code: int | None
    response_time_ms: int | None
    failure_reason: str
    is_slow: bool = False


def extract_json_value(payload: Any, path: str) -> tuple[bool, Any]:
    """Navega em um payload JSON usando caminho separado por ponto (ex.: 'status' ou 'data.status')."""
    current = payload
    for part in path.split('.'):
        part = part.strip()
        if not part:
            continue
        if isinstance(current, dict) and part in current:
            current = current[part]
        elif isinstance(current, list) and part.isdigit():
            idx = int(part)
            if 0 <= idx < len(current):
                current = current[idx]
            else:
                return False, None
        else:
            return False, None
    return True, current


def compare_json_value(actual: Any, expected_str: str) -> bool:
    """Compara o valor extraído do JSON com o valor esperado informado como texto."""
    expected_clean = expected_str.strip()
    if isinstance(actual, bool):
        return str(actual).lower() == expected_clean.lower()
    if actual is None:
        return expected_clean.lower() in {'null', 'none', ''}
    return str(actual).strip() == expected_clean


def perform_http_check(monitor: Monitor) -> HttpCheckOutcome:
    """Executa a requisição HTTP e valida código de status, latência e campo JSON opcional."""
    started = time.monotonic()
    try:
        response = requests.get(
            monitor.url,
            timeout=monitor.timeout_seconds,
            headers={'User-Agent': 'GreenSignalMonitor/1.0'},
        )
    except requests.Timeout:
        elapsed_ms = int((time.monotonic() - started) * 1000)
        return HttpCheckOutcome(
            success=False,
            status_code=None,
            response_time_ms=elapsed_ms,
            failure_reason=f'Timeout após {monitor.timeout_seconds}s',
        )
    except requests.ConnectionError as exc:
        elapsed_ms = int((time.monotonic() - started) * 1000)
        return HttpCheckOutcome(
            success=False,
            status_code=None,
            response_time_ms=elapsed_ms,
            failure_reason=f'Erro de conexão: {exc}',
        )
    except requests.RequestException as exc:
        elapsed_ms = int((time.monotonic() - started) * 1000)
        return HttpCheckOutcome(
            success=False,
            status_code=None,
            response_time_ms=elapsed_ms,
            failure_reason=f'Erro na requisição: {exc}',
        )

    elapsed_ms = max(1, int((time.monotonic() - started) * 1000))

    if response.status_code != monitor.expected_status_code:
        return HttpCheckOutcome(
            success=False,
            status_code=response.status_code,
            response_time_ms=elapsed_ms,
            failure_reason=(
                f'Código HTTP inesperado: {response.status_code} '
                f'(esperado {monitor.expected_status_code})'
            ),
        )

    field_path = (monitor.json_field_path or '').strip()
    if field_path:
        try:
            payload = response.json()
        except ValueError:
            return HttpCheckOutcome(
                success=False,
                status_code=response.status_code,
                response_time_ms=elapsed_ms,
                failure_reason='Resposta não é um JSON válido',
            )

        found, actual = extract_json_value(payload, field_path)
        if not found:
            return HttpCheckOutcome(
                success=False,
                status_code=response.status_code,
                response_time_ms=elapsed_ms,
                failure_reason=f'Campo JSON "{field_path}" não encontrado na resposta',
            )

        expected_val = (monitor.json_expected_value or '').strip()
        if expected_val and not compare_json_value(actual, expected_val):
            return HttpCheckOutcome(
                success=False,
                status_code=response.status_code,
                response_time_ms=elapsed_ms,
                failure_reason=(
                    f'Campo JSON "{field_path}" retornou "{actual}" '
                    f'(esperado "{expected_val}")'
                ),
            )

    is_slow = elapsed_ms > monitor.latency_threshold_ms
    return HttpCheckOutcome(
        success=True,
        status_code=response.status_code,
        response_time_ms=elapsed_ms,
        failure_reason='',
        is_slow=is_slow,
    )


def available_check_lock(now: datetime, stale_seconds: int = 120) -> Q:
    stale_cutoff = now - timedelta(seconds=stale_seconds)
    return Q(is_checking=False) | Q(checking_started_at__lt=stale_cutoff)


def claim_monitor_for_check(monitor_id: int, stale_seconds: int = 120) -> bool:
    """Reserva o monitor atomicamente para evitar duas checagens simultâneas."""
    now = timezone.now()
    updated = Monitor.objects.filter(
        pk=monitor_id,
        is_paused=False,
    ).filter(
        available_check_lock(now, stale_seconds)
    ).update(
        is_checking=True,
        checking_started_at=now,
    )
    return updated == 1


def execute_monitor_check(monitor_id: int) -> CheckResult | None:
    """Executa uma checagem completa do monitor, atualiza status e gerencia incidentes."""
    if not claim_monitor_for_check(monitor_id):
        return None

    try:
        monitor = Monitor.objects.get(pk=monitor_id)
        manual_request = monitor.manual_check_requested_at
        outcome = perform_http_check(monitor)
        now = timezone.now()

        with transaction.atomic():
            monitor = Monitor.objects.select_for_update().get(pk=monitor_id)
            check = CheckResult.objects.create(
                monitor=monitor,
                checked_at=now,
                success=outcome.success,
                status_code=outcome.status_code,
                response_time_ms=outcome.response_time_ms,
                failure_reason=outcome.failure_reason,
                is_slow=outcome.is_slow,
                is_manual=manual_request is not None,
            )

            monitor.last_checked_at = now
            monitor.next_check_at = now + timedelta(seconds=monitor.check_interval_seconds)
            if monitor.manual_check_requested_at == manual_request:
                monitor.manual_check_requested_at = None
            monitor.last_response_time_ms = outcome.response_time_ms
            monitor.last_status_code = outcome.status_code

            if outcome.success:
                monitor.consecutive_failures = 0
                monitor.last_failure_reason = ''
                open_incidents = monitor.incidents.filter(ended_at__isnull=True)
                for incident in open_incidents:
                    incident.ended_at = now
                    incident.duration_seconds = max(
                        0,
                        int((now - incident.started_at).total_seconds()),
                    )
                    incident.save(update_fields=['ended_at', 'duration_seconds'])
                    # O aviso sai só depois que a transação grava o incidente.
                    transaction.on_commit(
                        lambda fechado=incident: aviso_incidente_resolvido(fechado)
                    )

                if not monitor.is_paused:
                    monitor.status = (
                        Monitor.Status.SLOW
                        if outcome.is_slow
                        else Monitor.Status.OPERATIONAL
                    )
            else:
                monitor.consecutive_failures += 1
                monitor.last_failure_reason = outcome.failure_reason
                if monitor.consecutive_failures >= 2:
                    if not monitor.is_paused:
                        monitor.status = Monitor.Status.DOWN
                    if not monitor.incidents.filter(ended_at__isnull=True).exists():
                        incident = Incident.objects.create(
                            monitor=monitor,
                            started_at=now,
                            reason=outcome.failure_reason,
                        )
                        transaction.on_commit(
                            lambda aberto=incident: aviso_incidente_aberto(aberto)
                        )

            monitor.save(
                update_fields=[
                    'status',
                    'consecutive_failures',
                    'last_checked_at',
                    'next_check_at',
                    'manual_check_requested_at',
                    'last_response_time_ms',
                    'last_status_code',
                    'last_failure_reason',
                    'updated_at',
                ]
            )
            return check
    finally:
        Monitor.objects.filter(pk=monitor_id).update(
            is_checking=False,
            checking_started_at=None,
        )


def pause_monitor(monitor: Monitor) -> None:
    monitor.is_paused = True
    monitor.status = Monitor.Status.PAUSED
    monitor.manual_check_requested_at = None
    monitor.save(update_fields=['is_paused', 'status', 'manual_check_requested_at', 'updated_at'])


def resume_monitor(monitor: Monitor) -> None:
    monitor.is_paused = False
    monitor.consecutive_failures = 0
    monitor.status = Monitor.Status.PENDING
    monitor.next_check_at = timezone.now()
    monitor.save(update_fields=['is_paused', 'consecutive_failures', 'status', 'next_check_at', 'updated_at'])


@transaction.atomic
def request_manual_check(monitor: Monitor) -> datetime | None:
    """Enfileira uma verificação manual para ser executada pelo processo worker."""
    now = timezone.now()
    updated = Monitor.objects.filter(pk=monitor.pk, is_paused=False).update(
        manual_check_requested_at=Coalesce('manual_check_requested_at', Value(now)),
        updated_at=now,
    )
    if not updated:
        return None
    monitor.refresh_from_db(fields=['manual_check_requested_at'])
    return monitor.manual_check_requested_at
