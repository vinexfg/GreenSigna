import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .forms import MonitorForm
from .models import Incident, Monitor
from .services import pause_monitor, request_manual_check, resume_monitor


@login_required
def dashboard(request):
    monitors = list(Monitor.objects.all())
    open_incidents = Incident.objects.filter(ended_at__isnull=True).select_related('monitor')

    counts = {
        'total': len(monitors),
        'operational': sum(1 for m in monitors if m.status == Monitor.Status.OPERATIONAL),
        'slow': sum(1 for m in monitors if m.status == Monitor.Status.SLOW),
        'down': sum(1 for m in monitors if m.status == Monitor.Status.DOWN),
        'paused': sum(1 for m in monitors if m.status == Monitor.Status.PAUSED),
        'pending': sum(1 for m in monitors if m.status == Monitor.Status.PENDING),
        'open_incidents': open_incidents.count(),
    }

    return render(
        request,
        'monitors/dashboard.html',
        {
            'monitors': monitors,
            'open_incidents': open_incidents,
            'counts': counts,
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


@login_required
def monitor_detail(request, pk: int):
    monitor = get_object_or_404(Monitor, pk=pk)
    checks = list(monitor.checks.all()[:50])
    incidents = list(monitor.incidents.all()[:30])

    # Dados do gráfico em ordem cronológica (últimas 30 checagens)
    chart_checks = list(reversed(checks[:30]))
    chart_points = [
        {
            'label': timezone.localtime(c.checked_at).strftime('%H:%M:%S'),
            'ms': c.response_time_ms or 0,
            'success': c.success,
            'is_slow': c.is_slow,
        }
        for c in chart_checks
    ]

    return render(
        request,
        'monitors/monitor_detail.html',
        {
            'monitor': monitor,
            'checks': checks,
            'incidents': incidents,
            'chart_points_json': json.dumps(chart_points),
        },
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
    if monitor.is_paused:
        messages.warning(
            request,
            f'O monitor "{monitor.name}" está pausado. Retome-o antes de verificar.',
        )
    else:
        request_manual_check(monitor)
        messages.success(
            request,
            f'Verificação manual de "{monitor.name}" enfileirada para o worker.',
        )
    return _safe_redirect(request)


@login_required
@require_POST
def monitor_delete(request, pk: int):
    monitor = get_object_or_404(Monitor, pk=pk)
    name = monitor.name
    monitor.delete()
    messages.success(request, f'Monitor "{name}" removido.')
    return redirect('dashboard')
