from django import forms

from .models import Monitor


class MonitorForm(forms.ModelForm):
    class Meta:
        model = Monitor
        fields = [
            'name',
            'url',
            'check_interval_seconds',
            'timeout_seconds',
            'expected_status_code',
            'latency_threshold_ms',
            'json_field_path',
            'json_expected_value',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'Ex.: API Demo Local ou ERP Oficina'}),
            'url': forms.URLInput(attrs={'placeholder': 'http://127.0.0.1:8001/health'}),
            'check_interval_seconds': forms.NumberInput(attrs={'min': 2, 'max': 86400}),
            'timeout_seconds': forms.NumberInput(attrs={'min': 1, 'max': 120}),
            'expected_status_code': forms.NumberInput(attrs={'min': 100, 'max': 599}),
            'latency_threshold_ms': forms.NumberInput(attrs={'min': 10, 'max': 60000}),
            'json_field_path': forms.TextInput(attrs={'placeholder': 'Ex.: status ou data.status'}),
            'json_expected_value': forms.TextInput(attrs={'placeholder': 'Ex.: ok'}),
        }

    def clean(self):
        cleaned = super().clean()
        field_path = (cleaned.get('json_field_path') or '').strip()
        expected_val = (cleaned.get('json_expected_value') or '').strip()
        if expected_val and not field_path:
            self.add_error(
                'json_field_path',
                'Informe o nome do campo JSON quando definir um valor esperado.',
            )
        return cleaned
