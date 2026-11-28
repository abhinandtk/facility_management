from django.contrib import admin
from workorders.models import (
    MaterialUsage,
    WorkLog,
    WorkOrder,
    WorkOrderAssignment,
    WorkOrderStatusHistory,
)


@admin.register(WorkOrder)
class WorkOrderAdmin(admin.ModelAdmin):
    list_display = ('work_order_number', 'complaint', 'assigned_technician', 'status', 'scheduled_date', 'created_at')
    list_filter = ('status', 'scheduled_date')
    search_fields = ('work_order_number', 'complaint__complaint_number', 'assigned_technician__username')
    readonly_fields = ('work_order_number', 'created_at', 'updated_at')


admin.site.register(WorkOrderAssignment)
admin.site.register(WorkOrderStatusHistory)
admin.site.register(WorkLog)
admin.site.register(MaterialUsage)
