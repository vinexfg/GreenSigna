from django.contrib import admin

from .models import CheckResult, Incident, Monitor


@admin.register(Monitor)
class MonitorAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'url',
        'status',
        'last_response_time_ms',
        'consecutive_failures',
        'is_paused',
        'last_checked_at',
    )
    list_filter = ('status', 'is_paused')
    search_fields = ('name', 'url')


@admin.register(CheckResult)
class CheckResultAdmin(admin.ModelAdmin):
    list_display = (
        'monitor',
        'checked_at',
        'success',
        'status_code',
        'response_time_ms',
        'is_slow',
        'is_manual',
    )
    list_filter = ('success', 'is_slow', 'is_manual')


@admin.register(Incident)
class IncidentAdmin(admin.ModelAdmin):
    list_display = ('monitor', 'started_at', 'ended_at', 'duration_seconds', 'reason')
    list_filter = ('monitor',)
