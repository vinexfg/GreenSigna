"""Avisos de incidente por e-mail e Telegram.

Os canais só são usados quando a configuração existe. Um canal com erro não
impede o outro, e nada quebra a checagem do monitor.
"""

import logging

import requests
from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


def _destinos_email() -> list[str]:
    bruto = str(getattr(settings, 'ALERT_EMAIL_TO', '') or '')
    return [end.strip() for end in bruto.split(',') if end.strip()]


def canais_configurados() -> dict[str, bool]:
    """Diz quais canais estão prontos, para a tela de Configurações."""
    return {
        'email': bool(_destinos_email()),
        'telegram': bool(
            getattr(settings, 'TELEGRAM_BOT_TOKEN', '')
            and getattr(settings, 'TELEGRAM_CHAT_ID', '')
        ),
    }


def _enviar_email(assunto: str, texto: str) -> None:
    destino = _destinos_email()
    if not destino:
        return
    send_mail(
        assunto,
        texto,
        settings.DEFAULT_FROM_EMAIL,
        destino,
        fail_silently=False,
    )


def _enviar_telegram(texto: str) -> None:
    token = getattr(settings, 'TELEGRAM_BOT_TOKEN', '')
    chat_id = getattr(settings, 'TELEGRAM_CHAT_ID', '')
    if not token or not chat_id:
        return
    resposta = requests.post(
        f'https://api.telegram.org/bot{token}/sendMessage',
        json={'chat_id': chat_id, 'text': texto, 'disable_web_page_preview': True},
        timeout=5,
    )
    resposta.raise_for_status()


def enviar_aviso(assunto: str, texto: str) -> list[str]:
    """Envia o aviso pelos canais configurados e devolve os que funcionaram."""
    enviados = []
    config = canais_configurados()

    if config['email']:
        try:
            _enviar_email(assunto, texto)
            enviados.append('email')
        except Exception as exc:  # rede ou servidor de e-mail fora do ar
            logger.warning('Falha ao enviar aviso por e-mail: %s', exc)

    if config['telegram']:
        try:
            _enviar_telegram(f'{assunto}\n\n{texto}')
            enviados.append('telegram')
        except Exception as exc:
            logger.warning('Falha ao enviar aviso pelo Telegram: %s', exc)

    return enviados


def aviso_incidente_aberto(incident) -> list[str]:
    monitor = incident.monitor
    assunto = f'[Green Signal] {monitor.name} está indisponível'
    texto = (
        f'O monitor "{monitor.name}" passou a responder com erro.\n'
        f'URL: {monitor.url}\n'
        f'Início: {incident.started_at:%d/%m/%Y %H:%M:%S}\n'
        f'Motivo: {incident.reason}'
    )
    return enviar_aviso(assunto, texto)


def aviso_incidente_resolvido(incident) -> list[str]:
    monitor = incident.monitor
    duracao = ''
    if incident.duration_seconds is not None:
        minutos, segundos = divmod(int(incident.duration_seconds), 60)
        duracao = f'\nFora do ar por {minutos}m {segundos:02d}s.'
    assunto = f'[Green Signal] {monitor.name} voltou a responder'
    texto = (
        f'O monitor "{monitor.name}" voltou a responder.\n'
        f'URL: {monitor.url}\n'
        f'Fim: {incident.ended_at:%d/%m/%Y %H:%M:%S}.{duracao}'
    )
    return enviar_aviso(assunto, texto)
