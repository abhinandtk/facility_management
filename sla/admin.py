from django.contrib import admin
from sla.models import SLAConfiguration, SLAPauseLog, SLATracking


@admin.register(SLAConfiguration)
class SLAConfigurationAdmin(admin.ModelAdmin):
    list_display = ('priority', 'response_minutes', 'arrival_minutes', 'resolution_minutes', 'warning_threshold_percent', 'is_active')


@admin.register(SLATracking)
class SLATrackingAdmin(admin.ModelAdmin):
    list_display = ('complaint', 'sla_config', 'resolution_due_at', 'is_paused', 'is_breached')
    list_filter = ('is_breached', 'is_paused')


admin.site.register(SLAPauseLog)
