from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse


@override_settings(DEBUG=True, DEMO_LOGIN_USERNAME='preview-demo')
class DemoPinLoginTests(TestCase):
    def setUp(self):
        self.demo = get_user_model().objects.create_user(username='preview-demo', password='2718')
        self.login_url = reverse('login')

    def test_local_sign_in_only_uses_configured_demo_identity(self):
        page = self.client.get(self.login_url)
        self.assertContains(page, 'inputmode="numeric"')
        self.assertNotContains(page, 'name="username"')

        rejected = self.client.post(self.login_url, {'password': '123'})
        self.assertContains(rejected, 'Código inválido')
        self.assertNotIn('_auth_user_id', self.client.session)

        response = self.client.post(self.login_url, {'password': '2718', 'username': 'different-user'})
        self.assertRedirects(response, reverse('dashboard'))
        self.assertEqual(self.client.session['_auth_user_id'], str(self.demo.pk))

    def test_pin_mode_is_restricted_to_local_debug_and_nonstaff_account(self):
        self.assertContains(self.client.get(self.login_url, REMOTE_ADDR='192.0.2.5'), 'name="username"')
        with override_settings(DEBUG=False):
            self.assertContains(self.client.get(self.login_url), 'name="username"')

        self.demo.is_staff = True
        self.demo.save(update_fields=['is_staff'])
        self.assertContains(self.client.post(self.login_url, {'password': '2718'}), 'Código inválido')
        self.assertNotIn('_auth_user_id', self.client.session)
