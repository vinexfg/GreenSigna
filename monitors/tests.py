import threading
from datetime import timedelta
from unittest.mock import MagicMock, patch

import requests
from django.contrib.auth.models import User
from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from demo_service import create_demo_server
from monitors.models import CheckResult, Incident, Monitor
from monitors.notifications import aviso_incidente_aberto, enviar_aviso
from monitors.services import (
    claim_monitor_for_check,
    execute_monitor_check,
    pause_monitor,
    request_manual_check,
    resume_monitor,
)


def make_response(status_code=200, json_data=None, json_error=False):
    resp = MagicMock()
    resp.status_code = status_code
    if json_error:
        resp.json.side_effect = ValueError('Invalid JSON')
    elif json_data is not None:
        resp.json.return_value = json_data
    return resp


class MonitorCheckAndIncidentTests(TestCase):
    def setUp(self):
        self.monitor = Monitor.objects.create(
            name='API Teste',
            url='http://127.0.0.1:9999/health',
            check_interval_seconds=10,
            timeout_seconds=3,
            expected_status_code=200,
            latency_threshold_ms=200,
        )

    @patch('monitors.services.requests.get')
    def test_valid_response_sets_operational(self, mock_get):
        mock_get.return_value = make_response(200)
        check = execute_monitor_check(self.monitor.pk)

        self.monitor.refresh_from_db()
        self.assertIsNotNone(check)
        self.assertTrue(check.success)
        self.assertEqual(check.status_code, 200)
        self.assertEqual(self.monitor.status, Monitor.Status.OPERATIONAL)
        self.assertEqual(self.monitor.consecutive_failures, 0)
        self.assertEqual(Incident.objects.count(), 0)

    @patch('monitors.services.requests.get')
    def test_slow_response_sets_slow_status(self, mock_get):
        mock_get.return_value = make_response(200)
        with patch('monitors.services.time.monotonic', side_effect=[10.0, 10.35]):
            check = execute_monitor_check(self.monitor.pk)

        self.monitor.refresh_from_db()
        self.assertTrue(check.success)
        self.assertTrue(check.is_slow)
        self.assertGreater(check.response_time_ms, 200)
        self.assertEqual(self.monitor.status, Monitor.Status.SLOW)

    @patch('monitors.services.requests.get')
    def test_timeout_records_failure(self, mock_get):
        mock_get.side_effect = requests.Timeout('Read timed out')
        check = execute_monitor_check(self.monitor.pk)

        self.monitor.refresh_from_db()
        self.assertFalse(check.success)
        self.assertIn('Timeout', check.failure_reason)
        self.assertEqual(self.monitor.consecutive_failures, 1)
        self.assertEqual(Incident.objects.count(), 0)

    @patch('monitors.services.requests.get')
    def test_http_503_and_incident_lifecycle_without_duplication(self, mock_get):
        # 1ª falha: registra resultado, mas não abre incidente ainda
        mock_get.return_value = make_response(503)
        c1 = execute_monitor_check(self.monitor.pk)
        self.monitor.refresh_from_db()
        self.assertFalse(c1.success)
        self.assertEqual(c1.status_code, 503)
        self.assertEqual(self.monitor.consecutive_failures, 1)
        self.assertEqual(Incident.objects.count(), 0)

        # 2ª falha consecutiva: status indisponível e abre 1 incidente
        c2 = execute_monitor_check(self.monitor.pk)
        self.monitor.refresh_from_db()
        self.assertFalse(c2.success)
        self.assertEqual(self.monitor.status, Monitor.Status.DOWN)
        self.assertEqual(self.monitor.consecutive_failures, 2)
        self.assertEqual(Incident.objects.count(), 1)

        # 3ª falha consecutiva: NÃO duplica incidente
        execute_monitor_check(self.monitor.pk)
        self.assertEqual(Incident.objects.count(), 1)

        # Recuperação com resposta válida acima do limite de latência -> fecha incidente e marca Lento
        mock_get.return_value = make_response(200)
        with patch('monitors.services.time.monotonic', side_effect=[20.0, 20.4]):
            c4 = execute_monitor_check(self.monitor.pk)

        self.monitor.refresh_from_db()
        incident = Incident.objects.get()
        self.assertTrue(c4.success)
        self.assertEqual(self.monitor.status, Monitor.Status.SLOW)
        self.assertEqual(self.monitor.consecutive_failures, 0)
        self.assertIsNotNone(incident.ended_at)
        self.assertIsNotNone(incident.duration_seconds)

    @patch('monitors.services.requests.get')
    def test_json_field_validation(self, mock_get):
        self.monitor.json_field_path = 'servico.status'
        self.monitor.json_expected_value = 'ok'
        self.monitor.save()

        mock_get.return_value = make_response(200, json_data={'servico': {'status': 'ok'}})
        c_ok = execute_monitor_check(self.monitor.pk)
        self.assertTrue(c_ok.success)

        mock_get.return_value = make_response(200, json_data={'servico': {'status': 'degraded'}})
        c_bad = execute_monitor_check(self.monitor.pk)
        self.assertFalse(c_bad.success)
        self.assertIn('degraded', c_bad.failure_reason)

    def test_concurrency_lock_prevents_simultaneous_checks(self):
        self.assertTrue(claim_monitor_for_check(self.monitor.pk))
        self.assertFalse(claim_monitor_for_check(self.monitor.pk))
        self.assertIsNone(execute_monitor_check(self.monitor.pk))

    @patch('monitors.services.requests.get')
    def test_manual_check_and_worker_once(self, mock_get):
        mock_get.return_value = make_response(200)
        self.monitor.next_check_at = timezone.now() + timezone.timedelta(hours=1)
        self.monitor.save()

        request_manual_check(self.monitor)
        call_command('run_monitor_worker', once=True, workers=1)

        self.monitor.refresh_from_db()
        self.assertIsNone(self.monitor.manual_check_requested_at)
        self.assertEqual(CheckResult.objects.filter(monitor=self.monitor, is_manual=True).count(), 1)

    @patch('monitors.services.requests.get')
    def test_worker_recovers_stale_check_without_repeating_active_check(self, mock_get):
        mock_get.return_value = make_response(200)
        self.assertTrue(claim_monitor_for_check(self.monitor.pk))

        call_command('run_monitor_worker', once=True, workers=1)
        mock_get.assert_not_called()

        Monitor.objects.filter(pk=self.monitor.pk).update(
            checking_started_at=timezone.now() - timezone.timedelta(minutes=3),
        )
        call_command('run_monitor_worker', once=True, workers=1)

        self.monitor.refresh_from_db()
        self.assertFalse(self.monitor.is_checking)
        self.assertEqual(self.monitor.status, Monitor.Status.OPERATIONAL)
        self.assertEqual(self.monitor.checks.count(), 1)

    @patch('monitors.services.requests.get')
    def test_manual_request_during_automatic_check_stays_in_queue(self, mock_get):
        def request_while_running(*args, **kwargs):
            request_manual_check(self.monitor)
            return make_response(200)

        mock_get.side_effect = request_while_running
        self.assertFalse(execute_monitor_check(self.monitor.pk).is_manual)
        self.monitor.refresh_from_db()
        self.assertIsNotNone(self.monitor.manual_check_requested_at)

        mock_get.side_effect = None
        mock_get.return_value = make_response(200)
        self.assertTrue(execute_monitor_check(self.monitor.pk).is_manual)
        self.monitor.refresh_from_db()
        self.assertIsNone(self.monitor.manual_check_requested_at)

    def test_pause_and_resume(self):
        pause_monitor(self.monitor)
        self.monitor.refresh_from_db()
        self.assertTrue(self.monitor.is_paused)
        self.assertEqual(self.monitor.status, Monitor.Status.PAUSED)
        self.assertFalse(claim_monitor_for_check(self.monitor.pk))

        resume_monitor(self.monitor)
        self.monitor.refresh_from_db()
        self.assertFalse(self.monitor.is_paused)
        self.assertEqual(self.monitor.status, Monitor.Status.PENDING)


class LiveDemoServiceFlowTests(TestCase):
    def test_full_demo_sequence_with_local_http_server(self):
        server, state = create_demo_server(host='127.0.0.1', port=0, initial_mode='normal', slow_delay=0.25)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            monitor = Monitor.objects.create(
                name='API Demo',
                url=f'http://127.0.0.1:{port}/health',
                check_interval_seconds=5,
                timeout_seconds=2,
                expected_status_code=200,
                latency_threshold_ms=100,
                json_field_path='status',
                json_expected_value='ok',
            )

            # 1. Operacional
            execute_monitor_check(monitor.pk)
            monitor.refresh_from_db()
            self.assertEqual(monitor.status, Monitor.Status.OPERATIONAL)

            # 2. Duas falhas (HTTP 503) -> incidente aberto
            state.set_mode('indisponivel')
            execute_monitor_check(monitor.pk)
            monitor.refresh_from_db()
            self.assertEqual(monitor.consecutive_failures, 1)
            self.assertEqual(Incident.objects.count(), 0)

            execute_monitor_check(monitor.pk)
            monitor.refresh_from_db()
            self.assertEqual(monitor.status, Monitor.Status.DOWN)
            self.assertEqual(Incident.objects.count(), 1)

            # 3. Recuperação em modo lento -> encerra incidente e exibe Lento
            state.set_mode('lento')
            execute_monitor_check(monitor.pk)
            monitor.refresh_from_db()
            self.assertEqual(monitor.status, Monitor.Status.SLOW)
            self.assertFalse(Incident.objects.get().is_open)

            # 4. Volta ao normal -> Operacional
            state.set_mode('normal')
            execute_monitor_check(monitor.pk)
            monitor.refresh_from_db()
            self.assertEqual(monitor.status, Monitor.Status.OPERATIONAL)
        finally:
            server.shutdown()
            server.server_close()


class DashboardAuthAndViewsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='admin', password='secret123')
        self.monitor = Monitor.objects.create(
            name='ERP Oficina',
            url='http://127.0.0.1:8000/health',
        )

    def test_dashboard_requires_login(self):
        resp = self.client.get(reverse('dashboard'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/entrar/', resp.url)

    @patch('monitors.services.requests.get')
    def test_manual_check_status_tracks_request_and_result(self, mock_get):
        self.client.force_login(self.user)
        url = reverse('monitor_check_now', args=[self.monitor.pk])
        start = self.client.post(url, headers={'Accept': 'application/json'})
        self.assertEqual(start.status_code, 202)
        status_url = start.json()['status_url']
        self.assertEqual(self.client.post(url, headers={'Accept': 'application/json'}).json()['status_url'], status_url)
        self.assertEqual(self.client.get(status_url).json()['state'], 'queued')

        def check_running(*args, **kwargs):
            self.assertEqual(self.client.get(status_url).json()['state'], 'running')
            return make_response(503)

        mock_get.side_effect = check_running
        execute_monitor_check(self.monitor.pk)
        result = self.client.get(status_url).json()
        self.assertEqual(result['state'], 'completed')
        self.assertFalse(result['success'])
        self.assertEqual(result['status_code'], 503)

        self.client.logout()
        self.assertEqual(self.client.get(status_url).status_code, 302)

    def test_authenticated_user_can_view_dashboard_and_detail(self):
        self.client.login(username='admin', password='secret123')
        resp_dash = self.client.get(reverse('dashboard'))
        self.assertEqual(resp_dash.status_code, 200)
        self.assertContains(resp_dash, 'ERP Oficina')

        resp_detail = self.client.get(reverse('monitor_detail', args=[self.monitor.pk]))
        self.assertEqual(resp_detail.status_code, 200)
        self.assertContains(resp_detail, 'Latência das checagens')

    def test_safe_redirect_blocks_external_next_url(self):
        self.client.login(username='admin', password='secret123')
        resp_ext = self.client.post(
            reverse('monitor_pause', args=[self.monitor.pk]),
            {'next': 'https://evil.example.com/phish'},
        )
        self.assertEqual(resp_ext.status_code, 302)
        self.assertEqual(resp_ext.url, reverse('dashboard'))

        detail_url = reverse('monitor_detail', args=[self.monitor.pk])
        resp_int = self.client.post(
            reverse('monitor_resume', args=[self.monitor.pk]),
            {'next': detail_url},
        )
        self.assertEqual(resp_int.status_code, 302)
        self.assertEqual(resp_int.url, detail_url)


class AcoesDoPainelTests(TestCase):
    """Cobre as ações que mudam dados e os recursos novos das telas."""

    def setUp(self):
        self.user = User.objects.create_user(
            username='admin',
            password='secret123',
            first_name='Vinicius',
            last_name='Almeida',
        )
        self.monitor = Monitor.objects.create(
            name='ERP Oficina',
            url='http://127.0.0.1:9000/health',
        )
        self.outro = Monitor.objects.create(
            name='API Demo Local',
            url='http://127.0.0.1:8001/health',
        )
        self.client.force_login(self.user)

    def test_pausar_retomar_e_excluir(self):
        resp = self.client.post(reverse('monitor_pause', args=[self.monitor.pk]))
        self.assertRedirects(resp, reverse('dashboard'))
        self.monitor.refresh_from_db()
        self.assertTrue(self.monitor.is_paused)

        self.client.post(reverse('monitor_resume', args=[self.monitor.pk]))
        self.monitor.refresh_from_db()
        self.assertFalse(self.monitor.is_paused)

        self.client.post(reverse('monitor_delete', args=[self.outro.pk]))
        self.assertFalse(Monitor.objects.filter(pk=self.outro.pk).exists())

    def test_verificar_agora_enfileira_checagem_manual(self):
        self.client.post(reverse('monitor_check_now', args=[self.monitor.pk]))
        self.monitor.refresh_from_db()
        self.assertIsNotNone(self.monitor.manual_check_requested_at)

    def test_excluir_so_aceita_post(self):
        resp = self.client.get(reverse('monitor_delete', args=[self.monitor.pk]))
        self.assertEqual(resp.status_code, 405)
        self.assertTrue(Monitor.objects.filter(pk=self.monitor.pk).exists())

    def test_busca_filtra_a_lista_de_monitores(self):
        resp = self.client.get(reverse('dashboard'), {'q': 'erp'})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'ERP Oficina')
        self.assertNotContains(resp, 'API Demo Local')
        self.assertEqual(resp.context['busca'], 'erp')
        self.assertEqual(len(resp.context['monitors']), 1)

    def test_busca_sem_resultado_mostra_aviso(self):
        resp = self.client.get(reverse('dashboard'), {'q': 'inexistente'})
        self.assertContains(resp, 'Nenhum monitor encontrado')

    def test_periodo_do_grafico_muda_a_janela(self):
        agora = timezone.now()
        CheckResult.objects.create(monitor=self.monitor, checked_at=agora, success=True, response_time_ms=10)
        CheckResult.objects.create(
            monitor=self.monitor,
            checked_at=agora - timedelta(hours=3),
            success=True,
            response_time_ms=20,
        )

        detalhe = reverse('monitor_detail', args=[self.monitor.pk])
        resp_hora = self.client.get(detalhe, {'periodo': '1h'})
        self.assertEqual(resp_hora.context['periodo'], '1h')
        self.assertEqual(resp_hora.context['chart_count'], 1)

        resp_semana = self.client.get(detalhe, {'periodo': '7d'})
        self.assertEqual(resp_semana.context['chart_count'], 2)

        resp_invalido = self.client.get(detalhe, {'periodo': 'qualquer'})
        self.assertEqual(resp_invalido.context['periodo'], '24h')

    def test_historico_csv(self):
        CheckResult.objects.create(
            monitor=self.monitor,
            success=False,
            status_code=503,
            failure_reason='Código HTTP inesperado',
        )
        resp = self.client.get(reverse('monitor_checks_csv', args=[self.monitor.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertIn('text/csv', resp['Content-Type'])
        self.assertIn('attachment;', resp['Content-Disposition'])
        conteudo = resp.content.decode('utf-8-sig')
        self.assertIn('Monitor;Horario;Resultado', conteudo)
        self.assertIn('ERP Oficina', conteudo)
        self.assertIn('Falha', conteudo)
        self.assertIn('Código HTTP inesperado', conteudo)

    def test_csv_exige_login(self):
        self.client.logout()
        resp = self.client.get(reverse('monitor_checks_csv', args=[self.monitor.pk]))
        self.assertEqual(resp.status_code, 302)

    def test_salvar_perfil(self):
        resp = self.client.post(
            reverse('settings'),
            {'first_name': '  Vinicius ', 'last_name': 'Almeida'},
        )
        self.assertRedirects(resp, reverse('settings'))
        self.user.refresh_from_db()
        self.assertEqual(self.user.get_full_name(), 'Vinicius Almeida')

    def test_configuracoes_mostra_os_canais_de_aviso(self):
        with override_settings(ALERT_EMAIL_TO='', TELEGRAM_BOT_TOKEN='', TELEGRAM_CHAT_ID=''):
            resp = self.client.get(reverse('settings'))
        self.assertContains(resp, 'Avisos')
        self.assertContains(resp, 'não configurado', count=2)

    @patch('monitors.services.aviso_incidente_resolvido')
    @patch('monitors.services.aviso_incidente_aberto')
    @patch('monitors.services.requests.get')
    def test_aviso_sai_ao_abrir_e_fechar_incidente(self, mock_get, mock_aberto, mock_resolvido):
        mock_get.return_value = make_response(503)
        with self.captureOnCommitCallbacks(execute=True):
            execute_monitor_check(self.monitor.pk)
        mock_aberto.assert_not_called()

        with self.captureOnCommitCallbacks(execute=True):
            execute_monitor_check(self.monitor.pk)
        mock_aberto.assert_called_once()
        self.assertEqual(mock_aberto.call_args[0][0].reason, 'Código HTTP inesperado: 503 (esperado 200)')

        mock_get.return_value = make_response(200)
        with self.captureOnCommitCallbacks(execute=True):
            execute_monitor_check(self.monitor.pk)
        mock_resolvido.assert_called_once()
        self.assertIsNotNone(mock_resolvido.call_args[0][0].ended_at)


class AvisosTests(TestCase):
    """Testa o envio dos avisos sem depender de rede."""

    def setUp(self):
        self.monitor = Monitor.objects.create(
            name='ERP Oficina',
            url='http://127.0.0.1:9000/health',
        )

    @override_settings(ALERT_EMAIL_TO='', TELEGRAM_BOT_TOKEN='', TELEGRAM_CHAT_ID='')
    def test_sem_canal_nao_envia_nada(self):
        self.assertEqual(enviar_aviso('assunto', 'texto'), [])

    @override_settings(
        ALERT_EMAIL_TO='dono@example.com',
        EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    )
    def test_email_enviado_quando_configurado(self):
        incident = Incident.objects.create(monitor=self.monitor, reason='HTTP 503')
        self.assertEqual(aviso_incidente_aberto(incident), ['email'])
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('ERP Oficina', mail.outbox[0].subject)
        self.assertIn('HTTP 503', mail.outbox[0].body)

    @override_settings(
        ALERT_EMAIL_TO='',
        TELEGRAM_BOT_TOKEN='123:abc',
        TELEGRAM_CHAT_ID='42',
    )
    @patch('monitors.notifications.requests.post')
    def test_telegram_enviado_quando_configurado(self, mock_post):
        mock_post.return_value = MagicMock()
        self.assertEqual(enviar_aviso('assunto', 'texto'), ['telegram'])
        mock_post.assert_called_once()
        self.assertIn('/sendMessage', mock_post.call_args[0][0])
        self.assertEqual(mock_post.call_args[1]['json']['chat_id'], '42')

    @override_settings(
        ALERT_EMAIL_TO='dono@example.com',
        EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    )
    @patch('monitors.notifications._enviar_email', side_effect=Exception('smtp fora do ar'))
    def test_falha_no_canal_nao_quebra_o_resto(self, mock_email):
        self.assertEqual(enviar_aviso('assunto', 'texto'), [])
