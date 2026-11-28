from django.contrib import admin
from complaints.models import (
    Approval,
    Complaint,
    ComplaintAttachment,
    ComplaintCategory,
    ComplaintStatusHistory,
    Feedback,
)


@admin.register(ComplaintCategory)
class ComplaintCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'default_priority', 'sort_order', 'is_active')
    list_filter = ('is_active', 'default_priority')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Complaint)
class ComplaintAdmin(admin.ModelAdmin):
    list_display = ('complaint_number', 'category', 'property', 'apartment', 'priority', 'status', 'created_at')
    list_filter = ('status', 'priority', 'category', 'property')
    search_fields = ('complaint_number', 'description', 'tenant__username', 'apartment__unit_number')
    readonly_fields = ('complaint_number', 'created_at', 'updated_at')


admin.site.register(ComplaintAttachment)
admin.site.register(ComplaintStatusHistory)
admin.site.register(Approval)
admin.site.register(Feedback)
