from django.db import models
from django.utils import timezone


def format_duration(seconds: int | None) -> str:
    """Formata uma duração em segundos para exibição legível em português."""
    if seconds is None:
        return '—'
    seconds = max(0, int(seconds))
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours > 0:
        return f'{hours}h {minutes:02d}m {secs:02d}s'
    if minutes > 0:
        return f'{minutes}m {secs:02d}s'
    return f'{secs}s'


class Monitor(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Aguardando primeira checagem'
        OPERATIONAL = 'operational', 'Operacional'
        SLOW = 'slow', 'Lento'
        DOWN = 'down', 'Indisponível'
        PAUSED = 'paused', 'Pausado'

    name = models.CharField('Nome', max_length=120)
    url = models.URLField('URL', max_length=500)
    check_interval_seconds = models.PositiveIntegerField(
        'Intervalo de checagem (segundos)',
        default=15,
    )
    timeout_seconds = models.PositiveIntegerField(
        'Tempo limite (segundos)',
        default=5,
    )
    expected_status_code = models.PositiveIntegerField(
        'Código HTTP esperado',
        default=200,
    )
    latency_threshold_ms = models.PositiveIntegerField(
        'Limite de lentidão (ms)',
        default=500,
    )
    json_field_path = models.CharField(
        'Campo JSON esperado (opcional)',
        max_length=120,
        blank=True,
        help_text='Ex.: status ou servico.status',
    )
    json_expected_value = models.CharField(
        'Valor JSON esperado (opcional)',
        max_length=120,
        blank=True,
        help_text='Ex.: ok',
    )

    status = models.CharField(
        'Status',
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    is_paused = models.BooleanField('Pausado', default=False)
    consecutive_failures = models.PositiveIntegerField('Falhas consecutivas', default=0)

    last_checked_at = models.DateTimeField('Última checagem', null=True, blank=True)
    next_check_at = models.DateTimeField('Próxima checagem', null=True, blank=True)
    last_response_time_ms = models.PositiveIntegerField(
        'Último tempo de resposta (ms)',
        null=True,
        blank=True,
    )
    last_status_code = models.PositiveIntegerField(
        'Último código HTTP',
        null=True,
        blank=True,
    )
    last_failure_reason = models.TextField('Último motivo de falha', blank=True)

    manual_check_requested_at = models.DateTimeField(
        'Checagem manual solicitada em',
        null=True,
        blank=True,
    )
    is_checking = models.BooleanField('Em verificação', default=False)
    checking_started_at = models.DateTimeField(
        'Verificação iniciada em',
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField('Criado em', auto_now_add=True)
    updated_at = models.DateTimeField('Atualizado em', auto_now=True)

    class Meta:
        ordering = ['name', 'id']
        verbose_name = 'Monitor'
        verbose_name_plural = 'Monitores'

    def __str__(self) -> str:
        return f'{self.name} ({self.get_status_display()})'

    def is_due(self, now=None) -> bool:
        if self.is_paused or self.is_checking:
            return False
        now = now or timezone.now()
        if self.manual_check_requested_at is not None:
            return True
        if self.next_check_at is None:
            return True
        return self.next_check_at <= now

    @property
    def open_incident(self):
        return self.incidents.filter(ended_at__isnull=True).first()

    @property
    def last_check(self):
        return self.checks.first()


class CheckResult(models.Model):
    monitor = models.ForeignKey(
        Monitor,
        on_delete=models.CASCADE,
        related_name='checks',
        verbose_name='Monitor',
    )
    checked_at = models.DateTimeField('Horário', default=timezone.now, db_index=True)
    success = models.BooleanField('Sucesso')
    status_code = models.PositiveIntegerField('Código HTTP', null=True, blank=True)
    response_time_ms = models.PositiveIntegerField('Duração (ms)', null=True, blank=True)
    failure_reason = models.TextField('Motivo da falha', blank=True)
    is_slow = models.BooleanField('Lento', default=False)
    is_manual = models.BooleanField('Checagem manual', default=False)

    class Meta:
        ordering = ['-checked_at', '-id']
        verbose_name = 'Resultado de checagem'
        verbose_name_plural = 'Resultados de checagem'

    def __str__(self) -> str:
        outcome = 'OK' if self.success else 'FALHA'
        return f'{self.monitor.name} - {outcome} ({self.checked_at:%d/%m %H:%M:%S})'


class Incident(models.Model):
    monitor = models.ForeignKey(
        Monitor,
        on_delete=models.CASCADE,
        related_name='incidents',
        verbose_name='Monitor',
    )
    started_at = models.DateTimeField('Início', default=timezone.now)
    ended_at = models.DateTimeField('Fim', null=True, blank=True)
    duration_seconds = models.PositiveIntegerField('Duração (s)', null=True, blank=True)
    reason = models.TextField('Motivo')

    class Meta:
        ordering = ['-started_at', '-id']
        verbose_name = 'Incidente'
        verbose_name_plural = 'Incidentes'

    def __str__(self) -> str:
        state = 'Aberto' if self.is_open else 'Encerrado'
        return f'[{state}] {self.monitor.name} - {self.started_at:%d/%m %H:%M:%S}'

    @property
    def is_open(self) -> bool:
        return self.ended_at is None

    @property
    def duration_display(self) -> str:
        if self.is_open:
            elapsed = int((timezone.now() - self.started_at).total_seconds())
            return f'Em andamento ({format_duration(elapsed)})'
        return format_duration(self.duration_seconds)
