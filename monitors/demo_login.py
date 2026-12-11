from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.views import LoginView


class DemoPinForm(AuthenticationForm):
    password = forms.RegexField(regex=r'\A[0-9]{4}\Z', strip=False, widget=forms.PasswordInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].disabled = True
        self.initial['username'] = settings.DEMO_LOGIN_USERNAME

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.is_staff or user.is_superuser:
            raise self.get_invalid_login_error()


class GreenSignalLoginView(LoginView):
    template_name = 'monitors/login.html'

    def uses_demo_pin(self):
        return (
            settings.DEBUG
            and bool(getattr(settings, 'DEMO_LOGIN_USERNAME', ''))
            and self.request.META.get('REMOTE_ADDR') in ('127.0.0.1', '::1')
        )

    def get_form_class(self):
        if self.uses_demo_pin():
            return DemoPinForm
        return super().get_form_class()

    def get_template_names(self):
        if self.uses_demo_pin():
            return ['monitors/demo_login.html']
        return super().get_template_names()
