from django.contrib import admin
from core.models import AuditLog, SystemSetting


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'action', 'entity_type', 'entity_id', 'user', 'ip_address')
    list_filter = ('action', 'entity_type', 'created_at')
    search_fields = ('entity_id', 'description', 'user__username')
    readonly_fields = ('id', 'user', 'action', 'entity_type', 'entity_id', 'description', 'ip_address', 'metadata', 'created_at')


@admin.register(SystemSetting)
class SystemSettingAdmin(admin.ModelAdmin):
    list_display = ('key', 'value', 'description', 'updated_at')
    search_fields = ('key', 'description')
