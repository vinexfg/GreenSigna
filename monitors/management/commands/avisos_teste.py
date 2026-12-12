from django.conf import settings
from django.core.management.base import BaseCommand

from monitors.notifications import canais_configurados, enviar_aviso


class Command(BaseCommand):
    help = 'Envia um aviso de teste pelos canais configurados (e-mail e Telegram).'

    def handle(self, *args, **options):
        canais = canais_configurados()
        if not any(canais.values()):
            self.stdout.write(
                self.style.WARNING(
                    'Nenhum canal configurado. Preencha ALERT_EMAIL_TO ou '
                    'TELEGRAM_BOT_TOKEN com TELEGRAM_CHAT_ID no arquivo .env.'
                )
            )
            return

        if canais['email']:
            self.stdout.write(f"E-mail para: {settings.ALERT_EMAIL_TO}")
            self.stdout.write(
                f"Servidor: {settings.EMAIL_HOST or '(console)'} "
                f"porta {settings.EMAIL_PORT}"
            )
        if canais['telegram']:
            self.stdout.write('Telegram: bot configurado.')

        enviados = enviar_aviso(
            '[Green Signal] Aviso de teste',
            'Se você recebeu esta mensagem, os avisos do Green Signal estão funcionando.',
        )

        if enviados:
            self.stdout.write(self.style.SUCCESS(f'Enviado por: {", ".join(enviados)}.'))
        else:
            self.stdout.write(
                self.style.ERROR(
                    'Nenhum canal conseguiu enviar. Veja a mensagem de erro acima.'
                )
            )
