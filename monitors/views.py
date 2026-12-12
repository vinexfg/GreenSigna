import csv
import json
from datetime import timedelta
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.text import slugify
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .forms import MonitorForm
from .models import CheckResult, Incident, Monitor
from .notifications import canais_configurados
from .services import pause_monitor, request_manual_check, resume_monitor


@login_required
def dashboard(request):
    todos = list(Monitor.objects.all())
    busca = (request.GET.get('q') or '').strip()
    if busca:
        termo = busca.casefold()
        monitors = [
            m for m in todos if termo in m.name.casefold() or termo in m.url.casefold()
        ]
    else:
        monitors = todos

    open_incidents = Incident.objects.filter(ended_at__isnull=True).select_related('monitor')

    counts = {
        'total': len(todos),
        'operational': sum(1 for m in todos if m.status == Monitor.Status.OPERATIONAL),
        'slow': sum(1 for m in todos if m.status == Monitor.Status.SLOW),
        'down': sum(1 for m in todos if m.status == Monitor.Status.DOWN),
        'paused': sum(1 for m in todos if m.status == Monitor.Status.PAUSED),
        'pending': sum(1 for m in todos if m.status == Monitor.Status.PENDING),
        'open_incidents': open_incidents.count(),
    }

    active_count = counts['total'] - counts['paused']
    if counts['down'] > 0:
        n = counts['down']
        overall_health = {
            'tone': 'tone-red',
            'label': f"{n} {'serviço indisponível' if n == 1 else 'serviços indisponíveis'}",
        }
    elif counts['slow'] > 0:
        n = counts['slow']
        overall_health = {
            'tone': 'tone-amber',
            'label': f"{n} {'serviço lento' if n == 1 else 'serviços lentos'}",
        }
    elif active_count > 0 and counts['operational'] == active_count:
        overall_health = {'tone': 'tone-green', 'label': 'Todos os sistemas operacionais'}
    else:
        overall_health = {
            'tone': 'tone-blue',
            'label': f"{counts['operational']} de {counts['total']} serviços operacionais",
        }

    all_recent_checks = []
    for m in todos:
        recent = list(reversed(list(m.checks.all()[:30])))
        m.recent_ticks = recent
        if recent:
            ok_count = sum(1 for c in recent if c.success)
            pct = round((ok_count / len(recent)) * 100)
            m.uptime_pct_display = f'{pct}%'
        else:
            m.uptime_pct_display = '—'
        all_recent_checks.extend(recent)

    checks_analyzed_count = len(all_recent_checks)
    if checks_analyzed_count > 0:
        ok_total = sum(1 for c in all_recent_checks if c.success)
        availability_pct = round((ok_total / checks_analyzed_count) * 100)
        availability_display = f'{availability_pct}%'
        gauge_circumference = 326.73
        gauge_offset = round(gauge_circumference * (1 - availability_pct / 100), 2)
        latencies = [c.response_time_ms for c in all_recent_checks if c.response_time_ms is not None]
        avg_latency_ms = round(sum(latencies) / len(latencies)) if latencies else None
    else:
        availability_display = '—'
        gauge_circumference = 326.73
        gauge_offset = gauge_circumference
        avg_latency_ms = None

    recent_activity = list(CheckResult.objects.select_related('monitor')[:8])
    recent_incidents = list(Incident.objects.select_related('monitor')[:4])

    # Série do gráfico: últimas checagens de todos os monitores, em ordem.
    chart_checks = list(
        CheckResult.objects.select_related('monitor').order_by('-checked_at', '-pk')[:24]
    )
    chart_points = [
        {
            'label': timezone.localtime(c.checked_at).strftime('%H:%M'),
            'ms': c.response_time_ms or 0,
            'success': c.success,
            'is_slow': c.is_slow,
            'monitor': c.monitor.name,
        }
        for c in reversed(chart_checks)
    ]

    return render(
        request,
        'monitors/dashboard.html',
        {
            'monitors': monitors,
            'busca': busca,
            'open_incidents': open_incidents,
            'counts': counts,
            'active_count': active_count,
            'overall_health': overall_health,
            'availability_display': availability_display,
            'gauge_circumference': gauge_circumference,
            'gauge_offset': gauge_offset,
            'avg_latency_ms': avg_latency_ms,
            'checks_analyzed_count': checks_analyzed_count,
            'recent_activity': recent_activity,
            'recent_incidents': recent_incidents,
            'chart_points_json': json.dumps(chart_points),
        },
    )


@login_required
def monitor_create(request):
    if request.method == 'POST':
        form = MonitorForm(request.POST)
        if form.is_valid():
            monitor = form.save()
            messages.success(request, f'Monitor "{monitor.name}" cadastrado com sucesso.')
            return redirect('monitor_detail', pk=monitor.pk)
    else:
        form = MonitorForm()

    return render(
        request,
        'monitors/monitor_form.html',
        {
            'form': form,
            'is_edit': False,
        },
    )


@login_required
def monitor_edit(request, pk: int):
    monitor = get_object_or_404(Monitor, pk=pk)
    if request.method == 'POST':
        form = MonitorForm(request.POST, instance=monitor)
        if form.is_valid():
            monitor = form.save()
            messages.success(request, f'Monitor "{monitor.name}" atualizado.')
            return redirect('monitor_detail', pk=monitor.pk)
    else:
        form = MonitorForm(instance=monitor)

    return render(
        request,
        'monitors/monitor_form.html',
        {
            'form': form,
            'monitor': monitor,
            'is_edit': True,
        },
    )


PERIODOS_DETALHE = {
    '1h': ('1 hora', timedelta(hours=1)),
    '24h': ('24 horas', timedelta(hours=24)),
    '7d': ('7 dias', timedelta(days=7)),
}
MAX_PONTOS_GRAFICO = 60


@login_required
def monitor_detail(request, pk: int):
    monitor = get_object_or_404(Monitor, pk=pk)
    checks = list(monitor.checks.all()[:50])
    incidents = list(monitor.incidents.all()[:30])

    periodo = request.GET.get('periodo', '24h')
    if periodo not in PERIODOS_DETALHE:
        periodo = '24h'
    periodo_rotulo, janela = PERIODOS_DETALHE[periodo]

    # Série do gráfico dentro do período escolhido, em ordem cronológica.
    desde = timezone.now() - janela
    no_periodo = list(
        monitor.checks.filter(checked_at__gte=desde).order_by('-checked_at', '-pk')[:600]
    )
    no_periodo.reverse()
    if len(no_periodo) > MAX_PONTOS_GRAFICO:
        passo = len(no_periodo) / MAX_PONTOS_GRAFICO
        no_periodo = [no_periodo[int(i * passo)] for i in range(MAX_PONTOS_GRAFICO)]

    chart_points = [
        {
            'label': timezone.localtime(c.checked_at).strftime('%H:%M:%S'),
            'ms': c.response_time_ms or 0,
            'success': c.success,
            'is_slow': c.is_slow,
        }
        for c in no_periodo
    ]

    return render(
        request,
        'monitors/monitor_detail.html',
        {
            'monitor': monitor,
            'checks': checks,
            'incidents': incidents,
            'chart_points_json': json.dumps(chart_points),
            'chart_count': len(chart_points),
            'periodo': periodo,
            'periodo_rotulo': periodo_rotulo,
            'periodo_opcoes': [(chave, dados[0]) for chave, dados in PERIODOS_DETALHE.items()],
        },
    )


@login_required
@require_GET
def monitor_checks_csv(request, pk: int):
    """Baixa o histórico de checagens do monitor em CSV (abre no Excel)."""
    monitor = get_object_or_404(Monitor, pk=pk)
    nome_arquivo = slugify(monitor.name) or f'monitor-{monitor.pk}'

    resposta = HttpResponse(content_type='text/csv; charset=utf-8')
    resposta['Content-Disposition'] = (
        f'attachment; filename="checagens-{nome_arquivo}.csv"'
    )
    resposta.write('\ufeff')  # ajuda o Excel a ler os acentos

    escritor = csv.writer(resposta, delimiter=';')
    escritor.writerow(['Monitor', 'Horario', 'Resultado', 'HTTP', 'Duracao (ms)', 'Origem', 'Motivo da falha'])
    for check in monitor.checks.order_by('-checked_at', '-pk'):
        if not check.success:
            resultado = 'Falha'
        elif check.is_slow:
            resultado = 'Lento'
        else:
            resultado = 'OK'
        escritor.writerow([
            monitor.name,
            timezone.localtime(check.checked_at).strftime('%d/%m/%Y %H:%M:%S'),
            resultado,
            check.status_code if check.status_code is not None else '',
            check.response_time_ms if check.response_time_ms is not None else '',
            'Manual' if check.is_manual else 'Automatica',
            check.failure_reason,
        ])
    return resposta


@login_required
def settings_view(request):
    if request.method == 'POST':
        user = request.user
        user.first_name = (request.POST.get('first_name') or '').strip()[:150]
        user.last_name = (request.POST.get('last_name') or '').strip()[:150]
        user.save(update_fields=['first_name', 'last_name'])
        messages.success(request, 'Perfil atualizado.')
        return redirect('settings')
    return render(
        request,
        'monitors/settings.html',
        {'canais': canais_configurados()},
    )


def _safe_redirect(request, fallback: str = 'dashboard'):
    """Redireciona apenas para rotas internas seguras do mesmo host."""
    next_url = request.POST.get('next')
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect(fallback)


@login_required
@require_POST
def monitor_pause(request, pk: int):
    monitor = get_object_or_404(Monitor, pk=pk)
    pause_monitor(monitor)
    messages.info(request, f'Monitor "{monitor.name}" pausado.')
    return _safe_redirect(request)


@login_required
@require_POST
def monitor_resume(request, pk: int):
    monitor = get_object_or_404(Monitor, pk=pk)
    resume_monitor(monitor)
    messages.success(request, f'Monitor "{monitor.name}" retomado e aguardando checagem.')
    return _safe_redirect(request)


@login_required
@require_POST
def monitor_check_now(request, pk: int):
    monitor = get_object_or_404(Monitor, pk=pk)
    queued_at = request_manual_check(monitor)
    if queued_at is None:
        message = f'O monitor "{monitor.name}" está pausado. Retome-o antes de verificar.'
        if request.headers.get('Accept') == 'application/json':
            return JsonResponse({'message': message}, status=409)
        messages.warning(request, message)
    else:
        if request.headers.get('Accept') == 'application/json':
            status_path = reverse('monitor_check_status', args=[pk])
            query = urlencode({'requested_at': queued_at.isoformat()})
            return JsonResponse({
                'status_url': f'{status_path}?{query}',
                'timeout_seconds': monitor.timeout_seconds,
            }, status=202)
        messages.success(
            request,
            f'Verificação manual de "{monitor.name}" enfileirada para o worker.',
        )
    return _safe_redirect(request)


@login_required
@require_GET
@never_cache
def monitor_check_status(request, pk: int):
    monitor = get_object_or_404(Monitor, pk=pk)
    try:
        requested_at = parse_datetime(request.GET.get('requested_at', ''))
    except ValueError:
        requested_at = None
    if requested_at is None or timezone.is_naive(requested_at):
        return JsonResponse({'message': 'Horário da solicitação inválido.'}, status=400)

    if monitor.manual_check_requested_at == requested_at:
        started_at = monitor.checking_started_at
        state = 'running' if started_at and started_at >= requested_at else 'queued'
        return JsonResponse({'state': state})

    result = monitor.checks.filter(is_manual=True, checked_at__gte=requested_at).order_by('checked_at', 'pk').first()
    if result is None:
        return JsonResponse({'state': 'cancelled'})
    return JsonResponse({
        'state': 'completed',
        'success': result.success,
        'slow': result.is_slow,
        'status_code': result.status_code,
        'response_time_ms': result.response_time_ms,
        'failure_reason': result.failure_reason,
    })


@login_required
@require_POST
def monitor_delete(request, pk: int):
    monitor = get_object_or_404(Monitor, pk=pk)
    name = monitor.name
    monitor.delete()
    messages.success(request, f'Monitor "{name}" removido.')
    return redirect('dashboard')
